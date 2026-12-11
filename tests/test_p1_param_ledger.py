"""P1-12: parameter mutations are audited before they become effective.

Four guarantees are pinned here:

* ``StrategyRegistry.update_params`` appends exactly one ledger row per actual
  change, with the prior values and the acting caller;
* repeating the same mutation is a no-op (no rewrite, no second row);
* a ledger that cannot be written aborts the mutation: the defaults file is
  left byte-identical and the caller sees ``RuntimeError``;
* ``StrategyEvolver.evaluate`` returns ``accepted=False`` with
  ``PERSIST_FAILED`` when the registry write raises, instead of claiming the
  mutation was accepted.
"""

from __future__ import annotations

import json
import logging
from pathlib import Path

import pytest

from quant_nanggroe.engine.strategies import registry as reg
from quant_nanggroe.engine.strategies.strategy_evolver import EvolveConfig, StrategyEvolver


@pytest.fixture()
def defaults_path(tmp_path: Path, monkeypatch) -> Path:
    """Redirect the evolved-defaults file (and its ledger) into ``tmp_path``."""
    path = tmp_path / "evolved_defaults.json"
    monkeypatch.setattr(reg, "_EVOLVED_DEFAULTS_PATH", path)
    return path


def _ledger_rows(defaults: Path) -> list[dict]:
    ledger = defaults.with_name("strategy_param_ledger.jsonl")
    return [json.loads(line) for line in ledger.read_text(encoding="utf-8").splitlines()]


def test_two_distinct_updates_append_two_rows(defaults_path: Path):
    reg.StrategyRegistry.update_params(
        "momentum", {"lookback": 20}, actor="strategy_evolver")
    reg.StrategyRegistry.update_params(
        "momentum", {"lookback": 30}, actor="self_improvement")

    rows = _ledger_rows(defaults_path)
    assert [row["params"] for row in rows] == [{"lookback": 20}, {"lookback": 30}]
    assert rows[0]["prior_params"] == {}
    assert rows[1]["prior_params"] == {"lookback": 20}
    assert [row["actor"] for row in rows] == ["strategy_evolver", "self_improvement"]
    assert all(row["timestamp"] for row in rows)
    assert json.loads(defaults_path.read_text(encoding="utf-8")) == {
        "momentum": {"lookback": 30}
    }


def test_identical_update_is_idempotent(defaults_path: Path, monkeypatch):
    reg.StrategyRegistry.update_params("momentum", {"lookback": 20}, actor="a")
    before = defaults_path.read_bytes()

    def _no_write(*args, **kwargs):
        raise AssertionError("identical update must not create a temp file")

    monkeypatch.setattr(reg.tempfile, "mkstemp", _no_write)

    reg.StrategyRegistry.update_params("momentum", {"lookback": 20}, actor="b")

    assert defaults_path.read_bytes() == before
    assert len(_ledger_rows(defaults_path)) == 1


def test_ledger_failure_leaves_defaults_untouched(defaults_path: Path, tmp_path: Path,
                                                  monkeypatch):
    seeded = {"momentum": {"lookback": 20}}
    defaults_path.write_text(json.dumps(seeded), encoding="utf-8")
    before = defaults_path.read_bytes()

    blocker = tmp_path / "not-a-dir"
    blocker.write_text("x", encoding="utf-8")
    monkeypatch.setattr(
        reg, "_param_ledger_path", lambda: blocker / "strategy_param_ledger.jsonl")

    with pytest.raises(RuntimeError, match="could not be written"):
        reg.StrategyRegistry.update_params(
            "momentum", {"lookback": 30}, actor="strategy_evolver")

    assert defaults_path.read_bytes() == before
    assert [p.name for p in tmp_path.iterdir() if p.name.endswith(".tmp")] == []


def test_evolver_rejects_when_persist_fails(tmp_path: Path, monkeypatch, caplog):
    caplog.set_level(logging.DEBUG)

    def _raise(cls, name, params, *, actor="strategy_registry"):
        raise RuntimeError("ledger down")

    monkeypatch.setattr(reg.StrategyRegistry, "update_params", classmethod(_raise))

    evolver = StrategyEvolver(
        EvolveConfig(history_path=str(tmp_path / "history.json")))

    def backtest(name: str, params: dict) -> dict:
        # n_obs=0 keeps the DSR gate out of the way; the improvement is real.
        return {"sharpe": 1.0 if params.get("lookback") == 20 else 1.5}

    attempt = evolver.evaluate(
        "momentum", {"lookback": 20}, {"lookback": 30}, backtest_fn=backtest)

    assert attempt.accepted is False
    assert "PERSIST_FAILED" in attempt.reason
    assert "ledger down" in attempt.reason
    assert "EVOLVE ACCEPTED" not in caplog.text
    assert evolver._rejects_in_a_row == 1
    history = evolver.get_history("momentum")
    assert len(history) == 1
    assert history[0].accepted is False
