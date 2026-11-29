"""Shared bootstrap file requirements for BRIA RMBG.

briaai/RMBG-2.0 is CC BY-NC 4.0 (non-commercial). Factory jobs
must not use the /art/remove-background route.
"""

from __future__ import annotations

RMBG_FILES: dict[str, list[str]] = {
    "briaai/RMBG-2.0": [
        "config.json",
        "model.safetensors",
        "preprocessor_config.json",
        "BiRefNet_config.py",
        "birefnet.py",
    ],
}


__all__ = ["RMBG_FILES"]
