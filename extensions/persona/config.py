"""Extension configuration for the Persona extension."""

from airunner_engine.extensions.config import ExtensionConfig


class PersonaExtension(ExtensionConfig):
    """Configuration for the capsize-persona voice+memory integration.

    Registers no tools of its own: `ToolRegistry` is a single, global,
    process-wide registry with no per-project scoping, so a generic
    tool taking a free-text persona/conversation identifier would be
    reachable - with no tenant isolation - by every project sharing
    this AIRunner server. `server/provider.py`'s `PersonaProvider` is
    plain importable infrastructure instead; a project (e.g. uwuchat's
    `projects/uwuchat/server/tools/persona_memory_tools.py`) wraps it
    with its own safely-scoped tools that derive identity from request
    context, never from an LLM-suppliable argument.
    """

    name = "persona"
    label = "Persona"
    description = (
        "Voice-matched, memory-backed replies via the capsize-persona "
        "service — personas that remember facts per conversation"
    )
