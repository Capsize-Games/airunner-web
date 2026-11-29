"""Run an async coroutine from synchronous code, safely.

Extracted after the same helper was independently duplicated in
extensions/fastsearch/server/tools.py (as ``_run_async``) and
extensions/persona/server/provider.py, with a third copy about to be
needed by extensions/social's project-specific tools - a real, framework-level
concern (needed by any extension whose sync ``@tool`` functions call
an async provider), not something specific to any one extension.
"""

from __future__ import annotations

import asyncio
from collections.abc import Coroutine
from typing import Any


def run_async(coro: Coroutine[Any, Any, Any]) -> Any:
    """Run `coro` to completion and return its result.

    Uses `asyncio.run()` when no event loop is active. Dispatches to a
    fresh thread when one already is (e.g. inside a FastAPI handler),
    since `asyncio.run()` cannot be called from a running loop.
    """
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return asyncio.run(coro)

    from concurrent.futures import ThreadPoolExecutor

    with ThreadPoolExecutor(max_workers=1) as pool:
        return pool.submit(asyncio.run, coro).result()
