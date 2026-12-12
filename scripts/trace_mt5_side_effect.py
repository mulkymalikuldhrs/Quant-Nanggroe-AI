"""Trace the EXACT call site that opens the MT5 session during import.

The bisect gave a false positive: it reported api/routes/_data.py, but that
file contains no MT5 reference at all. It sorts first alphabetically, so
importing it executed api/routes/__init__.py first - which my Phase 1 never
tested. Guessing from a bisect is not evidence.

This wraps mt5.initialize / mt5.login and prints the real stack. Read-only:
it calls no order API, and the deny-all gate means no trade is possible.

Run: env -u PYTHONPATH PYTHONPATH=. .venv/Scripts/python.exe scripts/trace_mt5_side_effect.py
"""
from __future__ import annotations

import sys
import traceback
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))

import MetaTrader5 as mt5  # noqa: E402

REPO_S = str(REPO)
_hits: list[str] = []


def _wrap(name: str):
    orig = getattr(mt5, name)

    def wrapper(*a, **kw):  # noqa: ANN001, ANN002, ANN003
        stack = [f for f in traceback.extract_stack()[:-1]
                 if REPO_S in f.filename and "trace_mt5" not in f.filename]
        lines = "".join(
            f"    {Path(f.filename).relative_to(REPO).as_posix()}:{f.lineno}"
            f"  in {f.name}()   |  {f.line}\n"
            for f in stack[-8:]
        )
        _hits.append(f"mt5.{name}() called from:\n{lines or '    <no repo frame>'}")
        return orig(*a, **kw)

    return wrapper


for fn in ("initialize", "login", "login_info", "connect"):
    if hasattr(mt5, fn):
        setattr(mt5, fn, _wrap(fn))

print("=" * 70)
print("importing quant_nanggroe.api.app ...")
print("=" * 70)
try:
    import quant_nanggroe.api.app  # noqa: F401
except Exception as exc:  # noqa: BLE001
    print("import raised:", type(exc).__name__, exc)

print()
if _hits:
    for i, h in enumerate(_hits, 1):
        print(f"--- HIT {i} ---\n{h}")
    print(f"\nTOTAL MT5 CALLS DURING IMPORT: {len(_hits)}")
else:
    print("NO mt5.initialize/login/connect call was made at import time.")
    print("If a session is nevertheless open, something else opened it "
          "(another process, or a C-API path that bypasses these wrappers).")

ai = None
try:
    ai = mt5.account_info()
except Exception:  # noqa: BLE001
    pass
print(f"\naccount_info after import: "
      f"{'NONE (no session)' if ai is None else ai.login}")
