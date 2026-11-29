"""Route hooks for :class:`ExtensionConfig`."""

from __future__ import annotations


class RouteHooksMixin:
    """Route/RPC config contributed by an extension.

    ``autodiscover_routes`` covers the simple case: one module with a
    ``router``, mounted at /api/v1/{name}. An extension that needs
    explicit prefixes, tags, dependencies or a non-default router
    attribute contributes full specs here instead.
    """

    def rpc_modules(self) -> list[str]:
        """Return dotted modules to import for their RPC-decorator
        side effects.

        The app is a WebSocket-only architecture: most endpoints are
        handlers registered with ``@_rpc_register`` rather than
        FastAPI routes, and importing the module is what registers
        them. See ``api/routes/__init__.py``.
        """
        return []

    def route_specs(self) -> list[tuple]:
        """Return route specs for ``api.server_routes.register_routes``.

        Each spec is ``(name, module, include_kwargs, deps)`` with an
        optional fifth element naming the router attribute when it is
        not ``router``.
        """
        return []

    def register_route_guards(self) -> None:
        """Register request guards, after routers are mounted.

        Called once per startup. Guards that must observe every route
        belong here rather than in :meth:`ExtensionConfig.ready`,
        which runs before route registration.
        """
