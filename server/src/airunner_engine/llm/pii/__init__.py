"""PII masking pipeline for LLM egress.

Mask personally identifiable information before text reaches a
third-party LLM provider; restore it after the response comes back.

See the PII-masking-before-LLM design doc under ``plans/`` for
architecture.
"""

from airunner_engine.llm.pii.masker import mask_messages, mask_text
from airunner_engine.llm.pii.restorer import restore_text
from airunner_engine.llm.pii.vault import PIIVault

__all__ = [
    "PIIVault",
    "mask_messages",
    "mask_text",
    "restore_text",
]
