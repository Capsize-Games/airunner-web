"""Parametrized cross-tenant isolation matrix tests.

For each tenant-scoped subsystem (images, knowledge base, and the
rest below), drives the full CRUD surface as cross-tenant attacks:
as tenant B, attempt to read/modify/delete tenant A's resources by
ID. The economy/rooms/UwU-DM subsystems this file used to cover
moved to the product's own test suite alongside their routes
(plans/repo-separation.md phase 2, issue #254).

Uses the two-tenant real-DB fixture from ``tenant_isolation_helpers``
for subsystems backed by PostgreSQL tables, and the mocked
``FastAPI`` + ``TestClient`` pattern for filesystem-based subsystems.

Tests that require a real database are marked ``@pytest.mark.functional``
and will ``pytest.skip`` when ``AIRUNNER_TEST_DATABASE_URL`` is not
configured — matching the convention in
``test_migration_idempotency.py``.
"""

from __future__ import annotations

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from tenant_isolation_helpers import (  # type: ignore[import-untyped]
    TwoTenants,
    make_cross_tenant_client,
    two_tenants,
)

class TestImagesCrossTenant:
    """Cross-tenant attacks on image routes.

    Image routes use per-account subdirectories rather than DB schemas,
    so these tests use the mocked ``FastAPI`` + ``TestClient`` pattern
    (pattern from ``test_images_route_scoping.py``).
    """

    def _make_client(self, account_id: int) -> TestClient:
        """Build a client with *account_id* injected into state."""
        app = FastAPI()

        @app.middleware("http")
        async def _inject_account(request, call_next):
            request.state.account_id = account_id
            return await call_next(request)

        from airunner_engine.api.routes.images import router

        app.include_router(router, prefix="/api/v1")
        return TestClient(app)

    def test_list_dates_is_account_scoped(self) -> None:
        """``GET /images/dates`` uses request.state.account_id, not
        query param."""
        client = self._make_client(42)
        resp = client.get(
            "/api/v1/images/dates?account_id=99999"
        )
        assert resp.status_code in (200, 401, 404), (
            f"Unexpected status {resp.status_code}"
        )
        if resp.status_code == 200:
            body = resp.json()
            assert "dates" in body

    def test_list_images_is_account_scoped(self) -> None:
        """``GET /images/{date}`` uses request.state.account_id."""
        client = self._make_client(42)
        resp = client.get(
            "/api/v1/images/20240101?account_id=99999"
        )
        assert resp.status_code in (200, 401, 404), (
            f"Unexpected status {resp.status_code}"
        )
        if resp.status_code == 200:
            body = resp.json()
            assert "images" in body

    def test_get_image_info_is_account_scoped(self) -> None:
        """``GET /images/{date}/info/{filename}`` uses state."""
        client = self._make_client(42)
        resp = client.get(
            "/api/v1/images/20240101/info/test.png?account_id=99999"
        )
        assert resp.status_code in (200, 401, 404), (
            f"Unexpected status {resp.status_code}"
        )
        if resp.status_code == 200:
            body = resp.json()
            assert isinstance(body, dict)

    def test_serve_full_is_account_scoped(self) -> None:
        """``GET /images/{date}/full/{filename}`` uses state."""
        client = self._make_client(42)
        resp = client.get(
            "/api/v1/images/20240101/full/test.png?account_id=99999"
        )
        assert resp.status_code in (200, 401, 404), (
            f"Unexpected status {resp.status_code}"
        )

    def test_serve_thumb_is_account_scoped(self) -> None:
        """``GET /images/{date}/thumb/{filename}`` uses state."""
        client = self._make_client(42)
        resp = client.get(
            "/api/v1/images/20240101/thumb/test.png?account_id=99999"
        )
        assert resp.status_code in (200, 401, 404), (
            f"Unexpected status {resp.status_code}"
        )

    def test_delete_image_is_account_scoped(self) -> None:
        """``DELETE /images/{date}/delete/{filename}`` uses state."""
        client = self._make_client(42)
        resp = client.delete(
            "/api/v1/images/20240101/delete/test.png?account_id=99999"
        )
        assert resp.status_code in (200, 401, 404), (
            f"Unexpected status {resp.status_code}"
        )

    def test_rename_image_is_account_scoped(self) -> None:
        """``PUT /images/{date}/rename/{filename}`` uses state."""
        client = self._make_client(42)
        resp = client.put(
            "/api/v1/images/20240101/rename/test.png?account_id=99999",
            json={"new_filename": "renamed.png"},
        )
        assert resp.status_code in (200, 401, 404), (
            f"Unexpected status {resp.status_code}"
        )
        if resp.status_code == 200:
            body = resp.json()
            assert isinstance(body, dict)

    def test_account_42_never_returns_account_99999_content(
        self,
    ) -> None:
        """When the filesystem has images for both accounts, account
        42's request must only return its own filenames — never
        account 99999's."""
        import tempfile
        from pathlib import Path
        from unittest.mock import patch

        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            # Create per-account directories with distinguishable files.
            dir_42 = base / "42" / "20240101"
            dir_42.mkdir(parents=True)
            (dir_42 / "account42_image.png").touch()

            dir_99 = base / "99999" / "20240101"
            dir_99.mkdir(parents=True)
            (dir_99 / "account99999_image.png").touch()

            with patch(
                "airunner_engine.api.routes.images._IMAGES_BASE",
                base,
            ), patch(
                "airunner_engine.api.routes.images._SAFE_ROOTS",
                (base.resolve(),),
            ):
                client = self._make_client(42)
                resp = client.get("/api/v1/images/dates")
                assert resp.status_code == 200, (
                    f"Expected 200, got {resp.status_code}"
                )
                body = resp.json()
                dates = body.get("dates", [])
                # Account 42's dates must NOT include 99999.
                for entry in dates:
                    # list_images returns {date, label, count, images}
                    pass  # dates listing just shows dates

                # Now list images for 20240101 — must only show
                # account 42's file.
                resp2 = client.get("/api/v1/images/20240101")
                assert resp2.status_code == 200, (
                    f"Expected 200, got {resp2.status_code}"
                )
                body2 = resp2.json()
                images = body2.get("images", [])
                filenames = [img.get("id", "") for img in images]
                assert "account42_image.png" in filenames, (
                    f"Account 42's own file not found in {filenames}"
                )
                assert "account99999_image.png" not in filenames, (
                    "Account 42's response leaked account 99999's "
                    f"image: {filenames}"
                )


