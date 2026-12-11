"""Every raw MT5 order send must live on an allowlisted, named path.

The defect this pins: five call sites reached ``mt5.order_send`` directly,
bypassing the kill switch, the trading-permission (edge) gate, and the
constitutional size cap. Those sends now go through
``quant_nanggroe.engine.execution.order_gateway.send_order_request``.

Two properties are asserted:

1. STATIC: an AST scan of the repo (not a grep — a comment naming
   ``order_send`` must not count, and a call must) finds raw sends in exactly
   the allowlisted files. A new bypass fails here. The diagnostic probe is
   strictly read-only and is not an exception.
2. BEHAVIOURAL: with a level_3 halt on disk, a routed risk-reducing site is
   refused before the broker sees anything; with a level_1 halt (trading
   stopped, holding still allowed) the same site still sends. An exit must
   never be trapped, and an entry must never slip through a halt.

The allowlist is filenames, not line numbers: line numbers churn on every
unrelated edit and would make the check either noisy or silently stale.
"""
from __future__ import annotations

import ast
import json
import os
import subprocess
from datetime import datetime, timezone
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]

#: Directories that cannot contain a live order path, or that vendor code.
SKIP_DIRS = {
    ".git", ".venv", ".uv-cache", "venv", "site-packages", "__pycache__",
    ".pytest_cache", ".mypy_cache", ".ruff_cache", "node_modules", "_attic",
    "archive", "tests", "build", "dist",
    # runtime outputs / vendored research trees, not importable engine code
    "data", "logs", "backups", "cache", "results", "audit_evidence",
    "paper_state", "graphify-out", "electron-app",
}

#: file -> number of raw ``order_send`` CALLS it is allowed to contain.
#:
#: * ``connectors/mt5_broker.py`` was routed through ``send_order_request`` on
#:   2026-12-02 and now holds zero raw sends
#: * ``exchange/mt5_broker.py`` was routed through ``send_order_request`` and
#:   now holds zero raw sends (2026-12-01)
#: No raw order_send call sites are permitted.
ALLOWED_RAW_SENDS = {}

#: The sanctioned sender must call the broker object it is handed, never a
#: module-level terminal function. If a literal raw send appears here, the
#: gateway has stopped being the one place the gates live.
GATEWAY = "quant_nanggroe/engine/execution/order_gateway.py"

ANNOTATED_EXCEPTIONS = {}


def _is_order_send(call: ast.Call) -> bool:
    func = call.func
    if isinstance(func, ast.Attribute):
        return func.attr == "order_send"
    return isinstance(func, ast.Name) and func.id == "order_send"


def _raw_sends(root: Path) -> tuple[dict[str, int], list[str]]:
    """Return ``{relpath: call_count}`` and the list of unparsable files.
    Only scans files tracked by git (like scripts/order_send_gate.py)."""
    found: dict[str, int] = {}
    unparsable: list[str] = []
    # Use git ls-files to get only tracked .py files
    out = subprocess.run(
        ["git", "ls-files", "-z", "--", "*.py"],
        cwd=root, capture_output=True, text=True, check=True,
    ).stdout
    tracked = [p for p in out.split("\0") if p]
    # Filter out SKIP_DIRS
    for relative in tracked:
        if SKIP_DIRS & set(Path(relative).parts):
            continue
        path = root / relative
        # `git ls-files` still lists a file deleted in the worktree but not yet
        # committed. An absent file contains no send, so skipping it is exact.
        if not path.is_file():
            continue
        try:
            tree = ast.parse(path.read_text(encoding="utf-8", errors="replace"))
        except SyntaxError:
            unparsable.append(relative)
            continue
        count = sum(1 for node in ast.walk(tree)
                    if isinstance(node, ast.Call) and _is_order_send(node))
        if count:
            found[relative] = count
    return found, unparsable


