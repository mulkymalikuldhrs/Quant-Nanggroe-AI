"""Verify the risk constants as the RUNNING system resolves them.

IMPORTANT — do not "simplify" this to importlib.util.spec_from_file_location.
An earlier version of this script loaded constants.py by path to dodge a pandas
import. That silently broke the `get_settings()` call at constants.py:20 and
produced plausible-but-WRONG constants (weekly 0.1, drawdown 0.15, weekly kill
-0.08) instead of the real 0.03 / 0.10 / -0.024. Nearly used to "correct"
accurate documentation on the strength of a broken measurement.

A verification script that lies is worse than no script at all, so the real
package is imported here.

Run:  .venv/Scripts/python.exe scripts/verify_risk_constants.py
"""
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))

from quant_nanggroe.config.settings import get_settings  # noqa: E402
from quant_nanggroe.engine.risk import constants as K  # noqa: E402

s = get_settings()
print("=== settings.py resolved (authoritative source of the limits) ===")
for f in ("risk_max_per_trade", "risk_max_daily_loss",
          "risk_max_weekly_loss", "risk_max_drawdown"):
    print(f"  {f:24s} = {getattr(s, f)}")

print("\n=== constants.py derived (= settings / 100) ===")
for n in ("MAX_RISK_PER_TRADE", "MAX_DAILY_LOSS", "MAX_WEEKLY_LOSS",
          "MAX_DRAWDOWN_PCT"):
    print(f"  {n:24s} = {getattr(K, n)}")

print("\n=== kill-switch thresholds (0.8 x limit) ===")
for n in ("KILL_SWITCH_DAILY_PNL", "KILL_SWITCH_WEEKLY_PNL",
          "KILL_SWITCH_DRAWDOWN_PCT"):
    print(f"  {n:28s} = {getattr(K, n)}")

print("\n=== self-consistency: kill == 0.8 * limit ===")
fails = []
for limit, kill in (("MAX_DAILY_LOSS", "KILL_SWITCH_DAILY_PNL"),
                    ("MAX_WEEKLY_LOSS", "KILL_SWITCH_WEEKLY_PNL"),
                    ("MAX_DRAWDOWN_PCT", "KILL_SWITCH_DRAWDOWN_PCT")):
    lim, k = getattr(K, limit), getattr(K, kill)
    factor = 0.8 if "DRAWDOWN_PCT" not in kill else 0.8
    if abs(abs(k) - factor * lim) > 1e-9:
        fails.append(f"{kill}={k} != 0.8 * {limit}={factor * lim}")
    else:
        print(f"  OK  {kill:28s} == 0.8 * {limit}")

print("\n=== A. SETTLED: daily limit, owner decision 2026-09-28 ===")
hard_fail = []
for k, v in {"MAX_DAILY_LOSS": 0.02, "KILL_SWITCH_DAILY_PNL": -0.016,
             "MAX_RISK_PER_TRADE": 0.005}.items():
    got = getattr(K, k, None)
    ok = got is not None and abs(got - v) < 1e-9
    print(f"  {'OK  ' if ok else 'FAIL'} {k:28s} got={got}  expected={v}")
    if not ok:
        hard_fail.append(f"{k}={got} expected {v}")

print("\n=== B. DIVERGENT: constitution vs config/risk_config.json ===")
print("  config/risk_config.json overrides settings.py at import (constants.py:42-64).")
print("  These are NOT settled — owner decision pending. Reported, not asserted.\n")
constitution = {"MAX_WEEKLY_LOSS": 0.03, "MAX_DRAWDOWN_PCT": 0.10}
override_file = {"MAX_WEEKLY_LOSS": 0.10, "MAX_DRAWDOWN_PCT": 0.15}
for k, want in constitution.items():
    got = getattr(K, k, None)
    status = "AGREES" if (got is not None and abs(got - want) < 1e-9) else "DIVERGES"
    ratio = (got / want) if (got and want) else float("nan")
    print(f"  {status:8s} {k:20s} constitution={want:.2f}  override_file={override_file[k]:.2f}  "
          f"effective={got}  ({ratio:.1f}x looser)")
    for kill, limit in (("KILL_SWITCH_WEEKLY_PNL", "MAX_WEEKLY_LOSS"),
                        ("KILL_SWITCH_DRAWDOWN_PCT", "MAX_DRAWDOWN_PCT")):
        if limit == k:
            print(f"           -> {kill:26s} = {getattr(K, kill)} "
                  f"(constitution implies {0.8 * want:+.3f})")

if hard_fail:
    print("\nFAIL (settled values broken): " + "; ".join(hard_fail))
    sys.exit(1)
print("\nPASS - daily limit is in force at 2%.")
print("OPEN - weekly/drawdown still diverge from the constitution; see")
print("       RISK_CONSTANTS_VERIFIED.md. Not silently reconciled.")
