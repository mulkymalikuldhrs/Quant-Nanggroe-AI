r"""A number nobody measured must never be published as a measurement.

Three surfaces violated this, in the same direction — an absent input became a
plausible number:

1. `fill.compute_execution_quality` returned `slippage_bps = 0.0` when the
   intended price was unknown. That is a claim of a PERFECT fill, and the
   `get_fills` agent tool serialised it straight to a caller as
   `slippage_bps: 0.0`. The same branch computed
   `total_cost = abs(price - 0) * qty` — the entire notional booked as
   "slippage cost", off by ~$100 on a $100 fill.

2. `get_total_slippage` summed that field, so any unmeasured fill silently
   contributed 0.0 and the aggregate understated reality.

3. `scripts/anomaly_reporter.compute_slippage_p90` fell back to
   `_synthetic_slippage_trades()` — a seeded `rng.uniform(3.0, 15.0)` — when
   `paper_state/trades.csv` was absent. That random number was compared to
   the real 10 bps baseline and DID raise a live alert:
   "Slippage P90=13.0bps (baseline=10.0bps)".

Its sibling guard, `using_synthetic_pnl`, was assigned at line 358 and never
read — the same script synthesised the P&L series feeding the baseline, the
z-score and the Sharpe alert.

The rule these all break: unmeasured is not zero. A measured 0.0 is a real
number and stays a real number; an absent input is `None`/`NOT MEASURED` and
must be visibly different from either.

No broker, no order, no MT5 session.
"""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

import pytest

from quant_nanggroe.engine.execution import fill as fill_mod
from quant_nanggroe.engine.execution.base import Fill, OrderSide
from quant_nanggroe.engine.execution.fill import FillTracker

REPO = Path(__file__).resolve().parents[1]


def _load_anomaly_reporter():
    spec = importlib.util.spec_from_file_location(
        "qna_anomaly_reporter_under_test", REPO / "scripts" / "anomaly_reporter.py"
    )
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture(scope="module")
def anom():
    return _load_anomaly_reporter()


def _fill(price: float = 100.10) -> Fill:
    return Fill(id="F1", order_id="O1", symbol="EURUSD",
                side=OrderSide.BUY, quantity=1.0, price=price)


# ── 1. Slippage: absent intended price is not a perfect fill ────────────────


def test_unknown_intended_price_yields_no_slippage_figure():
    q = FillTracker().compute_execution_quality(_fill(), 0.0)
    assert q.slippage_bps is None, (
        f"an unknown intended price produced slippage_bps={q.slippage_bps} — "
        "that claims a measured perfect fill"
    )


def test_unknown_intended_price_does_not_book_the_notional_as_cost():
    """The mirror-image bug: `abs(price - 0) * qty` is the whole notional."""
    q = FillTracker().compute_execution_quality(_fill(price=100.10), 0.0)
    assert q.total_cost is None, (
        f"total_cost={q.total_cost} — the full notional was booked as slippage "
        "cost because the expected price was zero"
    )
    # The commission is genuinely known and stays reported.
    assert q.commission == 0.0


def test_a_known_intended_price_still_measures_real_slippage():
    q = FillTracker().compute_execution_quality(_fill(price=100.10), 100.00)
    assert q.slippage_bps == pytest.approx(10.0), (
        f"a real 10 bps slippage measured as {q.slippage_bps}"
    )
    assert q.total_cost == pytest.approx(0.10)


def test_a_measured_zero_slippage_stays_a_real_zero():
    """A fill exactly at the intended price measured 0 bps — keep it a number.

    This is the other half of the rule: making everything None would destroy
    the information that the fill was perfect.
    """
    q = FillTracker().compute_execution_quality(_fill(price=100.00), 100.00)
    assert q.slippage_bps == pytest.approx(0.0)
    assert q.slippage_bps is not None, "a genuinely measured 0 bps became None"


def test_unmeasured_slippage_is_not_zero_on_the_fill_itself():
    f = _fill()
    assert f.slippage is None, (
        "a new Fill defaults slippage to 0.0, which is indistinguishable from "
        "a measured perfect fill"
    )


