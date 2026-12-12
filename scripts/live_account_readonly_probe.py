"""Live account READ-ONLY probe: autodetect + get_account + get_positions.

THIS FILE USED TO BE NAMED `live_dry_run.py`, AND THAT NAME WAS A LIE.

The old file hardcoded `os.environ["QNA_LIVE_TRADING"] = "1"` at module scope
and called `build_execution_manager(allow_live=True)`, which wires a REAL MT5
broker. A script called "dry run" places real orders on a real account. An
operator reading that filename has every reason to believe nothing real
happens, and that belief is the only thing standing between them and live
capital. The name was the defect, so the name is gone: this is what it
actually does, and it is now called that.

WHAT IT DOES NOW
  1. Requires the operator to opt in, with no default. `--i-understand-this-
     touches-a-live-account` must be passed explicitly.
  2. Requires the repo's fail-closed LiveModeGuard to PASS before any broker
     is built: MT5 connected + authenticated + login == 372044706 +
     server == "ValetaxIntl-Live2" + kill switch not engaged. A bare env var
     is not a gate; it is a wish.
  3. Reads only. `get_account()` and `get_positions()` are called; no order
     method is reachable from this module.

FAIL CLOSED, ALWAYS
  If the guard is unavailable, the kill switch is engaged, MT5 is unreachable,
  or the account is not the expected one, this exits non-zero and wires
  nothing. A probe that cannot confirm which account it is looking at must not
  report success — "unknown" is not "fine", and a silently-wrong account is
  the exact failure this guard exists to prevent.

Usage:
  python scripts/live_account_readonly_probe.py --i-understand-this-touches-a-live-account
"""
from __future__ import annotations

import argparse
import asyncio
import os
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent

# The exact string is spelled out rather than derived from a default, so that
# "I forgot the flag" fails loudly instead of selecting live by omission.
CONFIRM_FLAG = "--i-understand-this-touches-a-live-account"


def _require_explicit_opt_in(argv: list[str]) -> None:
    if CONFIRM_FLAG not in argv:
        print(
            "REFUSING TO RUN.\n"
            f"This probe connects to a REAL MT5 account (372044706 @ "
            "ValetaxIntl-Live2). It is read-only, but it is NOT a dry run and "
            "it is not paper mode.\n"
            f"To proceed, re-run with:\n    {CONFIRM_FLAG}\n",
            file=sys.stderr,
        )
        raise SystemExit(2)


def _assert_live_mode_authorized() -> None:
    """Refuse to proceed unless the repo's fail-closed live guard allows it.

    Deliberately fail-closed on ImportError: if the guard cannot be evaluated
    we do NOT continue on the assumption that it would have allowed us. A
    safety check that is missing at runtime has not passed, it has simply
    failed to run, and treating that as permission is how real money moves by
    accident.
    """
    os.environ["QNA_LIVE_TRADING"] = "1"
    os.environ["QNA_MT5_LIVE"] = "1"
    sys.path.insert(0, str(REPO_ROOT))
    try:
        from quant_nanggroe.engine.risk.kill_switch import KillSwitch
        from quant_nanggroe.engine.risk.live_mode_guard import get_live_mode_guard
    except ImportError as exc:
        print(f"LIVE MODE BLOCKED: live_mode_guard unavailable ({exc}).", file=sys.stderr)
        print("  An unevaluable guard is a refusal, not a pass.", file=sys.stderr)
        raise SystemExit(1) from exc

    guard = get_live_mode_guard(KillSwitch())
    try:
        status = guard.assert_live_mode(force_refresh=True)
    except RuntimeError as exc:
        print(f"LIVE MODE BLOCKED: {exc}", file=sys.stderr)
        raise SystemExit(1) from exc
    print(f"Live mode verified: {status.reason} (account {status.account_id})")


async def _main() -> int:
    _assert_live_mode_authorized()

    from quant_nanggroe.engine.execution.builder import build_execution_manager

    print("Building ExecutionManager allow_live=True (read-only probe)...")
    em = build_execution_manager(allow_live=True)
    brokers = em.get_brokers()
    print(f"Brokers: {list(brokers.keys())}")
    if not brokers:
        print("FAIL: no brokers wired")
        return 1
    broker = list(brokers.values())[0]
    print(f"Broker: {type(broker).__name__} name={getattr(broker, 'name', '?')}")
    try:
        acct = await broker.get_account()
        print(f"Account: balance={acct.balance} equity={acct.equity} buying_power={acct.buying_power}")
    except Exception as e:  # noqa: BLE001
        print(f"get_account FAIL: {type(e).__name__}: {e}")
        return 1
    try:
        positions = await broker.get_positions()
        print(f"Positions: {len(positions)}")
        for p in positions[:3]:
            print(f"  {p}")
    except Exception as e:  # noqa: BLE001
        print(f"get_positions FAIL: {type(e).__name__}: {e}")
        return 1
    print("READ-ONLY PROBE OK (no orders were placed)")
    return 0


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    _require_explicit_opt_in(argv)
    return asyncio.run(_main())


if __name__ == "__main__":
    raise SystemExit(main())
