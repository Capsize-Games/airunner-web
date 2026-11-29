"""Shared utilities for LLM-powered character generation."""

from __future__ import annotations

import json
import re


def build_character_prompt(
    species: str,
    gender: str,
    vibe: str,
    quirk: str,
    affinity: str,
    age_era: str,
) -> tuple[str, str]:
    """Return (system_content, user_content) for the character-generator."""
    system = (
        "You are a character creator for a social AI companion app."
        " Generate a JSON object with exactly these string fields:\n"
        '- "name": a creative name fitting the species and vibe\n'
        '- "personality": 2-3 sentences describing their personality\n'
        '- "backstory": one evocative sentence about their origin\n'
        '- "greeting": a short first message they would send, in character\n'
        "FORMATTING: Never use em-dashes or en-dashes in any field,"
        " especially \"greeting\"."
        " Use a comma, period, or ellipsis instead.\n\n"
        "Respond ONLY with a valid JSON object. No markdown, no extra text."
    )
    user = (
        f"Create a character:\n"
        f"Species: {species}\nGender: {gender}\nVibe: {vibe}\n"
        f"Quirk: {quirk}\nCosmic Affinity: {affinity}\nAge Era: {age_era}"
    )
    return system, user


def _clean_for_json(text: str) -> str:
    """Strip markdown fences and trailing backticks from *text*."""
    return (
        re.sub(r"```(?:json)?\s*", "", text).strip().rstrip("`").strip()
    )


def parse_llm_json(content: str) -> dict:
    """Extract and parse JSON from an LLM response.

    Tries outside <think> tags first, then inside (fallback).

    Raises:
        ValueError: if no JSON is found or parsing fails.
    """
    # Candidates: content with thinking stripped first, then raw content
    without_think = re.sub(
        r"<think>.*?</think>", "", content, flags=re.DOTALL
    )
    for candidate in (without_think, content):
        cleaned = _clean_for_json(candidate)
        start = cleaned.find("{")
        if start == -1:
            continue
        try:
            data, _ = json.JSONDecoder().raw_decode(cleaned, start)
            return data
        except json.JSONDecodeError:
            continue
    raise ValueError("LLM did not return JSON")
