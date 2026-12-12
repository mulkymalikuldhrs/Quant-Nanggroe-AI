"""Regression: a fold whose TRAINING reference is unavailable must not crash readers.

The walk-forward harness records `train_sharpe`/`train_return`/`train_max_dd`
as None for a fold whose training window has no history behind it (fold 0
starts at bar 0, so there is no in-sample figure to report). Inventing 0.0
there would be a fabricated measurement, so None is the honest value.

But `WalkForwardResult` originally typed those three fields as plain `float`,
and its consumers summed them bare:

    summary()  sum(r.train_sharpe for r in results) / len(results)
    decayed()  the same sum

so ONE fold with a null training reference raised TypeError on the first read,
reached through best_oos() -> summary(), by the two modules that load the
registry from disk (engine_production_bridge.py, engine/backtest/walk_forward.py).
That is worse than the bug it replaced: a green regen no consumer can read.

These tests pin the null-tolerant contract. They fail against the pre-fix
readers and pass after.
"""
import json

import pytest

from quant_nanggroe.engine.strategy.registry import (
    StrategyMetadata,
    WalkForwardRegistry,
    WalkForwardResult,
)


def _fold(index, train_sharpe, test_sharpe):
    """A walk-forward result; train_* may be None (no in-sample reference)."""
    return WalkForwardResult(
        window_index=index,
        train_start="2020-01-01",
        train_end="2020-09-08",
        test_start="2020-09-09",
        test_end="2020-11-10",
        train_sharpe=train_sharpe,
        test_sharpe=test_sharpe,
        train_return=train_sharpe,
        test_return=0.1,
        train_max_dd=train_sharpe,
        test_max_dd=0.02,
    )


def _registry(name, folds):
    reg = WalkForwardRegistry()
    reg._strategies[name] = StrategyMetadata(
        name=name,
        oos_sharpes=[f.test_sharpe for f in folds],
        walk_forward_results=list(folds),
        insample_sharpes=[],
    )
    return reg


def _folds_with_one_missing_train_reference():
    """Fold 0 has no prehistory; folds 1-2 do."""
    return [_fold(0, None, 1.5), _fold(1, 3.0, 2.0), _fold(2, 4.0, 1.0)]


def test_summary_survives_a_missing_training_reference():
    """The pre-fix code raised TypeError here."""
    reg = _registry("probe", _folds_with_one_missing_train_reference())
    out = reg.summary("probe")          # must not raise
    assert out["avg_test_sharpe"] == pytest.approx(1.5)


def test_n_windows_keeps_counting_every_fold_but_n_windows_used_reports_the_subset():
    """Shrinking the denominator would make a strategy look better than it is."""
    reg = _registry("probe", _folds_with_one_missing_train_reference())
    out = reg.summary("probe")
    assert out["n_windows"] == 3, "n_windows must count every recorded fold"
    assert out["n_windows_used"] == 2, "n_windows_used must count folds with a train ref"
    # The mean is taken over the folds that HAVE a reference, not all three.
    assert out["avg_train_sharpe"] == pytest.approx((3.0 + 4.0) / 2)


def test_decay_is_none_when_no_fold_has_a_training_reference():
    """0.0 would read as 'no decay', which this data cannot support."""
    reg = _registry("only", [_fold(0, None, 1.5)])
    out = reg.summary("only")
    assert out["n_windows"] == 1
    assert out["n_windows_used"] == 0
    assert out["avg_train_sharpe"] is None
    assert out["decay"] is None, "decay must be unavailable, not 0.0"


def test_decayed_does_not_return_a_confident_answer_without_a_train_reference():
    """decayed() must not judge decay from folds that have no training leg.

    None is the contract, and it is load-bearing beyond this function: None is
    falsy, so a consumer testing `if decayed(name)` reads "unknown" as "did
    not decay" and admits a strategy whose decay was never measured.
    """
    assert _registry("only", [_fold(0, None, 1.5)]).decayed("only") is None
    # ...and it still judges correctly when a reference exists.
    assert _registry("some", [_fold(0, 3.0, 1.0), _fold(1, 4.0, 1.0)]).decayed("some") is True


def _production_set(names_folds, monkeypatch):
    """Run the REAL ProductionStrategyRunner admission filter and return the
    names it actually loaded.

    This is the boundary that matters: the risk is not what decayed() returns,
    it is whether an undecidable strategy reaches live signal generation. So
    the assertions below read the loaded set, never the guard's shape -- they
    survive rewriting the guard into any equivalent shape, and they fail loudly
    if anyone restores `if wf_reg.decayed(name):`, which admits everything
    undecidable.
    """
    from quant_nanggroe import engine_production_bridge as bridge
    from quant_nanggroe.engine import strategies as engine_strategies

    registry = WalkForwardRegistry()
    for name, folds in names_folds:
        registry._strategies[name] = StrategyMetadata(
            name=name,
            oos_sharpes=[f.test_sharpe for f in folds],
            walk_forward_results=list(folds),
            insample_sharpes=[],
        )

    class _StubStrategy:
        def __init__(self, name):
            self.name = name

    names = [name for name, _folds in names_folds]
    # `_load_strategies` re-imports both names at call time, so patch the module
    # it imports from rather than the bridge's own namespace. list_strategies
    # must yield NAMES, not the (name, folds) pairs.
    monkeypatch.setattr(engine_strategies, "list_strategies", lambda: list(names), raising=True)
    monkeypatch.setattr(
        engine_strategies,
        "create_strategy",
        lambda name, lifecycle=None: _StubStrategy(name),
        raising=True,
    )

    runner = bridge.ProductionStrategyRunner.__new__(bridge.ProductionStrategyRunner)
    runner.price_provider = None
    runner.risk_manager = None
    runner.strategies = {}
    runner.available = []
    runner._lifecycle = None
    runner._wf_registry = registry
    runner._loaded = False
    runner._load_strategies()
    return set(runner.strategies)


