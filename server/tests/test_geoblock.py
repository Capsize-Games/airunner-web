"""Tests for the geoblock module.

Covers: blocked-country IP detection, allowed-country IP detection,
private IPs bypassing the check, X-Forwarded-For header handling,
and empty/unset IP handling.
"""

from __future__ import annotations

from unittest.mock import MagicMock, patch


import pytest

from extensions.auth.server.geoblock import (
    _extract_client_ip,
    _is_private_ip,
    blocked_country_codes,
)
from extensions.auth.server.geoip_lookup import (
    GeoLookupError,
    clear_cache,
    lookup_country,
)


@pytest.fixture(autouse=True)
def _clear_geo_cache():
    """Keep cached lookups from leaking between tests."""
    clear_cache()
    yield
    clear_cache()


class TestBlockedCountryCodes:
    """blocked_country_codes() parses config correctly."""

    def test_default_includes_eu_and_uk(self) -> None:
        """Default blocked list includes EU members and UK."""
        codes = blocked_country_codes()
        assert "GB" in codes
        assert "DE" in codes
        assert "FR" in codes

    def test_default_includes_eea(self) -> None:
        """Default blocked list includes EEA non-EU states."""
        codes = blocked_country_codes()
        assert "NO" in codes
        assert "IS" in codes
        assert "LI" in codes

    def test_default_includes_other_gdpr_equivalent_jurisdictions(
        self,
    ) -> None:
        """Default blocked list includes non-EEA jurisdictions with a
        GDPR-equivalent special-category-data regime."""
        codes = blocked_country_codes()
        assert "CH" in codes  # Switzerland — revised FADP
        assert "KR" in codes  # South Korea — PIPA
        assert "BR" in codes  # Brazil — LGPD
        assert "CN" in codes  # China — PIPL

    def test_default_excludes_consent_based_jurisdictions(self) -> None:
        """Japan, India, and Canada are consent-based regimes without
        a GDPR-style default prohibition — handled via a consent flow
        at registration, not a hard geoblock."""
        codes = blocked_country_codes()
        assert "JP" not in codes  # Japan — APPI
        assert "IN" not in codes  # India — DPDP Act
        assert "CA" not in codes  # Canada — PIPEDA

    @patch.dict("os.environ", {"AIRUNNER_BLOCKED_COUNTRY_CODES": "RU,CN"})
    def test_custom_env_var_overrides_default(self) -> None:
        """Setting AIRUNNER_BLOCKED_COUNTRY_CODES overrides the default."""
        codes = blocked_country_codes()
        assert "RU" in codes
        assert "CN" in codes
        assert "GB" not in codes
        assert "DE" not in codes


class TestIsPrivateIp:
    """_is_private_ip correctly identifies private/reserved IPs."""

    def test_loopback(self) -> None:
        assert _is_private_ip("127.0.0.1") is True

    def test_private_10(self) -> None:
        assert _is_private_ip("10.0.0.1") is True

    def test_private_172(self) -> None:
        assert _is_private_ip("172.16.0.1") is True
        assert _is_private_ip("172.31.255.255") is True

    def test_private_192(self) -> None:
        assert _is_private_ip("192.168.1.1") is True

    def test_public_ip(self) -> None:
        assert _is_private_ip("8.8.8.8") is False
        assert _is_private_ip("1.1.1.1") is False

    def test_invalid_ip(self) -> None:
        assert _is_private_ip("not-an-ip") is False


