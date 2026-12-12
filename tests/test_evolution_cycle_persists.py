"""Evolution cycle must leave a durable run + snapshots for /api/evolution."""

from __future__ import annotations

from quant_nanggroe.engine.agentic.autonomous import AutonomousPipeline
from quant_nanggroe.engine.evolution.evolution_journal import EvolutionJournal


class _FakeDisabler:
    def evaluate(self, results):
        return []

    def disable(self, name, reason=""):
        return False


def test_agentic_evolution_cycle_records_run_and_snapshots(monkeypatch, tmp_path):
    from quant_nanggroe.engine.evolution import evolution_scheduler as es
    from quant_nanggroe.engine.evolution import performance_scanner as ps
    from quant_nanggroe.engine.evolution import strategy_disabler as sd

    journal = EvolutionJournal(tmp_path / "evolution.db")
    monkeypatch.setattr(EvolutionJournal, "broker_reconciled", property(lambda self: False))
    monkeypatch.setattr(es.EvolutionScheduler, "should_run", lambda self, j: True)
    monkeypatch.setattr(journal, "strategy_buckets", lambda: {"s1": 25})
    monkeypatch.setattr(
        ps.PerformanceScanner,
        "scan_all",
        lambda self, names: [
            {
                "strategy_name": "s1",
                "timeframe": "1d",
                "trade_count": 25,
                "sharpe": 1.2,
                "sortino": 1.5,
                "win_rate": 0.55,
                "profit_factor": 1.4,
                "max_drawdown": 0.1,
                "avg_return": 0.01,
            }
        ],
    )
    monkeypatch.setattr(sd, "StrategyDisabler", _FakeDisabler)

    pipeline = AutonomousPipeline()
    pipeline._evolution_journal = journal
    result = pipeline._run_evolution_cycle()

    assert result["ran"] is True
    assert result["applied"] is False  # journal is not broker-reconciled
    run_id = result["run_id"]
    assert isinstance(run_id, int) and run_id > 0

    run = journal.get_last_run()
    assert run is not None
    assert run["trigger"] == "agentic_cycle"
    assert run["status"] == "proposed"
    assert run["disabled_count"] == 0

    snapshots = journal.get_snapshots(run_id)
    assert len(snapshots) == 1
    assert snapshots[0]["strategy_name"] == "s1"
    assert snapshots[0]["action"] == "keep"