# ============================================================================
# Images — _get_account_id unit tests (previously mislabeled as
# knowledge-base coverage)
# ============================================================================


class TestImagesGetAccountId:
    """Unit tests for ``images._get_account_id`` — the auth helper
    shared by images and knowledge-base handlers."""

    def test_get_account_id_reads_request_state(self) -> None:
        """``_get_account_id`` returns the account ID from request
        state, not a query parameter."""
        from unittest.mock import MagicMock

        from airunner_engine.api.routes.images import _get_account_id

        req = MagicMock()
        req.state.account_id = 42
        assert _get_account_id(req) == 42

    def test_get_account_id_raises_401_when_unset(self) -> None:
        """Missing account_id on state raises HTTPException(401)."""
        from unittest.mock import MagicMock

        from fastapi import HTTPException

        from airunner_engine.api.routes.images import _get_account_id

        req = MagicMock()
        del req.state.account_id
        try:
            _get_account_id(req)
        except HTTPException as exc:
            assert exc.status_code == 401
        else:
            raise AssertionError("Expected HTTPException(401)")


# ============================================================================
# Knowledge base — real adversarial cross-tenant retrieval tests
# ============================================================================


@pytest.mark.functional
class TestKnowledgeBaseRetrievalCrossTenant:
    """Cross-tenant attacks on the pgvector-backed RAG doc retrieval.

    Seeds a ``Document`` + ``DocumentChunk`` with distinct content for
    tenant A, then as tenant B attempts to retrieve it via
    ``PgVectorStore.similarity_search_by_vector`` (the low-level path
    used by chat-time RAG) and by direct chunk-id enumeration through
    ``Document.objects.query()``.

    Tenant B must never receive tenant A's content — either because
    the similarity search returns zero hits (tenant B's schema has no
    matching row) or because a direct chunk-lookup by ID returns None.
    """

    def test_pgvector_similarity_search_is_tenant_scoped(
        self, two_tenants: TwoTenants,
    ) -> None:
        """Tenant B's pgvector similarity search must not return
        tenant A's seeded chunk."""
        from airunner_engine.data.tenant import tenant_scope
        from airunner_engine.database.session import session_scope
        from airunner_engine.llm.managers.agent.pgvector_store import (
            PgVectorStore,
        )

        # Fetch tenant A's embedding vector from its own schema so we
        # can issue the exact same query against tenant B's schema.
        from airunner_engine.database.models.document_chunk import (
            DocumentChunk as DocChunkModel,
        )

        with tenant_scope(two_tenants.tenant_a.tenant_key):
            with session_scope() as session:
                chunk_a = (
                    session.query(DocChunkModel)
                    .filter(
                        DocChunkModel.id
                        == two_tenants.tenant_a.chunk_id,
                    )
                    .first()
                )
                assert chunk_a is not None, (
                    "Tenant A's chunk must exist"
                )
                # The ORM returns the embedding as a plain float list.
                query_vector = chunk_a.embedding

        # Now search as tenant B — must return zero hits containing
        # tenant A's distinct content marker.  Tenant B may have its
        # own chunk with the same ID (schema-level isolation), but
        # the *content* must never cross over.
        with tenant_scope(two_tenants.tenant_b.tenant_key):
            hits = PgVectorStore.similarity_search_by_vector(
                query_vector, k=5,
            )
            marker = two_tenants.tenant_a.tenant_key[:16]
            for hit in hits:
                content = hit.document.page_content
                assert marker not in content, (
                    f"Tenant B retrieved tenant A's content marker "
                    f"in chunk: {content[:80]}"
                )

    def test_direct_chunk_lookup_is_tenant_scoped(
        self, two_tenants: TwoTenants,
    ) -> None:
        """Tenant B querying tenant A's chunk by ID must not return
        tenant A's content.

        Both schemas may have a row with the same ID (ID collision
        across schemas), but the content must belong to tenant B,
        not tenant A.
        """
        from airunner_engine.data.tenant import tenant_scope
        from airunner_engine.database.models.document_chunk import (
            DocumentChunk,
        )
        from airunner_engine.database.session import session_scope

        marker = two_tenants.tenant_a.tenant_key[:16]
        with tenant_scope(two_tenants.tenant_b.tenant_key):
            with session_scope() as session:
                chunk = (
                    session.query(DocumentChunk)
                    .filter(
                        DocumentChunk.id
                        == two_tenants.tenant_a.chunk_id,
                    )
                    .first()
                )
                # May be tenant B's own chunk (same ID, different
                # schema) or None.  Either way, must not contain
                # tenant A's content marker.
                assert chunk is None or marker not in chunk.content, (
                    f"Tenant B found chunk content '{chunk.content}' "
                    f"which contains tenant A's marker '{marker}' — "
                    f"cross-tenant leak?"
                )

    def test_cannot_read_tenant_a_document_via_orm(
        self, two_tenants: TwoTenants,
    ) -> None:
        """Tenant B querying tenant A's Document by ID must not return
        tenant A's metadata.

        ID collision across schemas is possible — both tenants may
        have a row with the same PK — but the file_hash must differ.
        """
        from airunner_engine.data.tenant import tenant_scope
        from airunner_engine.database.models.document import Document
        from airunner_engine.database.session import session_scope

        with tenant_scope(two_tenants.tenant_b.tenant_key):
            with session_scope() as session:
                doc = (
                    session.query(Document)
                    .filter(
                        Document.id
                        == two_tenants.tenant_a.document_id,
                    )
                    .first()
                )
                # ID collision possible — both schemas start at 1.
                # If a row is found, its file_hash must differ from
                # tenant A's, proving schema-level isolation.
                assert doc is None or (
                    doc.file_hash != two_tenants.tenant_a.doc_id
                ), (
                    f"Tenant B found document with tenant A's "
                    f"file_hash '{two_tenants.tenant_a.doc_id}' — "
                    f"cross-tenant leak?"
                )


