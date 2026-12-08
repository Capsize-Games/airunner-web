"""Persistent pairing-code, device-token, and sync-bundle store."""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import secrets
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

_STORE_FILE = "uwuchat_sync_devices.json"
_BUNDLE_FILE = "uwuchat_sync_bundle.json"
_ALPHABET = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"
_CODE_LEN = 6
_MAX_PAYLOAD_BYTES = 10 * 1024 * 1024


def _utc_now() -> datetime:
    """Return current UTC timestamp."""
    return datetime.now(timezone.utc)


def _hash_secret(value: str) -> str:
    """Return hex SHA-256 digest of *value*."""
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def _read_store(path: Path) -> dict:
    """Read JSON object from *path*, returning empty structure if absent."""
    if not path.is_file():
        return {"codes": [], "devices": []}
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        return {"codes": [], "devices": []}
    return {
        "codes": list(data.get("codes", [])),
        "devices": list(data.get("devices", [])),
    }


def _write_json_0600(path: Path, payload: dict) -> None:
    """Atomically write *payload* as JSON with owner-only 0600 mode."""
    os.makedirs(path.parent, mode=0o700, exist_ok=True)
    raw = json.dumps(payload, separators=(",", ":")).encode("utf-8")
    fd, tmp_name = tempfile.mkstemp(dir=path.parent, prefix=".tmp-sync-")
    try:
        os.fchmod(fd, 0o600)
        with os.fdopen(fd, "wb") as handle:
            handle.write(raw)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp_name, path)
        os.chmod(path, 0o600)
    except BaseException:
        Path(tmp_name).unlink(missing_ok=True)
        raise


def _prune_codes(codes: list[dict], now: datetime) -> list[dict]:
    """Drop expired pairing code records."""
    kept: list[dict] = []
    for entry in codes:
        exp_raw = str(entry.get("expires_at", ""))
        try:
            exp = datetime.fromisoformat(exp_raw)
        except ValueError:
            continue
        if exp > now:
            kept.append(entry)
    return kept


def create_pairing_code(
    data_dir: Path, ttl_seconds: int = 300
) -> dict[str, str]:
    """Mint a short-lived one-time pairing code and store its hash."""
    now = _utc_now()
    expires_at = (now + timedelta(seconds=max(30, ttl_seconds))).isoformat()
    code = "".join(secrets.choice(_ALPHABET) for _ in range(_CODE_LEN))
    store_path = Path(data_dir) / _STORE_FILE
    store = _read_store(store_path)
    codes = _prune_codes(store["codes"], now)
    codes.append({"code_hash": _hash_secret(code), "expires_at": expires_at})
    store["codes"] = codes
    _write_json_0600(store_path, store)
    return {"code": code, "expires_at": expires_at}


def _consume_code(
    codes: list[dict], candidate: str
) -> tuple[bool, list[dict]]:
    """Verify and remove matching unexpired pairing code."""
    target_hash = _hash_secret(candidate)
    remaining: list[dict] = []
    matched = False
    for entry in _prune_codes(codes, _utc_now()):
        stored = str(entry.get("code_hash", ""))
        if not matched and hmac.compare_digest(stored, target_hash):
            matched = True
            continue
        remaining.append(entry)
    return matched, remaining


def _new_device_record(label: str) -> tuple[dict[str, object], dict[str, str]]:
    """Build persisted device entry and public pairing response."""
    device_id = f"dev-{secrets.token_hex(8)}"
    device_token = secrets.token_urlsafe(32)
    paired_at = _utc_now().isoformat()
    clean_label = (label or "Browser").strip()[:64] or "Browser"
    record = {
        "id": device_id,
        "label": clean_label,
        "paired_at": paired_at,
        "revoked": False,
        "token_hash": _hash_secret(device_token),
    }
    issued = {
        "device_id": device_id,
        "device_token": device_token,
        "label": clean_label,
        "paired_at": paired_at,
    }
    return record, issued


def complete_pairing(
    data_dir: Path, code: str, label: str = "Browser"
) -> dict[str, str] | None:
    """Redeem one-time *code* and register a new paired device token."""
    clean_code = code.strip().upper()
    if len(clean_code) != _CODE_LEN:
        return None
    store_path = Path(data_dir) / _STORE_FILE
    store = _read_store(store_path)
    matched, remaining = _consume_code(store["codes"], clean_code)
    store["codes"] = remaining
    if not matched:
        _write_json_0600(store_path, store)
        return None
    record, issued = _new_device_record(label)
    store["devices"].append(record)
    _write_json_0600(store_path, store)
    return issued


def list_devices(data_dir: Path) -> list[dict[str, object]]:
    """Return paired devices without exposing token hashes."""
    store = _read_store(Path(data_dir) / _STORE_FILE)
    return [
        {
            "id": d.get("id", ""),
            "label": d.get("label", ""),
            "paired_at": d.get("paired_at", ""),
            "revoked": bool(d.get("revoked", False)),
        }
        for d in store["devices"]
    ]


def revoke_device(data_dir: Path, device_id: str) -> bool:
    """Revoke *device_id* and wipe its token hash immediately."""
    store_path = Path(data_dir) / _STORE_FILE
    store = _read_store(store_path)
    found = False
    for dev in store["devices"]:
        if dev.get("id") == device_id:
            dev["revoked"] = True
            dev["token_hash"] = ""
            found = True
    if found:
        _write_json_0600(store_path, store)
    return found


def verify_device_token(
    data_dir: Path, token: str
) -> dict[str, object] | None:
    """Validate *token* against active paired devices."""
    cleaned = token.strip()
    if not cleaned:
        return None
    target = _hash_secret(cleaned)
    store = _read_store(Path(data_dir) / _STORE_FILE)
    for dev in store["devices"]:
        if dev.get("revoked"):
            continue
        stored = str(dev.get("token_hash", ""))
        if stored and hmac.compare_digest(stored, target):
            return {"id": dev.get("id", ""), "label": dev.get("label", "")}
    return None


def save_sync_payload(data_dir: Path, payload: str) -> str:
    """Persist sync payload safely under *data_dir* with 0600 mode."""
    encoded = payload.encode("utf-8")
    if len(encoded) > _MAX_PAYLOAD_BYTES:
        raise ValueError("Sync payload exceeds 10 MB limit")
    updated_at = _utc_now().isoformat()
    bundle_path = Path(data_dir) / _BUNDLE_FILE
    _write_json_0600(
        bundle_path, {"payload": payload, "updated_at": updated_at}
    )
    return updated_at


def load_sync_payload(data_dir: Path) -> dict[str, str | None]:
    """Load persisted sync payload from *data_dir*, or empty fields."""
    bundle_path = Path(data_dir) / _BUNDLE_FILE
    if not bundle_path.is_file():
        return {"payload": None, "updated_at": None}
    data = json.loads(bundle_path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        return {"payload": None, "updated_at": None}
    return {
        "payload": data.get("payload"),
        "updated_at": data.get("updated_at"),
    }


__all__ = [
    "complete_pairing",
    "create_pairing_code",
    "list_devices",
    "load_sync_payload",
    "revoke_device",
    "save_sync_payload",
    "verify_device_token",
]
