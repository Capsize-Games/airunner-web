"""Regression test: the dev-account seed is opt-in.

The seed in the initial-schema migration
(``be9c1a2d3e4f_initial_schema.py``) creates ``admin@example.com`` as a
superuser with a password published in the repo's docs, so the only
safe default is "not created".

It used to key off ``DEV_ENV``, which derives from ``DEPLOYMENT_MODE``
— and that defaults to ``"development"``.  The guard was therefore on
unless a deployment remembered to turn it off, which is the wrong way
round for this particular payload.  It now requires an explicit
``AIRUNNER_ALLOW_DEV_SEED``.

These tests pin both sides of the guard, and that the old fail-open
signal no longer enables it, without requiring a live database.
"""

from __future__ import annotations

import pytest

_SENTINEL = object()


class _First:
    """Fake result object exposing ``.first()``."""

    def __init__(self, value: object) -> None:
        self._value = value

    def first(self) -> object:
        return self._value


class _FakeBind:
    """In-memory stand-in for an Alembic bind.

    Records every statement it executes and flips to "has accounts"
    once an INSERT has been recorded, simulating the migration's
    idempotency probe (``SELECT 1 FROM accounts LIMIT 1``).
    """

    def __init__(self) -> None:
        self.executed: list[tuple[str, dict | None]] = []
        self._has_accounts = False

    def execute(self, statement: object, params: dict | None = None) -> _First:
        text = str(statement)
        self.executed.append((text, params))
        if text.startswith("SELECT"):
            return _First(_SENTINEL if self._has_accounts else None)
        self._has_accounts = True
        return _First(None)

    def insert_params(self) -> list[dict]:
        """Return the parameter dicts of all INSERT statements."""
        return [
            params
            for text, params in self.executed
            if text.startswith("INSERT") and params is not None
        ]


def _load_migration() -> object:
    """Load the initial-schema migration via the shared helper."""
    from migration_test_helpers import load_migration_module

    return load_migration_module("be9c1a2d3e4f")


@pytest.fixture()
def _guard(monkeypatch: pytest.MonkeyPatch) -> tuple[object, _FakeBind]:
    """Wire up the seed guard against a fake bind.

    The password hasher is stubbed to keep the test fast and DB-free.
    """
    bind = _FakeBind()
    monkeypatch.setattr("alembic.op.get_bind", lambda: bind)
    monkeypatch.setattr(
        "extensions.auth.server.passwords.hash_password",
        lambda password: f"hashed:{password}",
    )
    return _load_migration(), bind


def test_seed_is_noop_when_the_flag_is_unset(
    _guard: tuple[object, _FakeBind],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Without the flag the seed must not touch the database.

    Neither the ``SELECT`` idempotency probe nor any INSERT may reach
    the bind, so ``admin@example.com`` cannot be created in an
    environment that never asked for it.
    """
    migration, bind = _guard
    monkeypatch.delenv("AIRUNNER_ALLOW_DEV_SEED", raising=False)

    result = migration._seed_dev_accounts()

    assert result is None
    assert bind.executed == []


def test_dev_env_alone_no_longer_enables_the_seed(
    _guard: tuple[object, _FakeBind],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The old fail-open signal must not be enough on its own.

    DEPLOYMENT_MODE defaults to "development", so a deployment that
    simply never set it used to get the seeded superuser.
    """
    migration, bind = _guard
    monkeypatch.delenv("AIRUNNER_ALLOW_DEV_SEED", raising=False)
    monkeypatch.setattr("airunner_engine.settings.DEV_ENV", True)
    monkeypatch.setenv("DEV_ENV", "1")

    migration._seed_dev_accounts()

    assert bind.executed == []


def test_falsy_flag_values_do_not_seed(
    _guard: tuple[object, _FakeBind],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """An explicit "off" is honoured, as is anything unrecognised."""
    migration, bind = _guard
    for value in ("0", "false", "no", "off", "", "maybe"):
        monkeypatch.setenv("AIRUNNER_ALLOW_DEV_SEED", value)
        migration._seed_dev_accounts()
    assert bind.executed == []


def test_seed_runs_when_the_flag_is_set(
    _guard: tuple[object, _FakeBind],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """With the flag set, both dev accounts are inserted."""
    migration, bind = _guard
    monkeypatch.setenv("AIRUNNER_ALLOW_DEV_SEED", "1")

    migration._seed_dev_accounts()

    emails = [params["email"] for params in bind.insert_params()]
    assert emails == ["admin@example.com", "user@example.com"]


def test_truthy_flag_spellings_are_accepted(
    _guard: tuple[object, _FakeBind],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    migration, _ = _guard
    for value in ("1", "true", "TRUE", "yes", "on", " 1 "):
        monkeypatch.setenv("AIRUNNER_ALLOW_DEV_SEED", value)
        assert migration._dev_seed_allowed() is True


def test_seed_is_idempotent_when_the_flag_is_set(
    _guard: tuple[object, _FakeBind],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Running the seed twice still produces exactly one seed."""
    migration, bind = _guard
    monkeypatch.setenv("AIRUNNER_ALLOW_DEV_SEED", "1")

    migration._seed_dev_accounts()
    migration._seed_dev_accounts()

    emails = [params["email"] for params in bind.insert_params()]
    assert emails == ["admin@example.com", "user@example.com"]