class TestLookupCountryRejectsMalformedIp:
    """lookup_country must not embed unvalidated input in the
    ip-api.com request URL.

    ``ip`` ultimately comes from the client-supplied
    X-Forwarded-For header, so a malformed value (path-injection
    attempt, non-IP garbage) must be rejected before any URL is
    built or fetched -- not silently passed through.
    """

    @patch("extensions.auth.server.geoip_lookup.urlopen")
    def test_malformed_ip_never_reaches_urlopen(
        self, mock_urlopen: MagicMock,
    ) -> None:
        with pytest.raises(GeoLookupError):
            lookup_country("1.2.3.4/../admin?evil=1")
        mock_urlopen.assert_not_called()

    @patch("extensions.auth.server.geoip_lookup.urlopen")
    def test_non_ip_string_never_reaches_urlopen(
        self, mock_urlopen: MagicMock,
    ) -> None:
        with pytest.raises(GeoLookupError):
            lookup_country("not-an-ip-at-all")
        mock_urlopen.assert_not_called()

    @patch("extensions.auth.server.geoip_lookup.urlopen")
    def test_valid_ip_still_reaches_urlopen(
        self, mock_urlopen: MagicMock,
    ) -> None:
        mock_resp = MagicMock()
        mock_resp.read.return_value = b'{"countryCode": "US"}'
        mock_urlopen.return_value = mock_resp

        assert lookup_country("8.8.8.8") == "US"
        mock_urlopen.assert_called_once()

    @patch("extensions.auth.server.geoip_lookup.urlopen")
    def test_second_lookup_is_served_from_cache(
        self, mock_urlopen: MagicMock,
    ) -> None:
        mock_resp = MagicMock()
        mock_resp.read.return_value = b'{"countryCode": "US"}'
        mock_urlopen.return_value = mock_resp

        assert lookup_country("8.8.8.8") == "US"
        assert lookup_country("8.8.8.8") == "US"
        mock_urlopen.assert_called_once()

    @patch("extensions.auth.server.geoip_lookup.time.sleep")
    @patch("extensions.auth.server.geoip_lookup.urlopen")
    def test_provider_error_retries_then_raises(
        self, mock_urlopen: MagicMock, mock_sleep: MagicMock,
    ) -> None:
        """A failing provider is retried, then reported — not guessed."""
        mock_urlopen.side_effect = OSError("connection refused")
        with pytest.raises(GeoLookupError):
            lookup_country("8.8.8.8")
        assert mock_urlopen.call_count == 2

    @patch("extensions.auth.server.geoip_lookup.time.sleep")
    @patch("extensions.auth.server.geoip_lookup.urlopen")
    def test_retry_can_succeed(
        self, mock_urlopen: MagicMock, mock_sleep: MagicMock,
    ) -> None:
        mock_resp = MagicMock()
        mock_resp.read.return_value = b'{"countryCode": "JP"}'
        mock_urlopen.side_effect = [OSError("timeout"), mock_resp]
        assert lookup_country("8.8.8.8") == "JP"

    @patch("extensions.auth.server.geoip_lookup.time.sleep")
    @patch("extensions.auth.server.geoip_lookup.urlopen")
    def test_empty_country_code_is_a_failure(
        self, mock_urlopen: MagicMock, mock_sleep: MagicMock,
    ) -> None:
        """A 429 from the free tier answers without a countryCode."""
        mock_resp = MagicMock()
        mock_resp.read.return_value = b'{"status": "fail"}'
        mock_urlopen.return_value = mock_resp
        with pytest.raises(GeoLookupError):
            lookup_country("8.8.8.8")


class TestExtractClientIp:
    """_extract_client_ip resolves the real client IP correctly."""

    def _make_request(
        self, headers: dict | None = None, peer: str = "172.17.0.1",
    ) -> MagicMock:
        """Build a minimal FastAPI-like request mock.

        The default peer is on the Docker bridge range, which is the
        fallback trusted-proxy CIDR.
        """
        req = MagicMock()
        req.client = MagicMock()
        req.client.host = peer
        req.headers = headers or {}
        return req

    def test_falls_back_to_client_host(self) -> None:
        """Without forwarding headers, uses request.client.host."""
        req = self._make_request({})
        assert _extract_client_ip(req) == "172.17.0.1"

    def test_x_forwarded_for_is_preferred(self) -> None:
        """X-Forwarded-For overrides request.client.host."""
        req = self._make_request(
            {"x-forwarded-for": "1.2.3.4, 172.17.0.1"}
        )
        assert _extract_client_ip(req) == "1.2.3.4"

    def test_x_real_ip_is_used(self) -> None:
        """X-Real-IP is used when X-Forwarded-For is absent."""
        req = self._make_request({"x-real-ip": "5.6.7.8"})
        assert _extract_client_ip(req) == "5.6.7.8"

    def test_no_client_returns_none(self) -> None:
        """When request.client is None, returns None."""
        req = MagicMock()
        req.client = None
        req.headers = {}
        assert _extract_client_ip(req) is None

    def test_untrusted_peer_headers_are_ignored(self) -> None:
        """A peer outside the trusted CIDRs cannot assert a client IP."""
        req = self._make_request(
            {"x-forwarded-for": "1.2.3.4"}, peer="203.0.113.9",
        )
        assert _extract_client_ip(req) == "203.0.113.9"

    def test_10_slash_8_peer_is_no_longer_trusted(self) -> None:
        """10.0.0.0/8 was trusted by default and is not a bridge range.

        Anything on a shared RFC1918 network could assert a forged
        client IP and walk past the region check.
        """
        req = self._make_request(
            {"x-forwarded-for": "1.2.3.4"}, peer="10.4.5.6",
        )
        assert _extract_client_ip(req) == "10.4.5.6"

    def test_prepended_private_ip_does_not_skip_region_check(
        self,
    ) -> None:
        """A prepended private address must not defeat the block.

        The proxy appends the address it observed, so the header that
        reaches the app is "<attacker value>, <real client>".  The
        rightmost untrusted hop is the real client, and that is the
        address the region check must run against.
        """
        req = self._make_request(
            {"x-forwarded-for": "10.0.0.1, 8.8.8.8"}
        )
        assert _extract_client_ip(req) == "8.8.8.8"

    def test_malformed_forwarded_ip_is_rejected(self) -> None:
        req = self._make_request({"x-forwarded-for": "not-an-ip"})
        assert _extract_client_ip(req) == "172.17.0.1"

    def test_second_header_is_used_when_first_is_rejected(self) -> None:
        """A rejected X-Forwarded-For does not shadow X-Real-IP."""
        req = self._make_request({
            "x-forwarded-for": "garbage",
            "x-real-ip": "9.9.9.9",
        })
        assert _extract_client_ip(req) == "9.9.9.9"

    @patch.dict(
        "os.environ",
        {"AIRUNNER_TRUSTED_PROXY_CIDRS": "172.19.0.5/32"},
    )
    def test_env_var_narrows_the_trusted_set(self) -> None:
        """Deployment config is read per call, not frozen at import."""
        req = self._make_request({"x-forwarded-for": "1.2.3.4"})
        assert _extract_client_ip(req) == "172.17.0.1"
        ok = self._make_request(
            {"x-forwarded-for": "1.2.3.4"}, peer="172.19.0.5",
        )
        assert _extract_client_ip(ok) == "1.2.3.4"


