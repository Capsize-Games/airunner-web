"""Storage and tenancy seam for the auth extension.

Auth reached straight into ``airunner_engine.database`` and
``airunner_engine.data.tenant``. That is the coupling standing between
this extension and living in its own package: every route, the
middleware and the CLI each imported the framework's session and tenant
machinery by name.

Everything auth actually needs from that machinery is seven operations —
two session scopes, three tenant-context calls, a schema-name lookup and
an engine factory. They are collected here behind
:class:`AuthStorageBackend` so auth codes against an interface, and
:class:`AirunnerAuthStorageBackend` implements it over the existing
framework calls.

This is deliberately *only* the storage/tenancy seam. Auth also reaches
for crypto (``dek_cache``, ``user_envelope``), settings, the signal
mediator, object storage and several ORM models; those are separate
concerns and would want their own interfaces rather than being folded
into a class named for storage.

Call sites use the module-level functions rather than fetching the
backend themselves, so swapping the implementation is one call to
:func:`set_auth_storage_backend` and touches nothing else.
"""

from __future__ import annotations

from typing import Any, ContextManager, Protocol, runtime_checkable


@runtime_checkable
class AuthStorageBackend(Protocol):
    """What auth needs from a database and its tenancy model."""

    def public_session(self) -> ContextManager[Any]:
        """Open a transaction against the shared/public schema."""
        ...

    def tenant_session(self) -> ContextManager[Any]:
        """Open a transaction against the active tenant's schema."""
        ...

    def tenant_scope(self, tenant_key: str) -> ContextManager[Any]:
        """Bind *tenant_key* for the duration of the block."""
        ...

    def set_tenant(self, tenant_key: str | None) -> Any:
        """Bind *tenant_key*, returning a token for :meth:`reset_tenant`."""
        ...

    def reset_tenant(self, token: Any) -> None:
        """Restore the tenant binding a *token* replaced."""
        ...

    def schema_for_key(self, tenant_key: str | None) -> str:
        """Return the schema name backing *tenant_key*."""
        ...

    def key_for_schema(self, schema: str) -> str | None:
        """Return the tenant key a *schema* name belongs to."""
        ...

    def create_engine(self, url: str, **kwargs: Any) -> Any:
        """Build a configured engine for *url*."""
        ...


class AirunnerAuthStorageBackend:
    """The default: AIRunner's own session and tenant machinery.

    Imports are function-local so that merely importing this module does
    not pull the framework's database stack in — which matters for the
    packaging this interface exists to enable.
    """

    def public_session(self) -> ContextManager[Any]:
        """Open a transaction against the shared/public schema."""
        from airunner_engine.database.session import public_session_scope

        return public_session_scope()

    def tenant_session(self) -> ContextManager[Any]:
        """Open a transaction against the active tenant's schema."""
        from airunner_engine.database.session import session_scope

        return session_scope()

    def tenant_scope(self, tenant_key: str) -> ContextManager[Any]:
        """Bind *tenant_key* for the duration of the block."""
        from airunner_engine.data.tenant import tenant_scope

        return tenant_scope(tenant_key)

    def set_tenant(self, tenant_key: str | None) -> Any:
        """Bind *tenant_key*, returning a token for :meth:`reset_tenant`."""
        from airunner_engine.data.tenant import set_tenant_key

        return set_tenant_key(tenant_key)

    def reset_tenant(self, token: Any) -> None:
        """Restore the tenant binding a *token* replaced."""
        from airunner_engine.data.tenant import reset_tenant_key

        reset_tenant_key(token)

    def schema_for_key(self, tenant_key: str | None) -> str:
        """Return the schema name backing *tenant_key*."""
        from airunner_engine.data.tenant import tenant_schema_for_key

        return tenant_schema_for_key(tenant_key)

    def key_for_schema(self, schema: str) -> str | None:
        """Return the tenant key a *schema* name belongs to."""
        from airunner_engine.data.tenant import tenant_key_from_schema

        return tenant_key_from_schema(schema)

    def create_engine(self, url: str, **kwargs: Any) -> Any:
        """Build a configured engine for *url*."""
        from airunner_engine.database.db.engine import (
            create_configured_engine,
        )

        return create_configured_engine(url, **kwargs)


_backend: AuthStorageBackend = AirunnerAuthStorageBackend()


def set_auth_storage_backend(backend: AuthStorageBackend) -> None:
    """Install *backend* as auth's storage and tenancy implementation."""
    global _backend
    _backend = backend


def get_auth_storage_backend() -> AuthStorageBackend:
    """Return the installed backend."""
    return _backend


def reset_auth_storage_backend() -> None:
    """Restore the AIRunner-backed default (used by tests)."""
    global _backend
    _backend = AirunnerAuthStorageBackend()


def public_session() -> ContextManager[Any]:
    """Open a transaction against the shared/public schema."""
    return _backend.public_session()


def tenant_session() -> ContextManager[Any]:
    """Open a transaction against the active tenant's schema."""
    return _backend.tenant_session()


def tenant_scope(tenant_key: str) -> ContextManager[Any]:
    """Bind *tenant_key* for the duration of the block."""
    return _backend.tenant_scope(tenant_key)


def set_tenant(tenant_key: str | None) -> Any:
    """Bind *tenant_key*, returning a token for :func:`reset_tenant`."""
    return _backend.set_tenant(tenant_key)


def reset_tenant(token: Any) -> None:
    """Restore the tenant binding a *token* replaced."""
    _backend.reset_tenant(token)


def schema_for_key(tenant_key: str | None) -> str:
    """Return the schema name backing *tenant_key*."""
    return _backend.schema_for_key(tenant_key)


def key_for_schema(schema: str) -> str | None:
    """Return the tenant key a *schema* name belongs to."""
    return _backend.key_for_schema(schema)


def create_engine(url: str, **kwargs: Any) -> Any:
    """Build a configured engine for *url*."""
    return _backend.create_engine(url, **kwargs)


__all__ = [
    "AuthStorageBackend",
    "AirunnerAuthStorageBackend",
    "get_auth_storage_backend",
    "set_auth_storage_backend",
    "reset_auth_storage_backend",
    "public_session",
    "tenant_session",
    "tenant_scope",
    "set_tenant",
    "reset_tenant",
    "schema_for_key",
    "key_for_schema",
    "create_engine",
]
