"""Tenant repair must exclude project models owned by shared schemas."""

import sys
import types

import pytest

from airunner_engine.database.setup_migrations import _gather_tenant_model_classes


def _stub_model(name: str, schema: str | None) -> types.SimpleNamespace:
    """Return a stand-in model class with a table schema marker."""
    table = types.SimpleNamespace(schema=schema)
    return types.SimpleNamespace(__tablename__=name, __table__=table)


def test_tenant_registry_includes_project_models(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Tenant set gains project models; shared ones stay out."""
    tenant = _stub_model("stub_tenant_widgets", None)
    shared = _stub_model("stub_shared_singletons", "public")
    module = types.SimpleNamespace(
        __all__=["StubTenantWidget", "StubSharedSingleton"],
        StubTenantWidget=tenant,
        StubSharedSingleton=shared,
    )
    monkeypatch.setitem(
        sys.modules, "projects.stubproj.server.models", module
    )
    monkeypatch.setenv("AIRUNNER_PROJECT", "stubproj")
    models = _gather_tenant_model_classes()
    names = {model.__tablename__ for model in models}
    assert "stub_tenant_widgets" in names
    assert "stub_shared_singletons" not in names
    assert "chatbots" in names
    assert "discord_gateway_servers" not in names
    assert "discord_gateway_channels" not in names
    assert "discord_gateway_message_logs" not in names
    assert all(model.__table__.schema is None for model in models)
