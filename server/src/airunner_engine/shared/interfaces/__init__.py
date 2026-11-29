"""Shared inference interfaces used by both edge and cloud implementations."""

from __future__ import annotations

from airunner_engine.shared.interfaces.llm_interface import (
    LLMInferenceInterface,
)
from airunner_engine.shared.interfaces.art_interface import (
    ArtInferenceInterface,
)
from airunner_engine.shared.interfaces.tts_interface import (
    TTSInferenceInterface,
)
from airunner_engine.shared.interfaces.stt_interface import (
    STTInferenceInterface,
)

__all__ = [
    "ArtInferenceInterface",
    "LLMInferenceInterface",
    "STTInferenceInterface",
    "TTSInferenceInterface",
]
