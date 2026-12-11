"""Regression: GET /backtest/walk-forward/status must not launder a missing figure.

`summary()` reports `avg_train_sharpe=None` and `decay=None` for a fold whose
training window starts at bar 0 — there is no in-sample reference, so there is no
number to report. That is the honest value, and it is what the registry now
returns.

The route then threw that honesty away:

    "avg_train_sharpe": summary.get("avg_train_sharpe", 0.0),

`dict.get(k, default)` only applies the default when the key is ABSENT.
`summary()` always emits the key, so None passed straight through, and the `0.0`
default was dead code. Worse, two things downstream of that null were unsafe:

  * `results.sort(key=lambda x: x.get("avg_test_sharpe", 0.0))` compares with
    `None`, which raises TypeError, and the surrounding `except` turned that into
    a 200 OK body saying the whole endpoint failed.
  * `"decayed": wf_registry.decayed(name)` — `decayed()` answers False when no
    fold has a training reference, which on its own reads as "did not decay".
    Summing that as a decay verdict asserted a clean bill of health for a
    comparison that was never made.

These tests pin the wire contract: null stays null, and the decay verdict is
three-state with the unknowns counted separately.
"""
import asyncio
import json

import pytest

from quant_nanggroe.api.routes import backtest as backtest_route
from quant_nanggroe.engine.strategy.registry import (
    StrategyMetadata,
    WalkForwardRegistry,
    WalkForwardResult,
)


def _fold(index, train_sharpe, test_sharpe):
    """A walk-forward result; train_sharpe may be None (no in-sample reference)."""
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


def _registry_with(name, folds):
    reg = WalkForwardRegistry()
    reg._strategies[name] = StrategyMetadata(
        name=name,
        oos_sharpes=[f.test_sharpe for f in folds],
        walk_forward_results=list(folds),
        insample_sharpes=[f.train_sharpe for f in folds if f.train_sharpe is not None],
    )
    return reg


@pytest.fixture
def routed(monkeypatch):
    """Call the real route against a registry we choose, and return the JSON it
    actually puts on the wire."""
    def _call(registry):
        monkeypatch.setattr(
            backtest_route, "WalkForwardRegistry", lambda *a, **k: registry,
            raising=False,
        )
        # The route imports the class INSIDE the handler, so patch the source
        # module the import binds to instead of a route-level name.
        import quant_nanggroe.engine.strategy.registry as registry_module
        monkeypatch.setattr(registry_module, "WalkForwardRegistry",
                            lambda *a, **k: registry)
        payload = asyncio.run(backtest_route.walk_forward_status())
        assert "error" not in payload, f"route failed: {payload.get('error')}"
        return payload, json.dumps(payload)
    return _call


# ── the null case ────────────────────────────────────────────────────────


def test_unmeasured_figures_cross_the_wire_as_null_not_zero(routed):
    """A 0.0 here would read as 'measured zero', which is a different claim."""
    reg = _registry_with("probe", [_fold(0, None, 1.5), _fold(1, None, 2.5)])

    payload, raw = routed(reg)

    row = payload["results"][0]
    assert row["avg_train_sharpe"] is None
    assert row["decay"] is None
    # The measured figures still come through as numbers.
    assert row["avg_test_sharpe"] == pytest.approx(2.0)
    assert row["stability"] is not None
    assert row["n_windows"] == 2
    # And the wire really carries null, not a zero and not a dropped key.
    assert json.loads(raw)["results"][0]["avg_train_sharpe"] is None
    assert '"avg_train_sharpe": null' in raw


def test_a_partially_measured_fold_keeps_its_measured_average(routed):
    """Fold 0 has no training leg; folds 1-2 do. The training average is over
    the folds that HAVE a reference (3.5), while the OOS average stays over all
    three (1.5) — so decay is 2.0, not a figure invented for the missing fold."""
    reg = _registry_with(
        "probe", [_fold(0, None, 1.5), _fold(1, 3.0, 2.0), _fold(2, 4.0, 1.0)]
    )

    payload, _ = routed(reg)

    row = payload["results"][0]
    assert row["n_windows"] == 3
    assert row["avg_train_sharpe"] == pytest.approx(3.5)
    assert row["avg_test_sharpe"] == pytest.approx(1.5)
    assert row["decay"] == pytest.approx(2.0)


# ── the three-state decay verdict ─────────────────────────────────────────


def test_decay_is_unknown_rather_than_a_clean_verdict(routed):
    """decayed() answers False here; reporting that False IS the bug."""
    reg = _registry_with("probe", [_fold(0, None, 1.5), _fold(1, None, 2.5)])

    payload, raw = routed(reg)

    assert payload["results"][0]["decayed"] is None
    assert json.loads(raw)["results"][0]["decayed"] is None
    # 0 observed decays, but 1 row the verdict does not cover.
    assert payload["decayed"] == 0
    assert payload["decayed_unknown"] == 1