def test_raw_order_send_allowlist_is_exact():
    """A new file that calls order_send fails, and so does an extra call."""
    found, unparsable = _raw_sends(ROOT)
    assert not unparsable, (
        "cannot prove the allowlist for unparsable files: " + ", ".join(unparsable)
    )
    assert found == ALLOWED_RAW_SENDS, (
        "raw mt5.order_send call sites changed.\n"
        f"  unexpected: {sorted(set(found) - set(ALLOWED_RAW_SENDS))}\n"
        f"  missing:    {sorted(set(ALLOWED_RAW_SENDS) - set(found))}\n"
        f"  counts:     {found}\n"
        "Route new sends through "
        "quant_nanggroe.engine.execution.order_gateway.send_order_request, "
        "or add a named exception with its reason."
    )


def test_gateway_does_not_hold_a_raw_send():
    found, _ = _raw_sends(ROOT)
    assert GATEWAY not in found, (
        "the sanctioned gateway now calls order_send directly instead of the "
        "broker object it was handed; the allowlist's reason is no longer true"
    )


@pytest.mark.parametrize("relative_path, marker", sorted(ANNOTATED_EXCEPTIONS.items()))
def test_annotated_exception_carries_its_reason(relative_path: str, marker: str):
    source = (ROOT / relative_path).read_text(encoding="utf-8", errors="replace")
    assert marker in source, (
        f"{relative_path} keeps raw order access without stating why; "
        f"add a '{marker}' note naming the purpose"
    )


def _load_diagnostic_probe():
    import importlib.util

    spec = importlib.util.spec_from_file_location(
        "broker_diagnostic_probe", ROOT / "scripts" / "broker_diagnostic.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_diagnostic_probe_has_no_raw_order_send_path():
    """The diagnostic tool must not contain an order_send call or helper."""
    source = (ROOT / "scripts" / "broker_diagnostic.py").read_text(
        encoding="utf-8", errors="replace"
    )
    tree = ast.parse(source)
    assert not any(
        isinstance(node, ast.Call) and _is_order_send(node)
        for node in ast.walk(tree)
    )
    assert "_raw_order_send" not in source


def test_diagnostic_probe_cli_has_no_live_order_flag():
    """--help must remain read-only and must not advertise live order sends."""
    import subprocess
    import sys

    result = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "broker_diagnostic.py"), "--help"],
        capture_output=True, text=True, timeout=60,
    )
    assert result.returncode == 0, result.stderr
    assert "--allow-live-orders" not in result.stdout


def test_the_scanner_detects_a_new_bypass(tmp_path: Path):
    """Prove the check is not vacuous: a fresh raw call in a scanned tree hits."""
    (tmp_path / "package").mkdir()
    (tmp_path / "package" / "bypass.py").write_text(
        "def go(mt5, req):\n    return mt5.order_send(req)\n", encoding="utf-8"
    )
    import subprocess
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    subprocess.run(["git", "add", "-A"], cwd=tmp_path, check=True)
    found, unparsable = _raw_sends(tmp_path)
    assert not unparsable
    assert found == {"package/bypass.py": 1}


# ── behavioural: the routed site is refused by an engaged kill switch ──


class _RecordingBroker:
    """A broker whose order_send records, so an ungated write is observable."""

    TRADE_ACTION_REMOVE = 3
    TRADE_RETCODE_DONE = 10009
    TRADE_RETCODE_DONE_PARTIAL = 10010

    def __init__(self) -> None:
        self.requests: list[dict] = []
        self.positions: list = []

    def get_positions(self):
        return self.positions

    def order_send(self, request):
        self.requests.append(request)
        return type("R", (), {"retcode": self.TRADE_RETCODE_DONE, "comment": "Done"})()


def _write_halt(path: Path, level: str) -> None:
    path.write_text(
        json.dumps({
            "status": "active",
            "current_level": level,
            "activated_at": datetime.now(timezone.utc).isoformat(),
            "reason": "test-halt",
        }),
        encoding="utf-8",
    )


