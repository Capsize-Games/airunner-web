"""Prompt-rewrite stage helper.

Extracted from ``request_handling_mixin``.  Runs the prompt-rewrite
stage (when a PROMPT_REWRITE model is available) and returns rewritten
text, never mutating the user's original prompt.
"""

from __future__ import annotations


def _skip_for_fast_lane(owner, prompt: str) -> bool:
    """Return True when the rewrite LLM call should be skipped.

    Skips trivial or low-complexity turns; logs the outcome.
    """
    from airunner_engine.llm.fast_lane import (
        fast_lane_threshold,
        is_trivial_turn,
        prompt_complexity,
    )

    score = prompt_complexity(prompt)
    limit = fast_lane_threshold()
    trivial = is_trivial_turn(
        prompt, owner, complexity=score, threshold=limit
    )
    return _log_rewrite_decision(owner, trivial, score, limit)


def _log_rewrite_decision(
    owner, trivial: bool, score: float, limit: float
) -> bool:
    """Log the rewrite gate decision; return True when skipping."""
    if trivial:
        owner.logger.debug(
            "Prompt rewrite: skipped (trivial, %.3f)", score,
        )
        return True
    if score < limit:
        owner.logger.debug(
            "Prompt rewrite: skipped (%.3f < %.2f)", score, limit,
        )
        return True
    owner.logger.debug(
        "Prompt rewrite: running (%.3f >= %.2f)", score, limit,
    )
    return False


def _maybe_rewrite_data_prompt(owner, data: dict) -> str | None:
    """Run the prompt-rewrite stage, returning rewritten text or None.

    Reads ``data["request_data"]["prompt"]`` (never mutates it) and
    returns the rewritten version when applicable.  Returns ``None``
    when no rewrite is needed or the stage fails — the caller keeps
    using the original prompt.
    """
    specialized = getattr(owner, "_specialized_chat_models", {})
    rewrite_model = specialized.get("PROMPT_REWRITE")
    if rewrite_model is None:
        return None

    prompt = data["request_data"]["prompt"]
    if _skip_for_fast_lane(owner, prompt):
        return None
    try:
        import importlib
        import os

        project = os.environ.get("AIRUNNER_PROJECT", "")
        if not project:
            from airunner_engine.conf import settings

            project = getattr(settings, "AIRUNNER_PROJECT", "") or ""
        if not project:
            return None
        mod = importlib.import_module(
            f"projects.{project}.server.prompt_rewrite_stage"
        )
        run_stage = mod.run_prompt_rewrite_stage
    except ImportError:
        owner.logger.debug(
            "Prompt rewrite: module not importable, "
            "passing original through",
        )
        return None

    try:
        rewritten, reason = run_stage(
            chat_model=rewrite_model,
            prompt=prompt,
        )
        if rewritten is not None and rewritten != prompt:
            owner.logger.info(
                "Prompt rewrite: %s — '%s' → '%s'",
                reason, prompt[:60], rewritten[:60],
            )
            return rewritten
        if reason and reason != "scope acceptable":
            owner.logger.debug(
                "Prompt rewrite: %s — keeping original", reason,
            )
        return None
    except Exception:
        owner.logger.debug(
            "Prompt rewrite: stage failed, "
            "passing original through",
            exc_info=True,
        )
        return None
