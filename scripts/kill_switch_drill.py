#!/usr/bin/env python3
"""Kill-switch drill in a controlled, isolated environment.

The runbook (`docs/runbooks/maintenance.md`, "Kill-Switch & Circuit-Breaker
Drill") cites this script. It must never write `data/kill_switch_state.json`,
never open a broker terminal, and never send an order to a real venue.

Isolation is established BEFORE any `KillSwitch` is constructed:

* `QNA_KILL_SWITCH_STATE_FILE` and `QNA_KILL_SWITCH_AUDIT_LOG` are
  unconditionally overwritten with temp paths. `configure_kill_switch_file()`
  is deliberately not used: it is a no-op when the env var is already set,
  which is exactly how a drill run from a production shell used to mutate the
  real halt.
* live-trading environment variables are removed for the duration.
* a dead `MetaTrader5` module is installed in `sys.modules` so no real SDK
  call is possible even if a future code path forgets a hook.
* the flatten execution-manager factory returns `None` and
  `_cancel_pending_at_boundary` is stubbed, because both run inside
  `activate(LEVEL_2/3)` and would otherwise build/use the live broker.

The drill then proves, against the real order gateway and a fake broker:

1. LEVEL_2 activation persists in an isolated state file and refuses new risk.
2. Risk-reducing orders are still allowed at LEVEL_2 (an operator is not
   trapped in a position).
3. LEVEL_3 persists as a full shutdown and refuses new risk.
4. LEVEL_3 reset is refused without approval, then succeeds through
   `approve_level3_deactivation()` + `deactivate()`.

The production state file is only read if ``--verify-prod-inactive`` is
passed. That check resolves the path from this script (never the caller's
cwd), fails closed on a missing/unreadable/malformed file, and fails if the
global slice or any account slice is active or has a non-``none`` level.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import tempfile
import types
from pathlib import Path
from typing import Any

from quant_nanggroe.engine.risk.kill_switch import (
    RESET_CONFIRMATION,
    KillSwitch,
    KillSwitchConfig,
    KillSwitchLevel,
)

PROJECT_ROOT = Path(__file__).resolve().parents[1]

STEP = "  "
DRILL_ACCOUNT = 999999999
_ENV_KEYS = (
    "QNA_KILL_SWITCH_STATE_FILE",
    "QNA_KILL_SWITCH_AUDIT_LOG",
    "QNA_LIVE_TRADING",
    "QNA_TRADING_ENABLED",
    "QNA_MT5X_ENABLED",
)
_CANCEL_STUB = {
    "attempted": False,
    "cancelled": 0,
    "failed": 0,
    "results": [],
    "reason": "drill stub: no broker is touched",
}


class _FakeBroker:
    """Records the requests the sanctioned gateway actually sends."""

    def __init__(self) -> None:
        self.sent: list[dict[str, Any]] = []

    def get_positions(self) -> list[dict[str, Any]]:
        # A readable book with an opposite position is what proves the
        # drill's risk-reducing exit is a reduction and not a new position.
        # An unreadable/empty book must be refused by the gateway (fail closed),
        # so the drill needs a real, contradictory-free book here.
        return [{"ticket": 900001, "symbol": "DRILL", "type": 1, "volume": 0.02}]

    def order_send(self, request: dict[str, Any]) -> dict[str, Any]:
        self.sent.append(request)
        return {"retcode": 0, "order": len(self.sent)}


class _DeadMT5(types.ModuleType):
    """A MetaTrader5 stand-in that can never reach a terminal."""

    def __init__(self) -> None:
        super().__init__("MetaTrader5")

    def orders_get(self, *args: Any, **kwargs: Any) -> list[Any]:
        return []

    def order_send(self, *args: Any, **kwargs: Any) -> Any:
        raise AssertionError("drill attempted MetaTrader5.order_send()")


def _inside(path: Path, root: Path) -> bool:
    return path.resolve().is_relative_to(root.resolve())


def _arm_switch(ks: KillSwitch, factory_calls: dict[str, int]) -> None:
    """Neutralize both broker entry points used by activate(LEVEL_2/3)."""

    def _factory() -> None:
        factory_calls["n"] += 1
        return None

    ks.set_flatten_execution_manager_factory(_factory)
    ks._cancel_pending_at_boundary = lambda *a, **k: dict(_CANCEL_STUB)


def _send(
    ks: KillSwitch,
    broker: _FakeBroker,
    *,
    risk_reducing: bool,
) -> Any:
    from quant_nanggroe.engine.execution.order_gateway import send_order_request

    return send_order_request(
        broker,
        {"action": 0, "symbol": "DRILL", "volume": 0.01, "type": 0},
        strategy="drill",
        risk_reducing=risk_reducing,
        kill_switch=ks,
    )


def _expect_refused(ks: KillSwitch, broker: _FakeBroker, *, code: str) -> str:
    from quant_nanggroe.engine.execution.order_gateway import OrderGatewayRefused

    try:
        _send(ks, broker, risk_reducing=False)
    except OrderGatewayRefused as exc:
        text = str(exc)
        if code not in text:
            raise AssertionError(f"expected {code} in refusal, got: {text}") from exc
        return text
    raise AssertionError("order gateway accepted new risk while the switch was active")


def _persisted(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _slice(state: dict[str, Any]) -> dict[str, Any]:
    return state.get("accounts", {}).get(str(DRILL_ACCOUNT), {})


def production_state_issues(path: Path) -> list[str]:
    """Return every reason the persisted state is not safely inactive.

    Missing, unreadable, malformed, and account-scoped halts all fail closed.
    Mirrors ``_normalise_state``: v2 has a ``global`` slice, while the legacy
    flat shape *is* the global slice.
    """
    if not path.is_file():
        return [f"production: state file missing at {path} — cannot verify inactivity"]
    try:
        raw = path.read_text(encoding="utf-8")
        data = json.loads(raw)
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        return [f"production: state file unreadable at {path}: {type(exc).__name__}: {exc}"]
    if not isinstance(data, dict):
        return [f"production: state file at {path} is not a JSON object"]

    if data.get("version") == 2:
        global_entry = data.get("global")
        accounts = data.get("accounts")
    else:
        global_entry = data
        accounts = data.get("accounts")
    if isinstance(accounts, dict):
        account_items = list(accounts.items())
    elif accounts in (None, {}):
        account_items = []
    else:
        return [f"production: accounts slice is not an object in {path}"]

    issues: list[str] = []

    def check(label: str, entry: Any) -> None:
        if not isinstance(entry, dict):
            issues.append(f"production: {label} slice is missing or not an object")
            return
        status = entry.get("status")
        level = entry.get("current_level")
        if status != "inactive":
            issues.append(f"production: {label} status={status!r} (expected 'inactive')")
        if level not in (None, "none"):
            issues.append(f"production: {label} current_level={level!r} (expected 'none')")
        if status == "inactive" and level is None:
            # Canonical v2 entries always persist both fields; a missing level
            # is unverified, not safely inactive.
            issues.append(f"production: {label} current_level is missing")

    check("global", global_entry)
    for name, entry in account_items:
        check(f"account {name}", entry)
    return issues


def main() -> int:
    parser = argparse.ArgumentParser(description="Isolated kill-switch drill")
    parser.add_argument(
        "--verify-prod-inactive",
        action="store_true",
        help="read-only check that the production state file is inactive",
    )
    args = parser.parse_args()

    failures: list[str] = []
    saved_env = {key: os.environ.get(key) for key in _ENV_KEYS}
    saved_mt5 = sys.modules.get("MetaTrader5")

    try:
        with tempfile.TemporaryDirectory(prefix="ks_drill_") as tmp:
            root = Path(tmp)
            state_file = root / "kill_switch_state.json"
            audit_log = root / "kill_switch_audit.jsonl"

            # Unconditional isolation. Do not call configure_kill_switch_file():
            # it refuses to overwrite an already-exported production path.
            os.environ["QNA_KILL_SWITCH_STATE_FILE"] = str(state_file)
            os.environ["QNA_KILL_SWITCH_AUDIT_LOG"] = str(audit_log)
            for key in ("QNA_LIVE_TRADING", "QNA_TRADING_ENABLED", "QNA_MT5X_ENABLED"):
                os.environ.pop(key, None)
            sys.modules["MetaTrader5"] = _DeadMT5()

            if not _inside(Path(os.environ["QNA_KILL_SWITCH_STATE_FILE"]), root):
                raise RuntimeError("state-file isolation failed before construction")
            if not _inside(Path(os.environ["QNA_KILL_SWITCH_AUDIT_LOG"]), root):
                raise RuntimeError("audit-log isolation failed before construction")

            config = KillSwitchConfig(level_2_cooldown_minutes=0)
            ks = KillSwitch(config=config, account=DRILL_ACCOUNT)
            if not _inside(Path(ks._ks_file), root):
                raise RuntimeError(f"KillSwitch state escaped the tempdir: {ks._ks_file}")
            if not _inside(Path(ks._audit_log_path), root):
                raise RuntimeError(f"KillSwitch audit escaped the tempdir: {ks._audit_log_path}")

            factory_calls = {"n": 0}
            _arm_switch(ks, factory_calls)
            broker = _FakeBroker()

            print("[1] LEVEL_2 in isolated state: new risk refused, exits allowed")
            ks.activate(KillSwitchLevel.LEVEL_2, reason="drill level_2")
            state = _persisted(state_file)
            slice_state = _slice(state)
            print(STEP + f"persisted account status/level: "
                  f"{slice_state.get('status')}/{slice_state.get('current_level')}")
            if slice_state.get("status") != "active":
                failures.append("level_2 persistence: account slice is not active")
            if slice_state.get("current_level") != "level_2":
                failures.append("level_2 persistence: account slice is not level_2")
            if state.get("global", {}).get("status") != "inactive":
                failures.append("scope: a synthetic-account drill wrote the global slice")
            if ks.can_trade():
                failures.append("level_2 containment: can_trade() returned True")
            else:
                print(STEP + "can_trade(): False (new risk refused)")
            if not ks.can_hold_positions():
                failures.append("level_2 containment: can_hold_positions() returned False")
            else:
                print(STEP + "can_hold_positions(): True (risk-reducing path open)")

            refusal = _expect_refused(ks, broker, code="KILL_SWITCH_ACTIVE")
            print(STEP + f"new risk refused: {refusal}")
            if broker.sent:
                failures.append("level_2 containment: a refused order reached the broker")

            _send(ks, broker, risk_reducing=True)
            if len(broker.sent) != 1:
                failures.append(
                    "level_2 risk-reducing: the gateway did not deliver the exit "
                    f"to the fake broker (sent={len(broker.sent)})"
                )
            else:
                print(STEP + "risk-reducing order allowed and delivered to fake broker")

            flatten = ks.flatten_state()
            print(STEP + f"flatten: status={flatten.get('status')} "
                  f"positions_open={flatten.get('positions_open')!r}")
            if flatten.get("status") != "failed":
                failures.append("flatten isolation: expected a failed (no-broker) flatten")
            if flatten.get("positions_open") is not None:
                failures.append("flatten isolation: positions_open was not UNKNOWN (None)")

            print("[2] LEVEL_3: full shutdown, persistence, approval-gated reset")
            _arm_switch(ks, factory_calls)
            ks.activate(KillSwitchLevel.LEVEL_3, reason="drill level_3")
            state = _persisted(state_file)
            slice_state = _slice(state)
            print(STEP + f"persisted account status/level: "
                  f"{slice_state.get('status')}/{slice_state.get('current_level')}")
            if slice_state.get("current_level") != "level_3":
                failures.append("level_3 persistence: account slice is not level_3")
            if ks.can_trade():
                failures.append("level_3 containment: can_trade() returned True")
            if ks.can_hold_positions():
                failures.append("level_3 containment: can_hold_positions() returned True")
            print(STEP + "can_trade()/can_hold_positions(): False/False (full shutdown)")

            _expect_refused(ks, broker, code="KILL_SWITCH_ACTIVE")
            if len(broker.sent) != 1:
                failures.append("level_3 containment: a refused order reached the broker")
            # LEVEL_3 deliberately refuses even risk-reducing orders
            # (can_hold_positions() is False). Record the design, do not fail it.
            from quant_nanggroe.engine.execution.order_gateway import OrderGatewayRefused

            try:
                _send(ks, broker, risk_reducing=True)
            except OrderGatewayRefused as exc:
                print(STEP + f"risk-reducing at LEVEL_3 refused by design: {exc}")
            else:
                failures.append("level_3 design drift: risk-reducing order was accepted")

            fresh = KillSwitch(config=config, account=DRILL_ACCOUNT)
            if not fresh.is_active:
                failures.append("restart semantics: a fresh switch did not see LEVEL_3")

            gate = ks.reset(RESET_CONFIRMATION)
            print(STEP + f"reset without approval -> {gate.get('status')}")
            if gate.get("status") != "APPROVAL_REQUIRED":
                failures.append("reset gate: LEVEL_3 reset did not require approval")
            if ks.deactivate(reason="drill without approval") is not None:
                failures.append("reset gate: deactivate() succeeded without approval")

            ks.approve_level3_deactivation()
            event = ks.deactivate(reason="drill approved")
            if event is None:
                failures.append("reset: approved deactivate() returned None")
            if ks.is_active:
                failures.append("reset: switch still active after approved deactivate()")
            if not ks.can_trade():
                failures.append("reset: can_trade() is still False after reset")
            after = _persisted(state_file)
            after_slice = _slice(after)
            print(STEP + f"persisted after reset: "
                  f"{after_slice.get('status')}/{after_slice.get('current_level')}")
            if after_slice.get("status") != "inactive":
                failures.append("reset persistence: account slice is not inactive")
            if KillSwitch(config=config, account=DRILL_ACCOUNT).is_active:
                failures.append("reset persistence: a fresh switch still sees a halt")

            if not audit_log.is_file():
                failures.append("audit trail: no JSONL events written")
            else:
                events = [
                    json.loads(line)
                    for line in audit_log.read_text(encoding="utf-8").splitlines()
                    if line.strip()
                ]
                kinds = {e.get("level") for e in events}
                print(STEP + f"audit events: {sorted(k for k in kinds if k)}")
                if "level_2" not in kinds or "level_3" not in kinds:
                    failures.append("audit trail: LEVEL_2/LEVEL_3 activation events missing")

            if factory_calls["n"] < 2:
                failures.append(
                    "flatten isolation: the injected no-broker factory was not used "
                    f"for both activations (calls={factory_calls['n']})"
                )
            print(STEP + f"flatten factory calls (no broker): {factory_calls['n']}")

        if args.verify_prod_inactive:
            prod = PROJECT_ROOT / "data" / "kill_switch_state.json"
            issues = production_state_issues(prod)
            if issues:
                print(f"[3] production state file (read-only): NOT VERIFIED — {prod}")
                for issue in issues:
                    print(f"    {issue}")
                failures.extend(issues)
            else:
                print(f"[3] production state file (read-only): inactive — {prod}")

    except Exception as exc:  # noqa: BLE001 - report, never pretend a pass
        failures.append(f"drill crashed: {type(exc).__name__}: {exc}")
    finally:
        if saved_mt5 is None:
            sys.modules.pop("MetaTrader5", None)
        else:
            sys.modules["MetaTrader5"] = saved_mt5
        for key, value in saved_env.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value

    if failures:
        print("\nDRILL FAILED:")
        for failure in failures:
            print(f"  - {failure}")
        return 1
    print("\nDRILL PASSED (isolated environment; production state and broker untouched)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