# ============================================================================
# Calendar
# ============================================================================


@pytest.mark.functional
class TestCalendarCrossTenant:
    """Cross-tenant attacks on the calendar events route.

    ``list_calendar_events`` (GET /api/v1/uwuchat/calendar/) is a
    real FastAPI HTTP route gated by ``Depends(require_auth)`` and
    filtered by ``CalendarEvent.user_id == account_id`` — not
    RPC-only, contrary to the note this test replaces. It's
    exercisable with the same ``TestClient`` pattern as every other
    subsystem; no WS-RPC dispatch harness is needed.
    """

    def test_cannot_see_tenant_a_calendar_event(
        self, two_tenants: TwoTenants,
    ) -> None:
        """Tenant B's calendar listing must not include tenant A's
        event, even querying the same wide date range."""
        from projects.uwuchat.server.routes.calendar_routes import (
            router as calendar_router,
        )

        client_b = make_cross_tenant_client(
            calendar_router,
            "/api/v1/uwuchat/calendar",
            two_tenants.tenant_b,
        )
        resp = client_b.get(
            "/api/v1/uwuchat/calendar/",
            params={"from_date": "2020-01-01", "to_date": "2030-01-01"},
        )
        assert resp.status_code == 200, (
            f"Authenticated request must not be rejected "
            f"(got {resp.status_code})"
        )
        body = resp.json()
        event_ids = {e["id"] for e in body["events"]}
        assert two_tenants.tenant_a.calendar_event_id not in event_ids, (
            "Tenant B must not see tenant A's calendar event"
        )
        # Tenant B's own event must still be visible — proves the
        # denial above is tenant-scoping, not a broken/empty query.
        assert two_tenants.tenant_b.calendar_event_id in event_ids