def _cancel_plan():
    from quant_nanggroe.engine.risk.pending_orders import (
        CancelPlan,
        PendingOrder,
        SessionVerdict,
    )

    return CancelPlan(
        enumerable=True,
        reason="test plan",
        session_state="closed",
        orders=[PendingOrder(42, "EURUSD", "buy_limit", 0.01, 1.05)],
        session=SessionVerdict(
            state="closed",
            detail="test plan",
            now_utc=datetime.now(timezone.utc),
            may_open=False,
        ),
    )


def test_routed_cancel_is_refused_when_holding_is_forbidden(tmp_path, monkeypatch):
    """The routed cancel site sends nothing at level_3, and says so."""
    from quant_nanggroe.engine.risk.pending_orders import cancel_pending

    state = tmp_path / "kill_switch_state.json"
    _write_halt(state, "level_3")
    monkeypatch.setenv("QNA_KILL_SWITCH_STATE_FILE", str(state))

    broker = _RecordingBroker()
    out = cancel_pending(broker, _cancel_plan())

    assert broker.requests == [], (
        "a raw order reached the broker while the kill switch forbade holding"
    )
    assert out["cancelled"] == 0
    assert out["results"][0]["cancelled"] is False
    assert "KILL_SWITCH" in (out["results"][0]["comment"] or "")


def test_routed_cancel_still_sends_when_only_trading_is_halted(tmp_path, monkeypatch):
    """level_1 stops new risk; it must never strand a resting order."""
    from quant_nanggroe.engine.risk.pending_orders import cancel_pending

    state = tmp_path / "kill_switch_state.json"
    _write_halt(state, "level_1")
    monkeypatch.setenv("QNA_KILL_SWITCH_STATE_FILE", str(state))

    broker = _RecordingBroker()
    out = cancel_pending(broker, _cancel_plan())

    assert len(broker.requests) == 1, (
        "a level_1 halt trapped a risk-reducing cancel; the switch governs "
        "new risk, not exits"
    )
    assert out["results"][0]["cancelled"] is True


def test_opening_send_is_refused_before_size_or_permission(tmp_path, monkeypatch):
    """The gateway refuses an opening order at any active halt."""
    from quant_nanggroe.engine.execution.order_gateway import (
        OrderGatewayRefused,
        send_order_request,
    )

    state = tmp_path / "kill_switch_state.json"
    _write_halt(state, "level_1")
    monkeypatch.setenv("QNA_KILL_SWITCH_STATE_FILE", str(state))

    broker = _RecordingBroker()
    with pytest.raises(OrderGatewayRefused, match="KILL_SWITCH_ACTIVE"):
        send_order_request(
            broker,
            {"action": 1, "symbol": "EURUSD", "volume": 0.01, "type": 0},
            strategy="ensemble",
            entry=1.10, stop_loss=1.09, account_balance=10_000.0,
        )
    assert broker.requests == []


class _PermissiveKillSwitch:
    def can_trade(self) -> bool:
        return True

    def can_hold_positions(self) -> bool:
        return True


def _allow_edge(monkeypatch) -> None:
    """Bypass only the edge gate, leaving the admission ledger live."""
    import quant_nanggroe.engine.risk.trading_permission as tp

    monkeypatch.setattr(tp, "enforce_trading_permission", lambda *a, **k: None)


def _allow_permission(monkeypatch) -> None:
    import quant_nanggroe.engine.execution.order_gateway as gw
    import quant_nanggroe.engine.risk.trading_permission as tp

    # These cases isolate the edge/size gates. The admission ledger has its
    # own cases below; leaving it live here would make every size assertion
    # fail on an unrelated CANDIDATE refusal and mask the gate under test.
    monkeypatch.setattr(gw, "_gate_admission", lambda *a, **k: None)
    monkeypatch.setattr(tp, "enforce_trading_permission", lambda *a, **k: None)


