"""Paper mode must never masquerade as a passed walk-forward gate.

Two defects met here, and they compounded into one lie:

1. ``portfolio/main.py`` assigned ``gate_pass = True`` whenever paper mode
   found no gate evidence. The run then reported a *passed evidence gate*
   while having checked nothing — the failure rendered as good news.
2. ``utils/config.py`` defaulted PAPER_TRADE to ``true`` whenever the
   MetaTrader5 package was missing. A host that could not reach a broker
   silently selected simulation, and defect (1) then waved the walk-forward
   gate through on that host alone.

A protection that reads as present but cannot fire is worse than an absent
one, so these tests assert on the observable result, not on internals.
"""

from __future__ import annotations

import importlib
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent


def _fresh_config(**env):
    """Import utils.config in a subprocess with a controlled environment.

    Module-level constants are computed at import time, so the only honest
    way to test "what happens when MT5 is absent" is a process that never
    had MetaTrader5. Running it in a subprocess also guarantees we observe
    the real import-time value rather than a monkeypatched stand-in.
    """
    script = (
        "import importlib, json\n"
        "c = importlib.import_module('quant_nanggroe.hedge_fund.utils.config')\n"
        "print(json.dumps({'MT5_AVAILABLE': c.MT5_AVAILABLE,"
        " 'PAPER_TRADE': c.PAPER_TRADE}))\n"
    )

    child_env = dict(os.environ)
    child_env.pop("PYTHONPATH", None)
    child_env.pop("PAPER_TRADE", None)
    child_env.update(env)

    if env.get("__BLOCK_MT5__"):
        # A sitecustomize shim that makes `import MetaTrader5` fail, which is
        # exactly the host this defect exploited.
        blocker = Path(tempfile.mkdtemp()) / "sitecustomize.py"
        blocker.write_text(
            "import sys\n"
            "class _Blocker:\n"
            "    def find_spec(self, name, path=None, target=None):\n"
            "        if name == 'MetaTrader5':\n"
            "            raise ImportError('MetaTrader5 not installed')\n"
            "        return None\n"
            "sys.meta_path.insert(0, _Blocker())\n",
            encoding="utf-8",
        )
        child_env["PYTHONPATH"] = str(blocker.parent)

    proc = subprocess.run(
        [sys.executable, "-c", script],
        cwd=str(REPO_ROOT),
        env=child_env,
        capture_output=True,
        text=True,
        timeout=180,
    )
    assert proc.returncode == 0, f"child config import failed:\n{proc.stderr[-2000:]}"
    return json.loads(proc.stdout.strip().splitlines()[-1])


# ── 1. Trading mode is an explicit operator choice ───────────────────


def test_missing_mt5_alone_does_not_select_paper_trading():
    """No MT5 package + no PAPER_TRADE must NOT mean paper.

    This is the silent mode-switch: the previous default was
    ``"false" if MT5_AVAILABLE else "true"``, so an outage masqueraded as
    an operator decision to simulate.
    """
    child = _fresh_config(__BLOCK_MT5__="1")

    assert child["MT5_AVAILABLE"] is False, "test setup failed: MT5 was importable"
    assert child["PAPER_TRADE"] is False, (
        "absent MetaTrader5 silently selected paper trading — an environment "
        "fact must never decide the trading mode"
    )


def test_explicit_paper_request_is_honoured_even_without_mt5():
    """Fail-closed must not swallow a real operator instruction.

    If PAPER_TRADE=true, the operator has spoken. Refusing to honour it would
    just move the lie to the other side: a simulation run would report live.
    """
    child = _fresh_config(__BLOCK_MT5__="1", PAPER_TRADE="true")

    assert child["MT5_AVAILABLE"] is False
    assert child["PAPER_TRADE"] is True


