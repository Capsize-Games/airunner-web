"""Pricing health diagnostic admin route."""

from __future__ import annotations

import logging
from typing import Any

from airunner_engine.api.routes.events_rpc import (
    _rpc_error_response,
    _rpc_register,
)
from airunner_engine.api.routes.token_usage_routes._superuser import (
    _require_superuser,
)

logger = logging.getLogger(__name__)

# Status spellings shared with the HTTP twin in admin_health_routes
# (the product client's pricing table renders these verbatim).
_STATUS_BY_ISSUE = {
    None: "OK",
    "zero_price": "$0",
    "not_in_cache": "NOT IN CATALOG",
}


def _usage_by_model(rows: list) -> dict[str, dict[str, Any]]:
    """Aggregate token totals and pipeline keys per model id."""
    usage: dict[str, dict[str, Any]] = {}
    for row in rows:
        mid = getattr(row, "model_id", None)
        if not mid:
            continue
        entry = usage.setdefault(mid, {"input": 0, "output": 0, "keys": set()})
        entry["input"] += int(getattr(row, "input_tokens", 0) or 0)
        entry["output"] += int(getattr(row, "output_tokens", 0) or 0)
        key = getattr(row, "pipeline_key", "")
        if key:
            entry["keys"].add(key)
    return usage


def _cached_prices(model_id: str) -> tuple[bool, float, float]:
    """Return (in_cache, input_price, output_price) for one model."""
    try:
        from airunner_engine.database.models.openrouter_model import (
            OpenRouterModel,
        )

        orow = (
            OpenRouterModel.objects.query()
            .filter(OpenRouterModel.model_id == model_id)
            .first()
        )
    except Exception:
        return False, 0.0, 0.0
    if orow is None:
        return False, 0.0, 0.0
    inp = float(getattr(orow, "input_price_per_mtok", 0) or 0)
    out = float(getattr(orow, "output_price_per_mtok", 0) or 0)
    return True, inp, out


def _pricing_entry(model_id: str, usage: dict[str, Any]) -> dict[str, Any]:
    """Build one pricing-health entry for *model_id*."""
    in_cache, inp, out = _cached_prices(model_id)
    if not in_cache:
        issue: str | None = "not_in_cache"
    elif inp == 0 and out == 0:
        issue = "zero_price"
    else:
        issue = None
    return {
        "model_id": model_id,
        "in_cache": in_cache,
        "input_price": inp,
        "output_price": out,
        "input_price_per_mtok": inp,
        "output_price_per_mtok": out,
        "issue": issue,
        "status": _STATUS_BY_ISSUE[issue],
        "total_input_tokens": usage["input"],
        "total_output_tokens": usage["output"],
        "pipeline_keys": sorted(usage["keys"]),
    }


def _load_usage_rows() -> list:
    """Return every pipeline_token_usage row (may raise)."""
    from airunner_engine.database.models.pipeline_token_usage import (
        PipelineTokenUsage,
    )

    return PipelineTokenUsage.objects.query().all()


def _health_body(rows: list) -> dict[str, Any]:
    """Build the pricing-health response body from usage rows."""
    usage = _usage_by_model(rows)
    results = [_pricing_entry(m, usage[m]) for m in sorted(usage)]
    return {
        "models_in_use": len(usage),
        "models_missing_pricing": sum(
            1 for r in results if r["issue"] is not None
        ),
        "entries": results,
    }


@_rpc_register("GET", "/api/admin/token-usage/pricing-health")
@_rpc_register("GET", "/api/v1/admin/pricing-health")
async def _pricing_health(body: dict, **kw: Any) -> dict[str, Any]:
    """Report pricing health for models in use (superuser only)."""
    if _require_superuser(kw.get("ws")) is None:
        return {"status": 403, "body": {"error": "Superuser required"}}
    try:
        rows = _load_usage_rows()
    except Exception as exc:
        return _rpc_error_response(exc, logger=logger, context="error")
    return {"status": 200, "body": _health_body(rows)}


def _sync_catalog_count() -> int:
    """Run the catalog sync and return the model count."""
    from airunner_engine.llm.openrouter_catalog import (
        sync_catalog,
    )

    return sync_catalog()


@_rpc_register("POST", "/api/v1/admin/pricing-health/fix")
async def _pricing_health_fix(body: dict, **kw: Any) -> dict[str, Any]:
    """Resync the catalog, then return fresh pricing health."""
    ws = kw.get("ws")
    if _require_superuser(ws) is None:
        return {"status": 403, "body": {"error": "Superuser required"}}
    try:
        count = _sync_catalog_count()
    except Exception as exc:
        return _rpc_error_response(
            exc, logger=logger, context="pricing-health fix sync"
        )
    if count == 0:
        return {
            "status": 502,
            "body": {
                "error": "Catalog sync returned 0 models — "
                "check OpenRouter connectivity"
            },
        }
    _clear_fetch_caches()
    return await _pricing_health(body, ws=ws)


def _clear_fetch_caches() -> None:
    """Clear fetch-failure caches so models retry fresh lookups."""
    try:
        from airunner_engine.api.routes.token_usage_routes import (
            _fetch_failed,
            _fetch_in_flight,
        )

        _fetch_failed.clear()
        _fetch_in_flight.clear()
    except ImportError:
        pass
