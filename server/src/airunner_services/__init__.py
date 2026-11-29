"""Deprecated alias for :mod:`airunner_engine`.

``airunner_services`` was the engine's original package name. It
collided with the desktop app's own, unrelated ``airunner_services``
package, so the engine was renamed to ``airunner_engine``. This alias
keeps `import airunner_services...` working for one release and will
be removed afterward — switch to ``airunner_engine`` directly.
"""
from __future__ import annotations

import importlib
import importlib.abc
import importlib.machinery
import importlib.util
import sys
import warnings
from types import ModuleType
from typing import Optional, Sequence

_OLD_PREFIX = __name__
_NEW_PREFIX = "airunner_engine"


def _warn(old_name: str, new_name: str) -> None:
    warnings.warn(
        f"{old_name} is deprecated; import {new_name} instead.",
        DeprecationWarning,
        stacklevel=3,
    )


class _AliasLoader(importlib.abc.Loader):
    """Binds an ``airunner_services.*`` name to the real module."""

    def __init__(self, real_name: str) -> None:
        self._real_name = real_name

    def create_module(
        self, spec: importlib.machinery.ModuleSpec
    ) -> ModuleType:
        return importlib.import_module(self._real_name)

    def exec_module(self, module: ModuleType) -> None:
        """No-op: the real module already ran on import above."""


class _AliasFinder(importlib.abc.MetaPathFinder):
    """Redirects ``airunner_services.*`` imports to ``airunner_engine.*``."""

    def find_spec(
        self,
        fullname: str,
        path: Optional[Sequence[str]],
        target: Optional[ModuleType] = None,
    ) -> Optional[importlib.machinery.ModuleSpec]:
        is_old = fullname == _OLD_PREFIX or fullname.startswith(
            _OLD_PREFIX + "."
        )
        if not is_old:
            return None
        real_name = _NEW_PREFIX + fullname[len(_OLD_PREFIX):]
        if importlib.util.find_spec(real_name) is None:
            return None
        _warn(fullname, real_name)
        return importlib.util.spec_from_loader(
            fullname, _AliasLoader(real_name)
        )


sys.meta_path.insert(0, _AliasFinder())
_warn(_OLD_PREFIX, _NEW_PREFIX)
sys.modules[__name__] = importlib.import_module(_NEW_PREFIX)