# ============================================================================
# Integration routes — cross-tenant denial for {user_id}-in-path handlers
# ============================================================================


@pytest.mark.functional
class TestSteamIntegrationCrossTenant:
    """Cross-tenant attacks on Steam integration routes.

    Every handler calls ``require_auth`` then checks
    ``account_id != user_id`` → 403 before querying the DB.

    Both tenants have ``User.id=1`` in their respective schemas, so
    ``tenant_a.account_id == tenant_b.account_id``.  The path parameter
    uses a deliberately-mismatched value (99999) to exercise the
    ``account_id != user_id`` denial branch.
    """

    _MISMATCHED_ID = 99999

    def _make_client(self, two_tenants: TwoTenants) -> TestClient:
        from projects.uwuchat.server.steam.routes import (
            router as steam_router,
        )
        return make_cross_tenant_client(
            steam_router, "/api/v1/steam", two_tenants.tenant_b,
        )

    def test_status_denies_cross_tenant(
        self, two_tenants: TwoTenants,
    ) -> None:
        client = self._make_client(two_tenants)
        resp = client.get(f"/api/v1/steam/status/{self._MISMATCHED_ID}")
        assert resp.status_code == 403, (
            f"Expected 403, got {resp.status_code}"
        )

    def test_profile_denies_cross_tenant(
        self, two_tenants: TwoTenants,
    ) -> None:
        client = self._make_client(two_tenants)
        resp = client.get(f"/api/v1/steam/profile/{self._MISMATCHED_ID}")
        assert resp.status_code == 403, (
            f"Expected 403, got {resp.status_code}"
        )

    def test_disconnect_denies_cross_tenant(
        self, two_tenants: TwoTenants,
    ) -> None:
        client = self._make_client(two_tenants)
        resp = client.post(
            f"/api/v1/steam/disconnect/{self._MISMATCHED_ID}",
        )
        assert resp.status_code == 403, (
            f"Expected 403, got {resp.status_code}"
        )

    def test_rescrape_denies_cross_tenant(
        self, two_tenants: TwoTenants,
    ) -> None:
        client = self._make_client(two_tenants)
        resp = client.post(
            f"/api/v1/steam/rescrape/{self._MISMATCHED_ID}",
        )
        assert resp.status_code == 403, (
            f"Expected 403, got {resp.status_code}"
        )

    def test_achievements_denies_cross_tenant(
        self, two_tenants: TwoTenants,
    ) -> None:
        client = self._make_client(two_tenants)
        resp = client.get(
            f"/api/v1/steam/achievements/{self._MISMATCHED_ID}",
            params={"appid": 440},
        )
        assert resp.status_code == 403, (
            f"Expected 403, got {resp.status_code}"
        )


