"""The live pipeline must reach the evolution gate, and the gate must refuse.

Wiring proof: `AutonomousPipeline._run_evolution_cycle` is the call site the
daemon reaches from `pipeline.run()`. It previously existed only in
`hedge_fund/portfolio/main.py` `run()`, which the daemon never imports.

Negative control: with fewer than the 20-trade floor, the cycle must report
`ran=False` and touch nothing. A disable/weight-update under the floor would
retire a strategy on noise.
"""
from __future__ import annotations

import pytest

from quant_nanggroe.engine.agentic.autonomous import AutonomousPipeline


class _FakeJournal:
    trade_source = "qna_trade_journal"

    def __init__(self, trades):
        self._trades = trades

    def get_last_run(self):
        return None

    def closed_trades(self, limit=None):
        rows = list(self._trades)
        return rows[:limit] if limit else rows

    def strategy_buckets(self):
        return {"smc": len(self._trades)}


def _pipeline_without_init() -> AutonomousPipeline:
    return object.__new__(AutonomousPipeline)


def test_below_floor_refuses_and_never_disables(monkeypatch):
    import quant_nanggroe.engine.evolution.evolution_journal as ej

    trades = [{"pnl": 1.0, "strategy": "smc"}] * 7
    monkeypatch.setattr(ej, "EvolutionJournal", lambda: _FakeJournal(trades))

    result = _pipeline_without_init()._run_evolution_cycle()

    assert result["ran"] is False
    assert "Trade count 7 < threshold 20" in result["reason"]
    assert result["source"] == "qna_trade_journal"


def test_at_floor_runs_the_cycle(monkeypatch):
    import quant_nanggroe.engine.evolution.evolution_journal as ej
    import quant_nanggroe.engine.evolution.performance_scanner as ps
    import quant_nanggroe.engine.evolution.strategy_disabler as sd
    import quant_nanggroe.engine.evolution.weight_updater as wu

    trades = [{"pnl": 1.0, "strategy": "smc"}] * 20
    monkeypatch.setattr(ej, "EvolutionJournal", lambda: _FakeJournal(trades))

    scanned = []
    disabled = []

    class _Scanner:
        def __init__(self, journal):
            self.journal = journal

        def scan_all(self, names):
            scanned.extend(names)
            return [{"strategy_name": n} for n in names]

    class _Disabler:
        def evaluate(self, results):
            return []

        def disable(self, name):
            disabled.append(name)

    class _Updater:
        def update_weights(self, results):
            disabled.append("__weights__")

    monkeypatch.setattr(ps, "PerformanceScanner", _Scanner)
    monkeypatch.setattr(sd, "StrategyDisabler", _Disabler)
    monkeypatch.setattr(wu, "WeightUpdater", _Updater)

    result = _pipeline_without_init()._run_evolution_cycle()

    assert result["ran"] is True
    assert result["scanned"] == 1
    assert scanned == ["smc"]
    assert result["disabled"] == []
    # Negative control for the policy gate: journal P&L is NOT
    # broker-deal-reconciled, so nothing may be applied. Proposals only.
    assert result["applied"] is False
    assert disabled == [], "disable()/update_weights() must not run unreconciled"
    assert result["proposed"]["weights"] == [{"strategy_name": "smc"}]


def test_a_reconciled_journal_may_apply_the_cycle(monkeypatch):
    import quant_nanggroe.engine.evolution.evolution_journal as ej
    import quant_nanggroe.engine.evolution.performance_scanner as ps
    import quant_nanggroe.engine.evolution.strategy_disabler as sd
    import quant_nanggroe.engine.evolution.weight_updater as wu

    class _ReconciledJournal(_FakeJournal):
        broker_reconciled = True

    trades = [{"pnl": 1.0, "strategy": "smc"}] * 20
    monkeypatch.setattr(ej, "EvolutionJournal", lambda: _ReconciledJournal(trades))

    applied_calls = []

    class _Scanner:
        def __init__(self, journal):
            pass

        def scan_all(self, names):
            return [{"strategy_name": "smc"}]

    class _Disabler:
        def evaluate(self, results):
            return [{"strategy_name": "smc"}]

        def disable(self, name):
            applied_calls.append(("disable", name))

    class _Updater:
        def update_weights(self, results):
            applied_calls.append(("weights", results))

    monkeypatch.setattr(ps, "PerformanceScanner", _Scanner)
    monkeypatch.setattr(sd, "StrategyDisabler", _Disabler)
    monkeypatch.setattr(wu, "WeightUpdater", _Updater)

    result = _pipeline_without_init()._run_evolution_cycle()

    assert result["applied"] is True
    assert result["disabled"] == ["smc"]
    assert ("disable", "smc") in applied_calls


def test_never_run_reason_does_not_invent_history():
    """First-ever run must not claim "N days since last run" — nothing ran."""
    from quant_nanggroe.engine.evolution.evolution_scheduler import EvolutionScheduler

    journal = _FakeJournal([{"pnl": 1.0, "strategy": "smc"}] * 20)
    scheduler = EvolutionScheduler(threshold_trades=20, schedule_days=7)

    assert scheduler.should_run(journal) is True
    reason = scheduler.get_reason()
    assert "no previous run recorded" in reason, reason
    assert "days since last run" not in reason, reason


def test_pipeline_constructs_without_execution_manager(monkeypatch):
    """`AutonomousPipeline()` must not 500 when `build_execution_manager()`
    raises (REAL-ONLY, no broker). Execution stays refused: `_em` is None, so
    every order path remains closed; only research/eval cycles can run."""
    from quant_nanggroe.engine.execution import builder

    def _refuse():
        raise RuntimeError("REAL-ONLY: no broker")

    monkeypatch.setattr(builder, "build_execution_manager", _refuse)

    pipeline = AutonomousPipeline()

    assert pipeline._em is None