def test_a_measured_verdict_is_still_reported_and_counted(routed):
    """Folds with training references must keep the exact old behaviour."""
    reg = _registry_with("probe", [_fold(0, 3.0, 1.0), _fold(1, 4.0, 1.0)])

    payload, _ = routed(reg)

    assert payload["results"][0]["decayed"] is True
    assert payload["decayed"] == 1
    assert payload["decayed_unknown"] == 0


def test_a_no_decay_verdict_is_false_not_null(routed):
    """False is a real measurement and must stay distinguishable from unknown."""
    reg = _registry_with("probe", [_fold(0, 1.0, 2.0), _fold(1, 1.0, 2.0)])

    payload, _ = routed(reg)

    assert payload["results"][0]["decayed"] is False
    assert payload["decayed"] == 0
    assert payload["decayed_unknown"] == 0


def test_unknowns_are_counted_beside_the_verdicts_not_folded_into_them(routed):
    """One real decay plus one undecidable row: the count must report the decay
    it observed AND name the row it could not judge."""
    reg = _registry_with("probe", [_fold(0, 3.0, 1.0), _fold(1, 4.0, 1.0)])
    reg._strategies["orphan"] = StrategyMetadata(
        name="orphan",
        oos_sharpes=[1.0, 2.0],
        walk_forward_results=[_fold(0, None, 1.0), _fold(1, None, 2.0)],
    )

    payload, _ = routed(reg)

    assert payload["decayed"] == 1
    assert payload["decayed_unknown"] == 1
    assert payload["total_strategies"] == 2


# ── the sort that used to raise ───────────────────────────────────────────


def test_a_never_run_strategy_reports_no_measurement_at_all(routed):
    """summary() answers 0.0 for a strategy with no folds — a real 0.0 that the
    registry cannot support. The route must not forward it: "0.00 OOS Sharpe"
    for a strategy that was never run is indistinguishable, on screen, from one
    that genuinely scored zero."""
    reg = _registry_with("measured", [_fold(0, 3.0, 1.0), _fold(1, 4.0, 2.0)])
    reg._strategies["empty"] = StrategyMetadata(name="empty")  # no folds recorded

    payload, raw = routed(reg)

    empty = next(r for r in payload["results"] if r["strategy"] == "empty")
    assert empty["n_windows"] == 0
    assert empty["avg_test_sharpe"] is None
    assert empty["avg_train_sharpe"] is None
    assert empty["stability"] is None
    assert empty["decay"] is None
    assert empty["decayed"] is None
    assert '"strategy": "empty", "status": "active", "n_windows": 0, "avg_train_sharpe": null' in raw


def test_an_unmeasured_row_sorts_last_instead_of_aborting_the_endpoint(routed):
    """`results.sort` compares with None; the pre-fix key raised TypeError and
    the enclosing `except` turned it into a 200 OK "status: failed" body."""
    reg = _registry_with("measured", [_fold(0, 3.0, 1.0), _fold(1, 4.0, 2.0)])
    reg._strategies["empty"] = StrategyMetadata(name="empty")

    payload, _ = routed(reg)

    assert [r["strategy"] for r in payload["results"]] == ["measured", "empty"]
    # Both rows survive: a sort bug can no longer empty the whole table.
    assert len(payload["results"]) == 2
    assert payload["results"][0]["avg_test_sharpe"] == pytest.approx(1.5)


# ── unchanged for the fully-measured case ─────────────────────────────────


def test_a_fully_measured_strategy_emits_its_numbers_unchanged(routed):
    """The common path must keep its exact previous values."""
    reg = _registry_with("probe", [_fold(0, 3.0, 1.0), _fold(1, 4.0, 1.0)])

    payload, raw = routed(reg)

    row = payload["results"][0]
    assert row["strategy"] == "probe"
    assert row["n_windows"] == 2
    assert row["avg_train_sharpe"] == pytest.approx(3.5)
    assert row["avg_test_sharpe"] == pytest.approx(1.0)
    assert row["decay"] == pytest.approx(2.5)
    assert row["stability"] == pytest.approx(0.0)
    assert payload["validated"] == 1
    assert "null" not in raw


def test_n_windows_zero_is_not_claimed_as_validated(routed):
    """`n_windows > 0` is the evidence test; 0 must not read as validated."""
    reg = _registry_with("probe", [_fold(0, None, 1.5)])
    reg._strategies["empty"] = StrategyMetadata(name="empty")

    payload, _ = routed(reg)

    assert payload["validated"] == 1
    assert payload["total_strategies"] == 2