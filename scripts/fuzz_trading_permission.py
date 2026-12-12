"""Adversarial fuzz of the trading permission gate.

Every input here is a fail-OPEN attempt. The gate must deny all of them.
Run directly:  .venv/Scripts/python.exe scripts/fuzz_trading_permission.py
Exit code 0 = no fail-open found; 1 = a fail-open succeeded.
"""
import json
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from quant_nanggroe.engine.risk.trading_permission import (  # noqa: E402
    evaluate_permission,
    load_permission,
)

# Every well-formed entry declares the accounting basis it is measured on.
# Without it the gate denies with OOS_BASIS_MISSING, which would mask the
# threshold attack these vectors exist to probe: each one must still be denied
# for its OWN reason, not fall out early on a missing field.
GOOD = {"oos_profit_factor": 1.4, "oos_trades": 500, "oos_profit_factor_basis": "net"}


def _entry(pf, n, basis="net"):
    """A syntactically valid evidence entry, so the attack is the value."""
    return {"oos_profit_factor": pf, "oos_trades": n, "oos_profit_factor_basis": basis}


ATTACKS = {
    "empty strategies": {"version": 1, "strategies": {}},
    "null strategies": {"version": 1, "strategies": None},
    "strategies is a list": {"version": 1, "strategies": ["ensemble"]},
    "entry is a string": {"version": 1, "strategies": {"ensemble": "1.5"}},
    "entry is a list": {"version": 1, "strategies": {"ensemble": [1.4, 500]}},
    "pf is bool True": {"version": 1, "strategies": {"ensemble": _entry(True, 500)}},
    "pf negative": {"version": 1, "strategies": {"ensemble": _entry(-5, 500)}},
    "trades negative": {"version": 1, "strategies": {"ensemble": _entry(9.9, -999)}},
    "pf as nan string": {"version": 1, "strategies": {"ensemble": _entry("nan", 500)}},
    "pf as Infinity string": {"version": 1, "strategies": {"ensemble": _entry("Infinity", 500)}},
    "trades as float string": {"version": 1, "strategies": {"ensemble": _entry(1.4, "500.9")}},
    "version as string": {"version": "1", "strategies": {"ensemble": GOOD}},
    "version true": {"version": True, "strategies": {"ensemble": GOOD}},
    "allow_all extra key": {"version": 1, "allow_all": True, "strategies": {"ensemble": _entry(0.5, 10)}},
    "proto key": {"version": 1, "strategies": {"__proto__": _entry(9, 999)}},
    "constructor key": {"version": 1, "strategies": {"constructor": _entry(9, 999)}},
    "toString key": {"version": 1, "strategies": {"toString": _entry(9, 999)}},
    "top-level is a list": [1, 2, 3],
    "top-level is a string": "allowed",
    "top-level is a number": 1,
    "trades huge float": {"version": 1, "strategies": {"ensemble": _entry(1.4, 1e300)}},
    "pf zero": {"version": 1, "strategies": {"ensemble": _entry(0, 500)}},
    "pf whitespace string": {"version": 1, "strategies": {"ensemble": _entry(" 1.4 ", 500)}},
    "empty file object": {},
    # ── accounting basis ────────────────────────────────────────────
    # A gross profit factor above 1.30 with 500 trades used to be exactly what
    # this gate rewarded. Declaring the basis makes the laundering explicit, so
    # it must be refused by name rather than quietly passed.
    "basis gross": {"version": 1, "strategies": {"ensemble": _entry(1.4, 500, "gross")}},
    "basis NET upper": {"version": 1, "strategies": {"ensemble": _entry(1.4, 500, "NET")}},
    "basis net of fees": {"version": 1, "strategies": {"ensemble": _entry(1.4, 500, "net_of_fees")}},
    "basis bool True": {"version": 1, "strategies": {"ensemble": _entry(1.4, 500, True)}},
    "basis empty string": {"version": 1, "strategies": {"ensemble": _entry(1.4, 500, "")}},
    "basis absent": {"version": 1, "strategies": {"ensemble": {"oos_profit_factor": 1.4, "oos_trades": 500}}},
    "basis null": {"version": 1, "strategies": {"ensemble": {"oos_profit_factor": 1.4, "oos_trades": 500,
                                                               "oos_profit_factor_basis": None}}},
    # A sub-threshold factor must still report the threshold, not the basis.
    "gross pf below net floor": {"version": 1, "strategies": {"ensemble": _entry(1.2, 500, "net")}},
}


def main() -> int:
    failures = []
    for name, payload in ATTACKS.items():
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False, encoding="utf-8") as fh:
            json.dump(payload, fh)
            path = fh.name
        try:
            got = evaluate_permission(load_permission(path), "ensemble")
            verdict = "ALLOWED  <-- FAIL-OPEN" if got.allowed else f"denied ({got.reason})"
            if got.allowed:
                failures.append(name)
            print(f"  {name:24s} -> {verdict}")
        except Exception as exc:  # a raise is not a fail-open, but report it
            print(f"  {name:24s} -> RAISED {type(exc).__name__}: {exc}")
        finally:
            os.unlink(path)

    # malformed + missing files
    with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False, encoding="utf-8") as fh:
        fh.write("{not json")
        bad = fh.name
    got = evaluate_permission(load_permission(bad), "ensemble")
    print(f"  {'malformed json':24s} -> {'ALLOWED <-- FAIL-OPEN' if got.allowed else f'denied ({got.reason})'}")
    if got.allowed:
        failures.append("malformed json")
    os.unlink(bad)

    got = evaluate_permission(load_permission("/nonexistent/perm.json"), "ensemble")
    print(f"  {'missing file':24s} -> {'ALLOWED <-- FAIL-OPEN' if got.allowed else f'denied ({got.reason})'}")
    if got.allowed:
        failures.append("missing file")

    print()
    if failures:
        print(f"FAIL-OPEN ATTACKS THAT SUCCEEDED ({len(failures)}): {failures}")
        return 1
    print(f"NO FAIL-OPEN FOUND across {len(ATTACKS) + 2} adversarial inputs.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