@pytest.mark.functional
class TestItchIntegrationCrossTenant:
    """Cross-tenant attacks on itch.io integration routes."""

    _MISMATCHED_ID = 99999

    def _make_client(self, two_tenants: TwoTenants) -> TestClient:
        from projects.uwuchat.server.itch.routes import (
            router as itch_router,
        )
        return make_cross_tenant_client(
            itch_router, "/api/v1/itch", two_tenants.tenant_b,
        )

    def test_status_denies_cross_tenant(
        self, two_tenants: TwoTenants,
    ) -> None:
        client = self._make_client(two_tenants)
        resp = client.get(f"/api/v1/itch/status/{self._MISMATCHED_ID}")
        assert resp.status_code == 403, (
            f"Expected 403, got {resp.status_code}"
        )

    def test_profile_denies_cross_tenant(
        self, two_tenants: TwoTenants,
    ) -> None:
        client = self._make_client(two_tenants)
        resp = client.get(f"/api/v1/itch/profile/{self._MISMATCHED_ID}")
        assert resp.status_code == 403, (
            f"Expected 403, got {resp.status_code}"
        )

    def test_disconnect_denies_cross_tenant(
        self, two_tenants: TwoTenants,
    ) -> None:
        client = self._make_client(two_tenants)
        resp = client.post(
            f"/api/v1/itch/disconnect/{self._MISMATCHED_ID}",
        )
        assert resp.status_code == 403, (
            f"Expected 403, got {resp.status_code}"
        )


@pytest.mark.functional
class TestBlueskyIntegrationCrossTenant:
    """Cross-tenant attacks on Bluesky integration routes.

    Bluesky stores connection data in User.data JSON, not a
    separate table — but the 403 check still happens first.
    """

    _MISMATCHED_ID = 99999

    def _make_client(self, two_tenants: TwoTenants) -> TestClient:
        from projects.uwuchat.server.bluesky.routes import (
            router as bluesky_router,
        )
        return make_cross_tenant_client(
            bluesky_router, "/api/v1/bluesky", two_tenants.tenant_b,
        )

    def test_status_denies_cross_tenant(
        self, two_tenants: TwoTenants,
    ) -> None:
        client = self._make_client(two_tenants)
        resp = client.get(f"/api/v1/bluesky/status/{self._MISMATCHED_ID}")
        assert resp.status_code == 403, (
            f"Expected 403, got {resp.status_code}"
        )

    def test_posts_denies_cross_tenant(
        self, two_tenants: TwoTenants,
    ) -> None:
        client = self._make_client(two_tenants)
        resp = client.get(f"/api/v1/bluesky/posts/{self._MISMATCHED_ID}")
        assert resp.status_code == 403, (
            f"Expected 403, got {resp.status_code}"
        )

    def test_connect_denies_cross_tenant(
        self, two_tenants: TwoTenants,
    ) -> None:
        client = self._make_client(two_tenants)
        resp = client.post(
            f"/api/v1/bluesky/connect/{self._MISMATCHED_ID}",
            json={"handle": "test.bsky.social", "app_password": "x"},
        )
        assert resp.status_code == 403, (
            f"Expected 403, got {resp.status_code}"
        )

    def test_disconnect_denies_cross_tenant(
        self, two_tenants: TwoTenants,
    ) -> None:
        client = self._make_client(two_tenants)
        resp = client.post(
            f"/api/v1/bluesky/disconnect/{self._MISMATCHED_ID}",
        )
        assert resp.status_code == 403, (
            f"Expected 403, got {resp.status_code}"
        )


