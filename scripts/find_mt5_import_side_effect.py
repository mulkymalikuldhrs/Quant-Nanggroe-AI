"""Find WHICH import opens the MT5 session. Bisect, do not guess.

Diagnostic only. It calls account_info() (read-only) and never places an order.
The deny-all permission gate means no trade can be produced by an import.

Run: env -u PYTHONPATH PYTHONPATH=. .venv/Scripts/python.exe scripts/find_mt5_import_side_effect.py
"""
from __future__ import annotations

import importlib
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))

import MetaTrader5 as mt5  # noqa: E402

PKG = "quant_nanggroe"


def session_open() -> bool:
    try:
        return mt5.account_info() is not None
    except Exception:  # noqa: BLE001
        return False


def main() -> int:
    print("=" * 68)
    print("PHASE 1 — package roots")
    print("=" * 68)
    for name in (PKG, f"{PKG}.config", f"{PKG}.engine", f"{PKG}.api"):
        before = session_open()
        try:
            importlib.import_module(name)
        except Exception as exc:  # noqa: BLE001
            print(f"  {name:44s} IMPORT ERROR {type(exc).__name__}: {exc}")
            continue
        after = session_open()
        flag = "  <== OPENS MT5 SESSION" if (after and not before) else ""
        print(f"  {name:44s} session {'OPEN' if after else 'closed':6s}{flag}")
        if after and not before:
            print("\n  CULPRIT IS THE PACKAGE ITSELF - stop here.")
            return 1

    print()
    print("=" * 68)
    print("PHASE 2 — every api.routes module, one at a time")
    print("=" * 68)
    routes_dir = REPO / PKG / "api" / "routes"
    candidates = sorted(p.stem for p in routes_dir.glob("*.py") if p.stem != "__init__")
    culprits = []
    for stem in candidates:
        mod = f"{PKG}.api.routes.{stem}"
        before = session_open()
        try:
            importlib.import_module(mod)
        except Exception:  # noqa: BLE001
            # a route that fails to import is itself interesting, but it did
            # not open a session - report and move on
            continue
        after = session_open()
        if after and not before:
            culprits.append(mod)
            print(f"  {mod:44s} <== OPENS MT5 SESSION")
    if not culprits:
        print("  no single route opens it; the side effect is in app.py or a "
              "module-level statement outside api/routes")
    print()
    print("CULPRITS:", culprits or "none isolated")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
