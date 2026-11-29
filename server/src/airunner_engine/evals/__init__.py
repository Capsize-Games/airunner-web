"""Persona and memory eval suite for roleplaying chatbots."""

from airunner_engine.evals.base_eval import EvalBase
from airunner_engine.evals.persona_fidelity_eval import PersonaFidelityEval
from airunner_engine.evals.memory_coherence_eval import MemoryCoherenceEval

__all__ = [
    "EvalBase",
    "PersonaFidelityEval",
    "MemoryCoherenceEval",
]