class TestCheckGeoblock:
    """check_geoblock allows/blocks based on the client's country."""

    @patch("extensions.auth.server.geoblock.lookup_country")
    @patch("extensions.auth.server.geoblock.blocked_country_codes")
    async def test_blocked_country_returns_message(
        self, mock_codes: MagicMock, mock_lookup: MagicMock,
    ) -> None:
        """A blocked country returns a user-facing message."""
        mock_codes.return_value = frozenset({"DE"})
        mock_lookup.return_value = "DE"
        req = MagicMock()
        req.client.host = "1.2.3.4"
        req.headers = {}

        from extensions.auth.server.geoblock import check_geoblock

        msg = await check_geoblock(req)
        assert msg is not None
        assert "not available in your region" in msg

    @patch("extensions.auth.server.geoblock.lookup_country")
    async def test_allowed_country_returns_none(
        self, mock_lookup: MagicMock,
    ) -> None:
        """An allowed country returns None."""
        mock_lookup.return_value = "US"
        req = MagicMock()
        req.client.host = "1.2.3.4"
        req.headers = {}

        from extensions.auth.server.geoblock import check_geoblock

        msg = await check_geoblock(req)
        assert msg is None

    async def test_private_ip_returns_none(self) -> None:
        """A private IP bypasses geoblock."""
        req = MagicMock()
        req.client.host = "10.0.0.5"
        req.headers = {}

        from extensions.auth.server.geoblock import check_geoblock

        msg = await check_geoblock(req)
        assert msg is None

    async def test_no_client_ip_returns_none(self) -> None:
        """No client IP bypasses geoblock."""
        req = MagicMock()
        req.client = None
        req.headers = {}

        from extensions.auth.server.geoblock import check_geoblock

        msg = await check_geoblock(req)
        assert msg is None

    @patch("extensions.auth.server.geoblock.lookup_country")
    async def test_failed_lookup_blocks(
        self, mock_lookup: MagicMock,
    ) -> None:
        """A country that cannot be resolved is denied, not allowed.

        The lookup fails exactly when traffic saturates the provider's
        rate limit, so fail-open would suspend the compliance block at
        precisely the moment it matters most.
        """
        mock_lookup.side_effect = GeoLookupError("provider down")
        req = MagicMock()
        req.client.host = "1.2.3.4"
        req.headers = {}

        from extensions.auth.server.geoblock import check_geoblock

        msg = await check_geoblock(req)
        assert msg is not None
        assert "not available in your region" in msg

    @patch("extensions.auth.server.geoblock.lookup_country")
    async def test_failed_lookup_does_not_gate_consent(
        self, mock_lookup: MagicMock,
    ) -> None:
        """The consent gate treats an unresolved country as unknown.

        Only ``check_geoblock`` fails closed; the consent check merely
        adds an obligation for known regions, so a provider outage must
        not turn it into a 500.
        """
        mock_lookup.side_effect = GeoLookupError("provider down")
        req = MagicMock()
        req.client.host = "1.2.3.4"
        req.headers = {}

        from extensions.auth.server.geoblock import (
            resolve_country_or_none,
        )

        assert await resolve_country_or_none(req) is None

    async def test_non_ip_peer_is_not_a_failed_lookup(self) -> None:
        """A peer that is not an IP has no location to resolve.

        ASGI test transports and unix sockets report a peer identifier
        rather than an address.  Treating that as an unresolvable
        country would fail closed on every such request.
        """
        req = MagicMock()
        req.client.host = "testclient"
        req.headers = {}

        from extensions.auth.server.geoblock import check_geoblock

        assert await check_geoblock(req) is None