class _VetoingRiskManager:
    def __init__(self, reason: str) -> None:
        self.reason = reason
        self.calls: list[dict] = []

    def check_trade(self, **kwargs):
        self.calls.append(kwargs)
        return {"verdict": "VETOED", "reason": self.reason, "failed_checkpoints": []}


def test_size_cap_veto_refuses_the_send(monkeypatch):
    """The opening size/exposure policy is applied by the gateway itself."""
    from quant_nanggroe.engine.execution.order_gateway import (
        OrderGatewayRefused,
        send_order_request,
    )

    _allow_permission(monkeypatch)
    risk_manager = _VetoingRiskManager("MAX_POSITION_SIZE_PCT: 0.20 > 0.10")
    broker = _RecordingBroker()

    with pytest.raises(OrderGatewayRefused, match="RISK_VETOED.*MAX_POSITION_SIZE_PCT"):
        send_order_request(
            broker,
            {"action": 1, "symbol": "EURUSD", "volume": 2.0, "type": 0},
            strategy="ensemble",
            entry=1.10, stop_loss=1.09, account_balance=10_000.0,
            kill_switch=_PermissiveKillSwitch(),
            risk_manager=risk_manager,
        )

    assert broker.requests == []
    assert risk_manager.calls[0]["lot_size"] == 2.0
    assert risk_manager.calls[0]["direction"] == "BUY"


def test_unmeasurable_size_refuses_the_send(monkeypatch):
    """No price means no measurable exposure; that is a refusal, not a pass."""
    from quant_nanggroe.engine.execution.order_gateway import (
        OrderGatewayRefused,
        send_order_request,
    )

    _allow_permission(monkeypatch)
    broker = _RecordingBroker()

    with pytest.raises(OrderGatewayRefused, match="SIZE_UNVERIFIABLE"):
        send_order_request(
            broker,
            {"action": 1, "symbol": "EURUSD", "volume": 0.01, "type": 0},
            strategy="ensemble",
            entry=None, stop_loss=1.09, account_balance=10_000.0,
            kill_switch=_PermissiveKillSwitch(),
            risk_manager=_VetoingRiskManager("should not be consulted"),
        )
    assert broker.requests == []


class _AdmissionLedger:
    """Minimal stand-in for ``StrategyLifecycleRegistry`` in gateway tests."""

    def __init__(self, stages: dict[str, object], *, broken: bool = False) -> None:
        self.stages = stages
        self.broken = broken

    def stage(self, name: str):
        if self.broken:
            raise RuntimeError("ledger unreadable")
        return self.stages.get(name)


def _use_ledger(monkeypatch, ledger: _AdmissionLedger) -> None:
    import quant_nanggroe.engine.strategies.registry as registry

    monkeypatch.setattr(registry, "strategy_lifecycle_registry", ledger)


class _ApprovingRiskManager:
    def check_trade(self, **kwargs):
        return {"verdict": "APPROVED", "reason": "", "failed_checkpoints": []}


def _send_with_strategy(strategy):
    from quant_nanggroe.engine.execution.order_gateway import send_order_request

    broker = _RecordingBroker()
    send_order_request(
        broker,
        {"action": 1, "symbol": "EURUSD", "volume": 0.01, "type": 0},
        strategy=strategy,
        entry=1.10, stop_loss=1.09, account_balance=10_000.0,
        kill_switch=_PermissiveKillSwitch(),
        risk_manager=_ApprovingRiskManager(),
    )
    return broker


def test_candidate_strategy_cannot_open_risk(monkeypatch):
    """The admission ledger is enforced at the order path, not just recorded."""
    from quant_nanggroe.engine.execution.order_gateway import OrderGatewayRefused
    from quant_nanggroe.engine.strategies.registry import LifecycleStage

    _allow_edge(monkeypatch)
    _use_ledger(monkeypatch, _AdmissionLedger({"ensemble": LifecycleStage.CANDIDATE}))

    with pytest.raises(OrderGatewayRefused, match="ADMISSION_REFUSED.*candidate"):
        _send_with_strategy("ensemble")


