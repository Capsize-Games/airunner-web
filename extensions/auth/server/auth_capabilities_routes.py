"""Public auth capabilities endpoint — non-enumerating server flags.

Mounted at ``/api/v1/auth``. Returns only booleans so the frontend
can adapt *before* the user submits a form (e.g. hide the dead email
form when SMTP is off) without leaking credential values, user
existence, or any other account data.
"""

from __future__ import annotations

from fastapi import APIRouter

router = APIRouter()


# nosemgrep: missing-auth-dependency (public capabilities endpoint)
@router.get("/capabilities", summary="Auth capability flags")
async def auth_capabilities() -> dict:
    """Return public auth capability flags.

    Does **not** leak SMTP credentials, user existence, or any other
    account data — only booleans describing what this deployment
    can do.
    """
    from extensions.auth.server.email import SMTP_CONFIGURED

    return {"smtp_enabled": bool(SMTP_CONFIGURED)}