@pytest.mark.parametrize("garbage", ["", "   ", "ture", "TRUEISH", "2", "on"])
def test_unreadable_paper_value_fails_closed_to_live(garbage):
    """A typo must never be read as "simulate".

    ``"ture"`` is the realistic typo. Anything unknown resolves to live,
    which then refuses loudly when the broker is missing, instead of quietly
    trading on paper.
    """
    child = _fresh_config(__BLOCK_MT5__="1", PAPER_TRADE=garbage)

    assert child["PAPER_TRADE"] is False


def test_resolve_paper_mode_never_infers_from_mt5_availability():
    """The resolver must be a pure function of the operator's value.

    Coupling it to MT5 availability is precisely how the original defect
    arose: availability became an implicit mode selector.
    """
    config = importlib.import_module("quant_nanggroe.hedge_fund.utils.config")

    assert config.resolve_paper_mode(None) is False
    assert config.resolve_paper_mode("true") is True
    assert config.resolve_paper_mode(" YES ") is True
    assert config.resolve_paper_mode("1") is True
    assert config.resolve_paper_mode("false") is False
    assert config.resolve_paper_mode("nonsense") is False


# ── 2. A bypassed gate is labelled, never reported as a pass ──────────


@pytest.fixture
def hf_main(monkeypatch, tmp_path):
    """portfolio.main with the gate file pointed at an empty temp dir."""
    main = importlib.import_module("quant_nanggroe.hedge_fund.portfolio.main")
    missing_gate = tmp_path / "gate_status.json"
    monkeypatch.setattr(main, "GATE_FILE", missing_gate, raising=False)
    monkeypatch.setattr(main, "connect", lambda *a, **k: True, raising=False)
    monkeypatch.setattr(main, "ensure_terminal", lambda *a, **k: True, raising=False)
    return main, missing_gate


def test_paper_mode_with_no_gate_evidence_does_not_report_a_pass(hf_main, monkeypatch):
    """The core regression: no gate evidence must not read as a pass.

    Before the fix this ran on with ``gate_pass = True`` and recorded no gate
    field at all — indistinguishable from a validated run.
    """
    main, missing_gate = hf_main
    monkeypatch.setattr(main._config, "PAPER_TRADE", True)
    result: dict = {}

    returned = main._pipeline_connect(result)

    assert returned is result
    assert not missing_gate.exists(), "test setup failed: a gate file leaked in"
    assert result.get("gate") == "bypassed_paper", (
        "paper mode with no gate evidence reported a non-bypass gate state; "
        "an unrun gate must never share a value with a passed one"
    )
    assert result.get("gate") != "passed"
    assert result.get("status") != "gate_failed", (
        "paper mode should still be able to run the simulation; the truth "
        "belongs in `gate`, not in a status that reads as a hard refusal"
    )


def test_paper_bypass_is_logged_as_a_warning_not_info(hf_main, monkeypatch, caplog):
    """A skipped safety check is not an INFO-level event.

    The original log line was ``log.info("Paper mode: skipping gate")``,
    which reads like normal operation in a log full of INFO.
    """
    main, _missing = hf_main
    monkeypatch.setattr(main._config, "PAPER_TRADE", True)

    with caplog.at_level("WARNING", logger="hf"):
        main._pipeline_connect({})

    warnings = [r for r in caplog.records if r.levelname == "WARNING"]
    assert any("gate" in r.getMessage().lower() for r in warnings), (
        "the bypassed gate was not surfaced at WARNING level"
    )


def test_paper_mode_with_real_gate_evidence_reports_passed(hf_main, monkeypatch):
    """A genuine pass in paper mode must still say so.

    Otherwise the fix would be its own lie: a paper run that DID clear
    walk-forward would be indistinguishable from one that did not.
    """
    main, gate_file = hf_main
    gate_file.write_text('{"pass": true}', encoding="utf-8")
    monkeypatch.setattr(main._config, "PAPER_TRADE", True)
    result: dict = {}

    main._pipeline_connect(result)

    assert result.get("gate") == "passed"