def test_unrecorded_strategy_cannot_open_risk(monkeypatch):
    from quant_nanggroe.engine.execution.order_gateway import OrderGatewayRefused

    _allow_edge(monkeypatch)
    _use_ledger(monkeypatch, _AdmissionLedger({}))

    with pytest.raises(OrderGatewayRefused, match="ADMISSION_NOT_RECORDED"):
        _send_with_strategy("never_admitted")


def test_unreadable_admission_ledger_refuses(monkeypatch):
    from quant_nanggroe.engine.execution.order_gateway import OrderGatewayRefused

    _allow_edge(monkeypatch)
    _use_ledger(monkeypatch, _AdmissionLedger({}, broken=True))

    with pytest.raises(OrderGatewayRefused, match="ADMISSION_UNREADABLE"):
        _send_with_strategy("ensemble")


def test_paper_and_live_strategies_may_open_risk(monkeypatch):
    from quant_nanggroe.engine.strategies.registry import LifecycleStage

    _allow_edge(monkeypatch)
    for stage in (LifecycleStage.PAPER, LifecycleStage.LIVE):
        _use_ledger(monkeypatch, _AdmissionLedger({"ensemble": stage}))
        broker = _send_with_strategy("ensemble")
        assert len(broker.requests) == 1


def test_risk_reducing_close_is_not_blocked_by_admission(monkeypatch):
    """An exit must never be trapped by an admission record."""
    from quant_nanggroe.engine.execution.order_gateway import send_order_request
    from quant_nanggroe.engine.strategies.registry import LifecycleStage

    _allow_edge(monkeypatch)
    _use_ledger(monkeypatch, _AdmissionLedger({"ensemble": LifecycleStage.RETIRED}))
    broker = _RecordingBroker()
    from types import SimpleNamespace

    broker.positions = [
        SimpleNamespace(symbol="EURUSD", side="buy", quantity=0.01)
    ]

    send_order_request(
        broker,
        {"action": 1, "symbol": "EURUSD", "volume": 0.01, "type": 1},
        strategy="ensemble",
        risk_reducing=True,
        kill_switch=_PermissiveKillSwitch(),
    )
    assert len(broker.requests) == 1


# ── Demo admission relaxation (2026-12-01) ──────────────────────────────────
#
# A CANDIDATE may open risk ONLY on a positively-identified demo account whose
# strategy the operator listed in QNA_DEMO_STRATEGIES — the same env var and
# same fresh-read the edge gate's relaxation uses. On LIVE and UNKNOWN the
# ledger applies unchanged; the account type comes from what the terminal
# reported (trade_mode=0), never from a configuration flag.


_DEMO_ENV = "QNA_DEMO_STRATEGIES"


@pytest.fixture(autouse=True)
def _clean_demo_env(monkeypatch):
    """Keep the ambient environment from deciding a demo outcome."""
    monkeypatch.delenv(_DEMO_ENV, raising=False)


def _send_demo(monkeypatch, strategy, account_type, demo_env, ledger_stage):
    """Send an opening order through the full gateway with only the edge gate
    stubbed, so the admission gate under test is the real one."""
    from quant_nanggroe.engine.execution.order_gateway import send_order_request

    _allow_edge(monkeypatch)
    if demo_env is None:
        monkeypatch.delenv(_DEMO_ENV, raising=False)
    else:
        monkeypatch.setenv(_DEMO_ENV, demo_env)
    _use_ledger(monkeypatch, _AdmissionLedger({"ensemble": ledger_stage}))
    broker = _RecordingBroker()
    send_order_request(
        broker,
        {"action": 1, "symbol": "EURUSD", "volume": 0.01, "type": 0},
        strategy=strategy,
        entry=1.10, stop_loss=1.09, account_balance=10_000.0,
        account_type=account_type,
        kill_switch=_PermissiveKillSwitch(),
        risk_manager=_ApprovingRiskManager(),
    )
    return broker


