"""Mixin classes composing ``ExtensionConfig``.

Split out of ``config.py`` once its hook groups grew past the repo's
per-class/per-file line caps. Each mixin matches the extension
aggregator module it feeds (``celery_contributions.py``,
``route_contributions.py``, etc.) — see ``plans/repo-separation.md``
phase 1.
"""
