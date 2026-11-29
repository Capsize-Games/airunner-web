"""Extension configuration for the Social extension."""

from airunner_engine.extensions.config import ExtensionConfig


class SocialExtension(ExtensionConfig):
    """Configuration for the capsize-social account-actions integration.

    Registers no tools of its own - same reasoning as the persona
    extension: `ToolRegistry` is a single, global, process-wide
    registry with no per-project scoping, and posting to real, named
    social accounts is exactly the kind of side effect that needs to
    stay gated by a project's own scoping/authorization, not just
    available to any project sharing this server. `server/provider.py`'s
    `SocialProvider` is plain importable infrastructure instead; a
    project (e.g. uwuchat's
    `projects/uwuchat/server/tools/social_action_tools.py`) wraps it
    with its own admin-gated tools.
    """

    name = "social"
    label = "Social"
    description = (
        "Bluesky/Discord account actions via the capsize-social "
        "service — post and send as a named, pre-configured account"
    )
