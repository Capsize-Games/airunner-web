"""Resolve a login identifier while preserving email identity priority."""

from extensions.auth.server.models import Account


def find_login_account(session, identifier: str) -> Account | None:
    """Accept an email address or an exact, case-sensitive username."""
    value = identifier.strip()
    account = session.query(Account).filter(
        Account.email == value.lower(),
    ).first()
    if account is not None:
        return account
    return session.query(Account).filter(Account.username == value).first()