def test_demo_candidate_with_listed_strategy_may_open_risk(monkeypatch):
    """The demo relaxation: CANDIDATE + demo account + listed = allowed."""
    from quant_nanggroe.engine.execution.account_type import AccountType as GatewayAccountType
    from quant_nanggroe.engine.strategies.registry import LifecycleStage

    broker = _send_demo(
        monkeypatch, "ensemble", GatewayAccountType.DEMO, "ensemble", LifecycleStage.CANDIDATE,
    )
    assert len(broker.requests) == 1


def test_demo_candidate_unlisted_or_unset_still_refuses(monkeypatch):
    """The relaxation is scoped to the operator's list; unset = deny."""
    from quant_nanggroe.engine.execution.account_type import AccountType as GatewayAccountType
    from quant_nanggroe.engine.execution.order_gateway import OrderGatewayRefused
    from quant_nanggroe.engine.strategies.registry import LifecycleStage

    for demo_env in (None, "other_strategy"):
        with pytest.raises(OrderGatewayRefused, match="ADMISSION_REFUSED"):
            _send_demo(
                monkeypatch, "ensemble", GatewayAccountType.DEMO, demo_env,
                LifecycleStage.CANDIDATE,
            )


def test_candidate_refused_on_live_and_unknown_even_when_listed(monkeypatch):
    """NEGATIVE CONTROL: the relaxation must not open the live path. The env
    var alone is not authority; the account must be MT5 demo (trade_mode=0)."""
    from quant_nanggroe.engine.execution.account_type import AccountType as GatewayAccountType
    from quant_nanggroe.engine.execution.order_gateway import OrderGatewayRefused
    from quant_nanggroe.engine.strategies.registry import LifecycleStage

    for account_type in (GatewayAccountType.LIVE, GatewayAccountType.UNKNOWN):
        with pytest.raises(OrderGatewayRefused, match="ADMISSION_REFUSED"):
            _send_demo(
                monkeypatch, "ensemble", account_type, "ensemble",
                LifecycleStage.CANDIDATE,
            )


def test_paper_and_live_stages_still_trade_on_live_accounts(monkeypatch):
    """The relaxation must not have made demo the only route: PAPER/LIVE on a
    LIVE account behave exactly as before (no QNA_DEMO_STRATEGIES needed)."""
    from quant_nanggroe.engine.execution.account_type import AccountType as GatewayAccountType
    from quant_nanggroe.engine.strategies.registry import LifecycleStage

    for stage in (LifecycleStage.PAPER, LifecycleStage.LIVE):
        broker = _send_demo(
            monkeypatch, "ensemble", GatewayAccountType.LIVE, None, stage,
        )
        assert len(broker.requests) == 1


def test_demo_relaxation_reads_the_env_fresh_not_cached(monkeypatch):
    """Revoking the listing between orders revokes the relaxation."""
    from quant_nanggroe.engine.execution.account_type import AccountType as GatewayAccountType
    from quant_nanggroe.engine.execution.order_gateway import OrderGatewayRefused
    from quant_nanggroe.engine.strategies.registry import LifecycleStage

    broker = _send_demo(
        monkeypatch, "ensemble", GatewayAccountType.DEMO, "ensemble", LifecycleStage.CANDIDATE,
    )
    assert len(broker.requests) == 1
    monkeypatch.delenv(_DEMO_ENV, raising=False)
    with pytest.raises(OrderGatewayRefused, match="ADMISSION_REFUSED"):
        _send_demo(
            monkeypatch, "ensemble", GatewayAccountType.DEMO, None, LifecycleStage.CANDIDATE,
        )
