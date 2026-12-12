"""The API must actually boot.

Deleting `api/routes/_data.py` looked safe: the module was unmounted, a
targeted grep for `import _data` found nothing, and it held only synthetic
reference datasets. It was still imported by `api/routes/__init__.py` inside a
multi-line `from . import (...)` block, which a single-line pattern search does
not match. The result was an ImportError that would have taken the whole API
down at boot — found only because a test happened to import the package.

The route audit behind that deletion reported "_data.py: no importers anywhere"
and it was wrong. This file is the structural answer: import every module the
package declares, and mount every router, so a removed or renamed module fails
here instead of in production.
"""

from __future__ import annotations

import importlib
import pkgutil

import pytest


def test_routes_package_imports():
    """Catches a deleted module still listed in routes/__init__.py."""
    pkg = importlib.import_module("quant_nanggroe.api.routes")
    assert pkg.__all__, "routes package declares no modules"


def test_every_declared_route_module_exists():
    pkg = importlib.import_module("quant_nanggroe.api.routes")
    missing = []
    for name in pkg.__all__:
        try:
            importlib.import_module(f"quant_nanggroe.api.routes.{name}")
        except ModuleNotFoundError as exc:
            missing.append(f"{name}: {exc}")
    assert not missing, f"routes/__init__.py lists unreachable modules: {missing}"


def test_every_module_in_the_directory_is_declared():
    """The inverse: a module on disk that __init__ forgot is dead weight."""
    import quant_nanggroe.api.routes as pkg

    declared = set(pkg.__all__)
    on_disk = {
        m.name
        for m in pkgutil.iter_modules(pkg.__path__)
        if not m.name.startswith("__")
    }
    # Modules intentionally not re-exported.
    ignored = {"whatsapp", "e_feature_surface"}
    undeclared = on_disk - declared - ignored
    assert not undeclared, (
        f"modules present but not in routes.__all__ (so they are not imported "
        f"and not reachable): {sorted(undeclared)}"
    )


def test_app_module_imports():
    """The ASGI app is what actually serves traffic."""
    mod = importlib.import_module("quant_nanggroe.api.app")
    assert hasattr(mod, "create_app")


def _router_paths(module):
    """(methods, full_path) for a route module's own router."""
    r = getattr(module, "router", None)
    prefix = getattr(r, "prefix", "") or ""
    for route in getattr(r, "routes", []) or []:
        path = getattr(route, "path", None)
        if path is None:
            continue
        yield set(getattr(route, "methods", None) or []), prefix + path


def test_no_mutating_route_bypasses_authentication():
    """The invariant PATCH /config violated.

    AuthMiddleware.dispatch returns early for any path that does not start with
    "/api/". A mutating route resolved outside /api/ is therefore reachable
    with no token at all - and the config router wrote max_daily_loss_pct and
    max_drawdown_pct that way.

    Uses app.openapi() because most routers get their /api/ prefix from
    include_router(..., prefix=...) rather than from the router's own prefix,
    and this FastAPI version defers included routes into opaque
    _IncludedRouter objects. openapi() is the only place the fully resolved
    path table exists.
    """
    from quant_nanggroe.api.app import create_app

    paths = create_app().openapi()["paths"]
    unsafe = []
    for path, ops in paths.items():
        if path.startswith(("/api/", "/openapi.json", "/docs", "/redoc", "/")):
            pass
        for method in ops:
            if method.upper() in ("GET", "HEAD", "OPTIONS"):
                continue
            if not path.startswith(("/api/", "/auth/token")):
                unsafe.append(f"{method.upper()} {path}")
    assert not unsafe, (
        "mutating routes outside /api/ bypass authentication entirely: "
        f"{sorted(unsafe)}"
    )


def test_router_prefixes_resolve_to_sane_paths():
    """Prefix sanity on the resolved table.

    An earlier draft of this check flagged /config/files/config/files/{name} and
    /risk-config/risk-config, which looked like prefix duplication. They were an
    artifact of concatenating a router's own prefix with the include_router
    prefix in the test itself; the resolved table has no such paths. Kept as a
    cheap guard against a genuinely broken prefix appearing later.
    """
    from quant_nanggroe.api.app import create_app

    paths = create_app().openapi()["paths"]
    for path in paths:
        assert "//" not in path, f"empty path segment in {path!r}"
    assert any(p.startswith("/api/") for p in paths)


def test_fabricated_rl_endpoints_are_not_mounted():
    """`/api/rl` acted on random state and reported success; it must 404."""
    from quant_nanggroe.api.app import create_app

    paths = create_app().openapi()["paths"]
    assert not [p for p in paths if p.startswith("/api/rl")], sorted(
        p for p in paths if p.startswith("/api/rl")
    )


def test_config_router_is_under_api():
    from quant_nanggroe.api.routes import config as config_routes

    for methods, path in _router_paths(config_routes):
        assert path.startswith("/api/"), (
            f"{sorted(methods)} {path} is mounted outside /api/ and would "
            "bypass AuthMiddleware"
        )


def test_create_app_builds_and_serves_health():
    """A full app build catches a router whose import or prefix is broken."""
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    from quant_nanggroe.api.app import create_app

    app = create_app()
    assert isinstance(app, FastAPI)
    assert len(app.routes) > 30, f"suspiciously few routes: {len(app.routes)}"

    client = TestClient(app)
    resp = client.get("/health")
    # /health fail-closes to 503 when the fund is halted (no validated edge,
    # no reachable broker): /health must not answer 200 OK while trading is
    # refused. A 503 here is the HTTP-layer fail-closed working as designed
    # (api/app.py:565-570), not an auth or boot failure.
    assert resp.status_code in (200, 401, 403, 503), (
        f"/health returned an unexpected status: {resp.status_code}"
    )


def test_head_health_is_a_cheap_probe():
    """The dashboard latency badge uses HEAD; it must not be a 405."""
    from fastapi.testclient import TestClient

    from quant_nanggroe.api.app import create_app

    client = TestClient(create_app())
    resp = client.head("/health")
    assert resp.status_code in (200, 503), resp.status_code
    assert resp.content == b"", "HEAD /health must not serialize the health body"


def test_broker_list_is_served_without_a_redirect():
    """GET /api/brokers must answer directly.

    The trailing-slash redirect emits an absolute backend URL; the browser
    follows it cross-origin and the CORS preflight fails. The slashless path
    keeps every dashboard request on the same-origin Next proxy.
    """
    from quant_nanggroe.api.app import create_app

    paths = create_app().openapi()["paths"]
    assert "/api/brokers" in paths, sorted(p for p in paths if "brokers" in p)
    assert "get" in {m.lower() for m in paths["/api/brokers"]}


def test_no_removed_routes_came_back():
    """Spot-check the deletions so a revert cannot quietly restore them."""
    from quant_nanggroe.api.routes import trading, whatsapp

    trading_paths = {r.path for r in trading.router.routes}
    assert not [p for p in trading_paths if "purified" in p], (
        f"the /purified/* routes are back: "
        f"{sorted(p for p in trading_paths if 'purified' in p)}"
    )
    assert list(whatsapp.router.routes) == [], (
        "the dead whatsapp HTTP routes are back; the module is not mounted"
    )
