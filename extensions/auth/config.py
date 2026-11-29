"""Extension configuration for the Auth extension."""

from airunner_engine.extensions.config import ExtensionConfig
from extensions.auth.server.billing_provider import (
    register as _register_billing,
)

# Claim billing for this deployment at import, not in ExtensionConfig
# .__init__: the loader constructs configs inside a bare
# ``except Exception: pass`` (``ExtensionLoader._extract_config``), so a
# failure there would silently drop the whole auth extension. Raised
# here it propagates out of ``importlib.import_module`` instead, where
# the loader only swallows ModuleNotFoundError — a broken registration
# stops the server rather than quietly leaving every tier cap
# unlimited.
_register_billing()


class AuthExtension(ExtensionConfig):
    name = "auth"
    label = "Authentication"
    description = (
        "User registration, login, and JWT-based authentication"
    )
