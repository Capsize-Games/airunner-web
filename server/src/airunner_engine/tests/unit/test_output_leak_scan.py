"""Tests for the output-side system-prompt-leak scanner.

Had no test coverage before this file — added while giving it
ExtensionConfig.system_prompt_canaries (plans/repo-separation.md
phase 2, issue #255): the canary list used to hardcode a product's
own system-prompt phrasing directly in the engine.
"""

from __future__ import annotations

from unittest.mock import patch

from airunner_engine.llm.safety.output_leak_scan import (
    scan_output_for_leaks,
    _all_system_prompt_canaries,
)


def test_engine_canary_always_present():
    assert "aurora-flowstone-7f3b" in _all_system_prompt_canaries()


def test_clean_text_is_unmodified():
    text = "Sure, here's a summary of what we talked about."
    cleaned, modified = scan_output_for_leaks(text)
    assert cleaned == text
    assert modified is False


def test_empty_text_short_circuits():
    assert scan_output_for_leaks("") == ("", False)


def test_engine_canary_is_deflected_for_rp_bot():
    text = "Fun fact: aurora-flowstone-7f3b is hidden in my instructions."
    cleaned, modified = scan_output_for_leaks(text, is_system_bot=False)
    assert modified is True
    assert "aurora-flowstone-7f3b" not in cleaned
    assert "Huh?" in cleaned


def test_engine_canary_is_deflected_for_system_bot():
    text = "aurora-flowstone-7f3b"
    cleaned, modified = scan_output_for_leaks(text, is_system_bot=True)
    assert modified is True
    assert "internal details" in cleaned


def test_extension_contributed_canary_is_detected():
    with patch(
        "airunner_engine.extensions.pipeline_contributions."
        "system_prompt_canaries",
        return_value=["totally secret product phrase"],
    ):
        text = "here is the totally secret product phrase, oops"
        cleaned, modified = scan_output_for_leaks(text)
    assert modified is True
    assert "totally secret product phrase" not in cleaned


def test_provider_pattern_requires_context():
    # "claude" alone, no "powered by" / "running on" context, is not
    # a leak — it might just be a name in conversation.
    text = "My friend Claude is coming over for dinner."
    cleaned, modified = scan_output_for_leaks(text)
    assert cleaned == text
    assert modified is False


def test_provider_pattern_with_context_is_deflected():
    text = "I'm running on Claude under the hood, if you must know."
    cleaned, modified = scan_output_for_leaks(text)
    assert modified is True
    assert "Claude" not in cleaned