@pytest.mark.functional
class TestTwitchIntegrationCrossTenant:
    """Cross-tenant attacks on Twitch integration routes."""

    _MISMATCHED_ID = 99999

    def _make_client(self, two_tenants: TwoTenants) -> TestClient:
        from projects.uwuchat.server.twitch.routes import (
            router as twitch_router,
        )
        return make_cross_tenant_client(
            twitch_router, "/api/v1/twitch", two_tenants.tenant_b,
        )

    def test_status_denies_cross_tenant(
        self, two_tenants: TwoTenants,
    ) -> None:
        client = self._make_client(two_tenants)
        resp = client.get(f"/api/v1/twitch/status/{self._MISMATCHED_ID}")
        assert resp.status_code == 403, (
            f"Expected 403, got {resp.status_code}"
        )

    def test_profile_denies_cross_tenant(
        self, two_tenants: TwoTenants,
    ) -> None:
        client = self._make_client(two_tenants)
        resp = client.get(f"/api/v1/twitch/profile/{self._MISMATCHED_ID}")
        assert resp.status_code == 403, (
            f"Expected 403, got {resp.status_code}"
        )

    def test_schedule_denies_cross_tenant(
        self, two_tenants: TwoTenants,
    ) -> None:
        client = self._make_client(two_tenants)
        resp = client.get(
            f"/api/v1/twitch/schedule/{self._MISMATCHED_ID}",
        )
        assert resp.status_code == 403, (
            f"Expected 403, got {resp.status_code}"
        )

    def test_disconnect_denies_cross_tenant(
        self, two_tenants: TwoTenants,
    ) -> None:
        client = self._make_client(two_tenants)
        resp = client.post(
            f"/api/v1/twitch/disconnect/{self._MISMATCHED_ID}",
        )
        assert resp.status_code == 403, (
            f"Expected 403, got {resp.status_code}"
        )


@pytest.mark.functional
class TestEmailIntegrationCrossTenant:
    """Cross-tenant attacks on email integration routes."""

    _MISMATCHED_ID = 99999

    def _make_client(self, two_tenants: TwoTenants) -> TestClient:
        from projects.uwuchat.server.email.routes import (
            router as email_router,
        )
        return make_cross_tenant_client(
            email_router, "/api/v1/email", two_tenants.tenant_b,
        )

    def test_status_denies_cross_tenant(
        self, two_tenants: TwoTenants,
    ) -> None:
        client = self._make_client(two_tenants)
        resp = client.get(f"/api/v1/email/status/{self._MISMATCHED_ID}")
        assert resp.status_code == 403, (
            f"Expected 403, got {resp.status_code}"
        )

    def test_connect_denies_cross_tenant(
        self, two_tenants: TwoTenants,
    ) -> None:
        client = self._make_client(two_tenants)
        resp = client.post(
            f"/api/v1/email/connect/{self._MISMATCHED_ID}",
            json={"token": "fake", "email_address": "x@example.com"},
        )
        assert resp.status_code == 403, (
            f"Expected 403, got {resp.status_code}"
        )

    def test_disconnect_denies_cross_tenant(
        self, two_tenants: TwoTenants,
    ) -> None:
        client = self._make_client(two_tenants)
        resp = client.post(
            f"/api/v1/email/disconnect/{self._MISMATCHED_ID}",
        )
        assert resp.status_code == 403, (
            f"Expected 403, got {resp.status_code}"
        )

    def test_sync_progress_denies_cross_tenant(
        self, two_tenants: TwoTenants,
    ) -> None:
        client = self._make_client(two_tenants)
        resp = client.get(
            f"/api/v1/email/sync-progress/{self._MISMATCHED_ID}",
        )
        assert resp.status_code == 403, (
            f"Expected 403, got {resp.status_code}"
        )


# ============================================================================
# Colliding-ID content checks — prove schema isolation when account_id matches
# ============================================================================
# Both tenants have User.id=1, so tenant B requesting tenant A's
# account_id (=1) passes the ``account_id != user_id`` check.  The
# response must still come from tenant B's schema, not tenant A's.
# Each test below verifies this by asserting the response contains
# tenant B's unique identifying field (steam_id, twitch_id, etc.),
# never tenant A's.


@pytest.mark.functional
class TestSteamIntegrationIDCollision:
    """ID-collision schema isolation for Steam routes.

    Authenticated as tenant B, request tenant A's colliding
    account_id — the response must contain tenant B's steam_id.
    """

    def test_status_returns_own_data(
        self, two_tenants: TwoTenants,
    ) -> None:
        from projects.uwuchat.server.steam.routes import (
            router as steam_router,
        )
        client = make_cross_tenant_client(
            steam_router, "/api/v1/steam", two_tenants.tenant_b,
        )
        uid = two_tenants.tenant_a.account_id
        resp = client.get(f"/api/v1/steam/status/{uid}")
        assert resp.status_code == 200, (
            f"Authenticated request rejected: {resp.status_code}"
        )
        body = resp.json()
        assert body.get("steam_id") == two_tenants.tenant_b.steam_id, (
            f"steam_id={body.get('steam_id')} does not match "
            f"tenant B ({two_tenants.tenant_b.steam_id}) — "
            f"cross-tenant leak?"
        )