def test_live_gate_failure_still_blocks(hf_main, monkeypatch):
    """The live path must NOT have been weakened by making paper honest.

    Paper mode was the hole; live mode is the thing being protected.
    """
    main, _missing = hf_main
    monkeypatch.setattr(main._config, "PAPER_TRADE", False)
    monkeypatch.setattr(main, "get_viable_strategies", lambda: [], raising=False)
    result: dict = {"status": "initialized"}

    main._pipeline_connect(result)

    assert result.get("status") == "gate_failed"
    assert result.get("gate") == "failed"
    assert result.get("reason") == "backtest_gate_blocked"


def test_unreachable_broker_does_not_fall_back_to_paper(hf_main, monkeypatch):
    """An outage is not permission to simulate.

    ``_pipeline_connect`` used to set ``PAPER_TRADE = True`` when the broker
    could not be reached. That converted a real broker outage into a quiet
    paper run whose result then claimed a passed gate.
    """
    main, _missing = hf_main
    monkeypatch.setattr(main._config, "PAPER_TRADE", False)
    monkeypatch.setattr(main, "connect", lambda *a, **k: False, raising=False)
    monkeypatch.setattr(main, "ensure_terminal", lambda *a, **k: False, raising=False)
    result: dict = {"status": "initialized"}

    main._pipeline_connect(result)

    assert main._config.PAPER_TRADE is False, "an unreachable broker flipped the system to paper"
    assert result.get("gate") == "not_evaluated"
    assert result.get("status") == "broker_unavailable"


# ── 3. A broker failure must not silently delete the subsystem ────────


def test_importing_portfolio_main_does_not_require_a_live_broker():
    """Import must not depend on a broker connection.

    build_execution_manager() used to raise at module scope, which made
    importing this file explode on any host without a broker.
    """
    import quant_nanggroe.engine.execution.builder as builder

    original = builder.build_execution_manager

    def _refuse(*args, **kwargs):
        raise RuntimeError("REAL-ONLY mode: no MT5 account connected.")

    builder.build_execution_manager = _refuse
    try:
        sys.modules.pop("quant_nanggroe.hedge_fund.portfolio.main", None)
        main = importlib.import_module("quant_nanggroe.hedge_fund.portfolio.main")

        assert main._execution_manager is None, (
            "the execution manager was still built at import time"
        )
        # Deferred: the failure now surfaces where the order is placed,
        # naming the cause, instead of vanishing at import.
        with pytest.raises(RuntimeError, match="no MT5 account connected"):
            main._get_execution_manager()
    finally:
        builder.build_execution_manager = original
        sys.modules.pop("quant_nanggroe.hedge_fund.portfolio.main", None)
        importlib.import_module("quant_nanggroe.hedge_fund.portfolio.main")


def test_run_once_still_exports_after_a_broker_failure(monkeypatch):
    """The package must not lose run_once to a broker outage.

    hedge_fund/__init__.py wraps the portfolio import in `except: pass`
    (that file is outside this fix's ownership), which is why a missing
    broker used to vanish a whole subsystem. The module itself must always
    be importable, so any consumer that reaches it directly gets a real
    run_once rather than a degraded namespace.
    """
    import quant_nanggroe.engine.execution.builder as builder

    original = builder.build_execution_manager
    builder.build_execution_manager = lambda *a, **k: (_ for _ in ()).throw(
        RuntimeError("REAL-ONLY mode: no MT5 account connected.")
    )
    try:
        sys.modules.pop("quant_nanggroe.hedge_fund.portfolio.main", None)
        sys.modules.pop("quant_nanggroe.hedge_fund.portfolio", None)
        main = importlib.import_module("quant_nanggroe.hedge_fund.portfolio.main")
        assert callable(main.run_once)
    finally:
        builder.build_execution_manager = original
        sys.modules.pop("quant_nanggroe.hedge_fund.portfolio.main", None)
        sys.modules.pop("quant_nanggroe.hedge_fund.portfolio", None)
        importlib.import_module("quant_nanggroe.hedge_fund.portfolio.main")