# ── 2. Aggregates must not quietly understate ───────────────────────────────


@pytest.fixture
def tracker(monkeypatch, tmp_path):
    """An EMPTY FillTracker.

    `FillTracker()` loads `paper_state/fills.json` on construction — 913 real
    fills on this host — so an un-isolated tracker starts non-empty and these
    aggregate tests would measure that persisted book instead of the fixture.
    """
    monkeypatch.setattr(fill_mod, "_STATE_DIR", str(tmp_path), raising=False)
    return FillTracker()


def test_total_slippage_is_none_when_any_fill_is_unmeasured(tracker):
    measured = _fill()
    measured.slippage = 10.0
    tracker.record(measured)

    unmeasured = Fill(id="F2", order_id="O2", symbol="EURUSD",
                      side=OrderSide.BUY, quantity=1.0, price=100.0)
    tracker.record(unmeasured)          # slippage stays None

    assert tracker.get_total_slippage() is None, (
        f"total_slippage={tracker.get_total_slippage()} understates a book that "
        "contains an unmeasured fill"
    )


def test_total_slippage_is_a_number_when_every_fill_is_measured(tracker):
    a, b = _fill(), Fill(id="F2", order_id="O2", symbol="EURUSD",
                         side=OrderSide.BUY, quantity=1.0, price=100.0)
    a.slippage, b.slippage = 10.0, 4.0
    tracker.record(a)
    tracker.record(b)
    assert tracker.get_total_slippage() == pytest.approx(14.0)


def test_total_slippage_of_an_empty_tracker_is_not_zero(tracker):
    """Zero fills means nothing was measured, not that slippage was perfect."""
    assert tracker.get_total_slippage() is None


# ── 3. The reporter must never alert on an invented number ──────────────────


def test_slippage_p90_is_none_without_real_trade_data(anom, tmp_path, monkeypatch):
    monkeypatch.setattr(anom, "PAPER_STATE", str(tmp_path))
    assert anom.compute_slippage_p90() is None, (
        "a slippage P90 was produced with no trades.csv — it cannot have come "
        "from a measurement"
    )


def test_slippage_p90_is_none_when_the_column_is_unreadable(anom, tmp_path, monkeypatch):
    (tmp_path / "trades.csv").write_text(
        "symbol,price\nEURUSD,1.1\n", encoding="utf-8"
    )
    monkeypatch.setattr(anom, "PAPER_STATE", str(tmp_path))
    assert anom.compute_slippage_p90() is None, (
        "a trades.csv with no slippage column still produced a P90"
    )


