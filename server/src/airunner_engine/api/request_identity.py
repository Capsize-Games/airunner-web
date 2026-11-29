"""Require the identity established by the application's auth middleware."""

from __future__ import annotations

from fastapi import HTTPException, Request


def require_request_account(request: Request) -> int:
    """Fail closed when middleware has not authenticated an account."""
    account_id = getattr(request.state, "account_id", None)
    if not isinstance(account_id, int) or isinstance(account_id, bool):
        raise HTTPException(status_code=401, detail="Authentication required")
    if account_id <= 0:
        raise HTTPException(status_code=401, detail="Authentication required")
    return account_id
