"""Service-owned runtime memory helpers."""

from airunner_engine.utils.memory.clear_memory import clear_memory
from airunner_engine.utils.memory.gpu_memory_stats import gpu_memory_stats
from airunner_engine.utils.memory.is_ampere_or_newer import (
    is_ampere_or_newer,
)
from airunner_engine.utils.memory.runtime_flags import apply_cudnn_benchmark

__all__ = [
    "apply_cudnn_benchmark",
    "clear_memory",
    "gpu_memory_stats",
    "is_ampere_or_newer",
]
