"""Local Node model entry for the RPC model list.

Split out of ``rpc_handlers`` to keep that module within
the file-size limit; behavior is unchanged.
"""

from __future__ import annotations

from typing import Any


def _node_llm_model_entry(kw: dict) -> dict[str, Any] | None:
    """Return the Local Node backend's model entry, if any.

    The node boot records its key-free backend summary on
    app state; hosted apps never set it, so this is ``None``
    there and the catalog answer is byte-identical.
    """
    state = getattr(getattr(kw.get("ws"), "app", None), "state", None)
    info = getattr(state, "local_node_llm", None)
    if not isinstance(info, dict) or not info.get("model"):
        return None
    return {
        "model_id": str(info["model"]),
        "display_name": str(info["model"]),
        "provider": str(info.get("provider", "")),
        "source": "local_node",
    }


def with_node_model(payload: dict, kw: dict) -> dict:
    """Prepend the node backend's model to a list payload."""
    entry = _node_llm_model_entry(kw)
    if entry is None:
        return payload
    return {
        **payload,
        "models": [entry, *payload.get("models", [])],
        "selected": payload.get("selected") or entry["model_id"],
        "default": entry["model_id"],
    }


__all__ = ["with_node_model"]