def test_slippage_p90_is_a_number_when_real_data_exists(anom, tmp_path, monkeypatch):
    (tmp_path / "trades.csv").write_text(
        "symbol,slippage_bps\nEURUSD,5\nEURUSD,7\nEURUSD,9\nEURUSD,11\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(anom, "PAPER_STATE", str(tmp_path))
    val = anom.compute_slippage_p90()
    assert val is not None, "real data was rejected"
    assert 5 <= val <= 11


def test_no_synthetic_generator_remains_on_the_slippage_path(anom):
    """Static, AST-based: the random fallback must not be CALLABLE from the metric.

    A runtime probe cannot prove this — the synthetic series is seeded, so it
    looks exactly like a measurement. Substring matching on the source is not
    enough either: the docstring names the helper it removed, which is the
    point of keeping that record. Only the AST says whether a call survives.
    """
    import ast
    import inspect
    import textwrap

    tree = ast.parse(textwrap.dedent(inspect.getsource(anom.compute_slippage_p90)))
    called = {
        node.func.attr
        for node in ast.walk(tree)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
    }
    assert not (called & {"_synthetic_slippage_trades", "_synthetic_trades",
                           "_generate_synthetic_pnl"}), (
        f"compute_slippage_p90 still calls a synthetic generator: "
        f"{sorted(called & {'_synthetic_slippage_trades'})}"
    )


def test_an_unmeasured_metric_never_becomes_a_warning_or_critical(anom, tmp_path, monkeypatch):
    """No fabricated metric may reach a real alert level."""
    monkeypatch.setattr(anom, "PAPER_STATE", str(tmp_path))
    monkeypatch.setattr(anom, "load_pnl", lambda: None)

    alerts = anom.run_checks({"baselines": dict(anom.DEFAULT_BASELINES)})

    fabricated = [
        a for a in alerts
        if a["level"] in ("WARNING", "CRITICAL")
        and a.get("metric") in ("slippage_p90", "pnl_daily_return", "sharpe_30d")
    ]
    assert not fabricated, (
        "a metric with no underlying data produced a real alert: "
        f"{[(a['metric'], a['level'], a['value']) for a in fabricated]}"
    )


def test_an_unmeasured_metric_is_disclosed(anom, tmp_path, monkeypatch):
    """A skipped check must appear as NOT MEASURED, not vanish."""
    monkeypatch.setattr(anom, "PAPER_STATE", str(tmp_path))
    monkeypatch.setattr(anom, "load_pnl", lambda: None)

    alerts = anom.run_checks({"baselines": dict(anom.DEFAULT_BASELINES)})
    disclosed = {a["metric"] for a in alerts if a["level"] == "UNMEASURED"}
    assert "slippage_p90" in disclosed, (
        f"the missing slippage measurement was silently dropped; disclosed="
        f"{sorted(disclosed)}"
    )


def test_a_report_with_unmeasured_metrics_never_claims_clean(anom, tmp_path, monkeypatch):
    """The false all-clear: nothing fired because nothing was checked."""
    monkeypatch.setattr(anom, "PAPER_STATE", str(tmp_path))
    monkeypatch.setattr(anom, "load_pnl", lambda: None)

    alerts = anom.run_checks({"baselines": dict(anom.DEFAULT_BASELINES)})
    report = anom.format_report(alerts)

    # Assert on the STATUS LINE specifically, not the whole document.
    #
    # A first version asserted merely `"NOT MEASURED" in report`, which also
    # appears in the per-alert body lines — so the test passed even after the
    # `status_parts.append(... NOT MEASURED)` line had been dropped by an edit.
    # The summary is the part a reader scans first; if it says CLEAN while the
    # body admits a gap, the report still gives a false all-clear.
    status_line = next(
        (ln for ln in report.splitlines() if ln.startswith("Status:")), ""
    )
    assert status_line, f"the report has no status line:\n{report}"
    assert "CLEAN" not in status_line, (
        f"the STATUS LINE says CLEAN while metrics were skipped: "
        f"{status_line!r}\n{report}"
    )
    assert "NOT MEASURED" in status_line, (
        f"the status line does not disclose the skipped metrics: "
        f"{status_line!r}\n{report}"
    )


def test_an_unmeasured_line_never_renders_a_value(anom):
    """The per-metric branches must not claim a level for an unmeasured row."""
    alerts = [{
        "timestamp": "2026-01-01T00:00:00+00:00",
        "level": "UNMEASURED",
        "metric": "slippage_p90",
        "value": None,
        "threshold": None,
        "message": "NOT MEASURED — slippage_p90: no real trade data",
    }]
    report = anom.format_report(alerts)
    assert "High slippage" not in report, (
        "an UNMEASURED slippage row rendered through the value-bearing branch "
        "and announced a high-slippage problem:\n" + report
    )
    assert "NOT MEASURED" in report


def test_a_genuinely_measured_alert_still_renders(anom):
    """The disclosure must not swallow real alerts."""
    alerts = [{
        "timestamp": "2026-01-01T00:00:00+00:00",
        "level": "WARNING",
        "metric": "slippage_p90",
        "value": 25.0,
        "threshold": 12.0,
        "message": "Slippage P90=25.0bps (baseline=10.0bps)",
    }]
    report = anom.format_report(alerts)
    assert "High slippage" in report, f"a real alert was lost:\n{report}"
    assert "25.0" in report
    assert "NOT MEASURED" not in report