def test_an_undecidable_strategy_is_excluded_from_the_production_set(monkeypatch):
    """No train reference => decay was never measured => not admitted.

    Pre-fix this was admitted: decayed() answered False, False is falsy, so
    `if wf_reg.decayed(name): ... continue` fell straight through into live
    signal generation.
    """
    undecidable = _production_set(
        [("no_train_ref", [_fold(0, None, 1.5)])], monkeypatch
    )
    assert "no_train_ref" not in undecidable, (
        "a strategy with no in-sample reference was ADMITTED to the production "
 "set on live money; unknown decay must fail closed"
    )


def test_absent_oos_folds_are_excluded_rather_than_scored_zero(monkeypatch):
    """Folds but no OOS sharpes must not become a fabricated 0.0.

    The pre-fix line was
        avg_oos = sum(...) / len(...) if meta.oos_sharpes else 0.0
    and `0.0 < 0.0` is False, so a strategy never measured out-of-sample was
    admitted on a Sharpe it never earned.
    """
    never_measured = _production_set(
        [("no_oos", [_fold(0, None, 1.5)])], monkeypatch
    )
    assert "no_oos" not in never_measured, (
        "a strategy with zero OOS folds was ADMITTED on a fabricated 0.0 Sharpe; "
        "absent folds are undecidable, not zero"
    )


def test_a_genuinely_measured_healthy_strategy_is_still_admitted(monkeypatch):
    """Fail-closed must not become fail-everything."""
    loaded = _production_set(
        [("healthy", [_fold(0, 3.0, 4.0), _fold(1, 4.0, 5.0)])], monkeypatch
    )
    assert "healthy" in loaded, (
        "a fully measured strategy with no decay was excluded — the fix must "
        "reject only undecidable strategies"
    )


def test_a_measured_decayed_strategy_is_still_excluded(monkeypatch):
    """The genuine-decay verdict must survive the refactor untouched."""
    loaded = _production_set(
        [("decayed", [_fold(0, 3.0, 1.0), _fold(1, 4.0, 1.0)])], monkeypatch
    )
    assert "decayed" not in loaded


def test_best_oos_does_not_crash_on_a_null_training_reference():
    """best_oos() calls summary() for each candidate, so it inherited the crash."""
    reg = _registry("probe", _folds_with_one_missing_train_reference())
    reg._strategies["other"] = StrategyMetadata(
        name="other",
        oos_sharpes=[5.0],
        walk_forward_results=[_fold(0, 9.0, 5.0)],
        insample_sharpes=[],
    )
    out = reg.best_oos()
    assert len(out) == 2
    assert {row["name"] for row in out} == {"probe", "other"}


def test_json_round_trip_preserves_null_training_reference(tmp_path):
    """A JSON null must decode without raising, then survive a re-read."""
    reg = _registry("probe", _folds_with_one_missing_train_reference())
    path = tmp_path / "registry.json"
    reg.to_json(str(path))

    raw = json.loads(path.read_text(encoding="utf-8"))
    assert raw["probe"]["walk_forward_results"][0]["train_sharpe"] is None

    reloaded = WalkForwardRegistry.from_json(str(path))
    assert reloaded._strategies["probe"].walk_forward_results[0].train_sharpe is None
    # And the reloaded record is still readable.
    assert reloaded.summary("probe")["n_windows_used"] == 2


def test_record_walk_forward_does_not_append_none_to_insample_sharpes():
    """insample_sharpes is a List[float] that callers average."""
    reg = WalkForwardRegistry()
    reg._strategies["probe"] = StrategyMetadata(name="probe")
    reg.record_walk_forward("probe", _fold(0, None, 1.5))
    reg.record_walk_forward("probe", _fold(1, 3.0, 2.0))
    assert None not in reg._strategies["probe"].insample_sharpes
    assert reg._strategies["probe"].insample_sharpes == [3.0]


def test_unchanged_for_records_that_always_have_a_training_reference():
    """The common path must keep its exact previous numbers."""
    reg = _registry("norm", [_fold(0, 4.0, 1.0), _fold(1, 3.0, 2.0)])
    out = reg.summary("norm")
    assert out["n_windows"] == 2 and out["n_windows_used"] == 2
    assert out["avg_train_sharpe"] == pytest.approx(3.5)
    assert out["avg_test_sharpe"] == pytest.approx(1.5)
    assert out["decay"] == pytest.approx(2.0)