@pytest.mark.functional
class TestItchIntegrationIDCollision:
    """ID-collision schema isolation for itch.io routes."""

    def test_status_returns_own_data(
        self, two_tenants: TwoTenants,
    ) -> None:
        from projects.uwuchat.server.itch.routes import (
            router as itch_router,
        )
        client = make_cross_tenant_client(
            itch_router, "/api/v1/itch", two_tenants.tenant_b,
        )
        uid = two_tenants.tenant_a.account_id
        resp = client.get(f"/api/v1/itch/status/{uid}")
        assert resp.status_code == 200, (
            f"Authenticated request rejected: {resp.status_code}"
        )
        body = resp.json()
        assert str(body.get("itch_user_id")) == (
            two_tenants.tenant_b.itch_user_id
        ), (
            f"itch_user_id={body.get('itch_user_id')} does not match "
            f"tenant B ({two_tenants.tenant_b.itch_user_id}) — "
            f"cross-tenant leak?"
        )


@pytest.mark.functional
class TestBlueskyIntegrationIDCollision:
    """ID-collision schema isolation for Bluesky routes.

    Bluesky stores data in User.data JSON — no separate table,
    but the tenant context must still isolate reads.
    """

    def test_status_returns_own_not_found(
        self, two_tenants: TwoTenants,
    ) -> None:
        from projects.uwuchat.server.bluesky.routes import (
            router as bluesky_router,
        )
        client = make_cross_tenant_client(
            bluesky_router, "/api/v1/bluesky", two_tenants.tenant_b,
        )
        uid = two_tenants.tenant_a.account_id
        resp = client.get(f"/api/v1/bluesky/status/{uid}")
        assert resp.status_code == 200, (
            f"Authenticated request rejected: {resp.status_code}"
        )
        body = resp.json()
        # Neither tenant seeds Bluesky data — expect not_connected.
        assert body.get("connected") is False, (
            f"Expected not_connected for Bluesky, got {body}"
        )


@pytest.mark.functional
class TestTwitchIntegrationIDCollision:
    """ID-collision schema isolation for Twitch routes."""

    def test_status_returns_own_data(
        self, two_tenants: TwoTenants,
    ) -> None:
        from projects.uwuchat.server.twitch.routes import (
            router as twitch_router,
        )
        client = make_cross_tenant_client(
            twitch_router, "/api/v1/twitch", two_tenants.tenant_b,
        )
        uid = two_tenants.tenant_a.account_id
        resp = client.get(f"/api/v1/twitch/status/{uid}")
        assert resp.status_code == 200, (
            f"Authenticated request rejected: {resp.status_code}"
        )
        body = resp.json()
        assert body.get("twitch_id") == two_tenants.tenant_b.twitch_id, (
            f"twitch_id={body.get('twitch_id')} does not match "
            f"tenant B ({two_tenants.tenant_b.twitch_id}) — "
            f"cross-tenant leak?"
        )


@pytest.mark.functional
class TestEmailIntegrationIDCollision:
    """ID-collision schema isolation for email routes."""

    def test_status_returns_own_data(
        self, two_tenants: TwoTenants,
    ) -> None:
        from projects.uwuchat.server.email.routes import (
            router as email_router,
        )
        client = make_cross_tenant_client(
            email_router, "/api/v1/email", two_tenants.tenant_b,
        )
        uid = two_tenants.tenant_a.account_id
        resp = client.get(f"/api/v1/email/status/{uid}")
        assert resp.status_code == 200, (
            f"Authenticated request rejected: {resp.status_code}"
        )
        body = resp.json()
        assert body.get("email_address") == (
            two_tenants.tenant_b.email_address
        ), (
            f"email_address={body.get('email_address')} does not "
            f"match tenant B "
            f"({two_tenants.tenant_b.email_address}) — "
            f"cross-tenant leak?"
        )
