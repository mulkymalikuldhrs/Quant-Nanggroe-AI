"""Self-evaluation records: round-trip, corrupt files, thin samples, drift.

The engine under test is `quant_nanggroe/engine/analytics/self_eval.py`. Each
test here pins one way the self-evaluation can lie, and asserts it does not:

  * a written record must survive a read-back unchanged (the file is the
    only durable evidence -- an in-memory shape that does not round-trip is
    not a record);
  * a corrupt or off-schema file must raise, never be replaced by defaults;
  * too few samples must say `insufficient_data`, never `ok` or "unflagged";
  * a real expectancy decline must be flagged *with* the numbers, and a flat
    or improving strategy must not be.

The journal is never touched: rows are built in memory and the state file is
always under `tmp_path`.
"""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone

import pytest

from quant_nanggroe.engine.analytics.self_eval import (
    DEFAULT_DRIFT_MARGIN,
    SCHEMA_VERSION,
    STATE_INSUFFICIENT,
    STATE_OK,
    SelfEvalError,
    evaluate,
    read_state,
    record,
)

NOW = datetime(2026, 11, 24, 12, 0, tzinfo=timezone.utc)

#: 12 winning-biased trades: measured expectancy 0.475 per trade.
GOOD_PNLS = [1.0, 0.5, -0.2, 0.8, 0.3, 1.2, -0.4, 0.6, 0.9, -0.1, 0.7, 0.4]
#: 12 losing trades: measured expectancy -0.5 per trade.
DECAYED_PNLS = [-0.5, -0.4, -0.9, -0.2, -0.6, -0.3, -0.7, -0.1, -0.8, -0.4, -0.5, -0.6]


def rows(
    strategy: str,
    pnls,
    *,
    magic: int = 1111,
    regime: str = "trending",
    now: datetime = NOW,
) -> list[dict]:
    """Closed-trade rows in the journal's shape, inside the 30-day window."""
    return [
        {
            "strategy": strategy,
            "symbol": "EURUSD",
            "pnl": pnl,
            "close_time": (now - timedelta(days=index + 1)).timestamp(),
            "magic": magic,
            "entry": 100.0,
            "sl": 99.0,
            "exit_price": 100.5 if pnl > 0 else 99.5,
            "regime": regime,
        }
        for index, pnl in enumerate(pnls)
    ]


def test_record_round_trips_through_state_file(tmp_path):
    """The file must be the record: read_state(record(...)) is the same object."""
    path = tmp_path / "self_eval_state.json"
    written = record(rows("trend", GOOD_PNLS), path=path, now=NOW)

    assert written["schema_version"] == SCHEMA_VERSION
    assert written["state"] == STATE_OK
    assert written["generated_at"].startswith("2026-11-24T12:00:00")
    assert written["window_days"] == 30
    # 12 >= required_samples (the scorecard will not issue a verdict under 10).
    assert written["required_samples"] == 10
    assert written["flagged"] == []
    assert written["insufficient"] == []

    entry = written["strategies"]["trend"]
    assert entry["state"] == STATE_OK
    assert entry["n_trades"] == len(GOOD_PNLS)
    assert entry["window"]["days"] == 30
    assert entry["window"]["start"] is not None and entry["window"]["end"] is not None
    assert entry["metrics"]["verdict"] == "PROVEN_GOOD"
    assert entry["metrics"]["expectancy"] == pytest.approx(0.475)
    # Per-regime metrics with their own sample counts, not just a strategy total.
    assert entry["regimes"]["trending"]["n_trades"] == len(GOOD_PNLS)
    assert entry["regimes"]["trending"]["expectancy"] == pytest.approx(0.475)
    assert entry["drift"]["status"] == "no_baseline"

    loaded = read_state(path)
    assert loaded == written
    assert not (tmp_path / "self_eval_state.json.tmp").exists()


def test_corrupt_state_file_is_an_error_not_a_default(tmp_path):
    """Truncated, off-schema and absent files are errors -- not a fresh record."""
    path = tmp_path / "self_eval_state.json"

    path.write_text('{"schema_version": 1, "state": "ok"', encoding="utf-8")
    truncated = path.read_text(encoding="utf-8")
    with pytest.raises(SelfEvalError) as not_json:
        read_state(path)
    assert "not valid JSON" in str(not_json.value)
    # A corrupt file is not silently overwritten by the next measurement.
    with pytest.raises(SelfEvalError):
        record(rows("trend", GOOD_PNLS), path=path, now=NOW)
    assert path.read_text(encoding="utf-8") == truncated

    path.write_text('{"schema_version": 1}', encoding="utf-8")
    with pytest.raises(SelfEvalError) as off_schema:
        read_state(path)
    assert "does not match schema" in str(off_schema.value)

    # A wrong-typed field is rejected too: a record whose numbers are strings
    # would pass a JSON parse and lie to every consumer downstream.
    written = record(rows("trend", GOOD_PNLS), path=tmp_path / "good.json", now=NOW)
    written["strategies"]["trend"]["n_trades"] = "12"
    path.write_text(json.dumps(written), encoding="utf-8")
    with pytest.raises(SelfEvalError) as typed:
        read_state(path)
    assert "n_trades" in str(typed.value)

    missing = tmp_path / "absent.json"
    with pytest.raises(SelfEvalError) as absent:
        read_state(missing)
    assert "missing" in str(absent.value)
    # Only a caller that is about to write a first record may treat it as absent.
    assert read_state(missing, missing_ok=True) is None


def test_unmeasured_strategy_is_insufficient_data_never_a_pass(tmp_path):
    """Four closed trades is not an evaluation. It must not read as healthy."""
    thin = rows("thin", [0.5, -0.3, 0.2, -0.1])
    rec = evaluate(thin, now=NOW)

    assert rec["state"] == STATE_INSUFFICIENT
    assert "thin" in rec["insufficient"]
    entry = rec["strategies"]["thin"]
    assert entry["state"] == STATE_INSUFFICIENT
    assert entry["n_trades"] == 4
    assert entry["drift"]["status"] == "insufficient_data"
    assert entry["drift"]["flagged"] is False
    assert "required 10" in entry["drift"]["reason"]
    assert rec["flagged"] == []
    assert rec["proposals"] == []

    # A recorded thin book persists as insufficient -- not as an empty "ok".
    path = tmp_path / "self_eval_state.json"
    written = record(thin, path=path, now=NOW)
    assert written["state"] == STATE_INSUFFICIENT
    assert read_state(path)["state"] == STATE_INSUFFICIENT

    # And no book at all is the same answer, for the same reason.
    empty = evaluate([], now=NOW)
    assert empty["state"] == STATE_INSUFFICIENT
    assert "no closed trades" in empty["reason"]
    assert empty["strategies"] == {}


def test_decaying_strategy_is_flagged_with_the_numbers_that_triggered_it(tmp_path):
    """Run 1 records the baseline; run 2 measures a collapse against it."""
    path = tmp_path / "self_eval_state.json"
    first = record(rows("momentum", GOOD_PNLS), path=path, now=NOW)
    assert first["strategies"]["momentum"]["metrics"]["expectancy"] == pytest.approx(0.475)

    second = record(
        rows("momentum", DECAYED_PNLS),
        path=path,
        now=NOW + timedelta(days=1),
        drift_margin=0.05,
    )

    assert second["baseline_source"] == "state_file"
    assert second["flagged"] == ["momentum"]
    drift = second["strategies"]["momentum"]["drift"]
    assert drift["status"] == "decayed"
    assert drift["flagged"] is True
    assert drift["baseline_expectancy"] == pytest.approx(0.475)
    assert drift["recent_expectancy"] == pytest.approx(-0.5)
    assert drift["baseline_samples"] == len(GOOD_PNLS)
    assert drift["recent_samples"] == len(DECAYED_PNLS)
    assert drift["drop"] == pytest.approx(0.975)
    assert drift["margin"] == 0.05
    assert "-0.500000" in drift["reason"] and "0.475000" in drift["reason"]

    # The proposal carries the same numbers, so it cannot be quoted alone.
    decay = [p for p in second["proposals"] if p["kind"] == "expectancy_decay"]
    assert len(decay) == 1
    assert decay[0]["strategy"] == "momentum"
    assert decay[0]["action"] == "review_decay"
    assert decay[0]["evidence"] == {
        "baseline_expectancy": drift["baseline_expectancy"],
        "baseline_samples": drift["baseline_samples"],
        "recent_expectancy": drift["recent_expectancy"],
        "recent_samples": drift["recent_samples"],
        "drop": drift["drop"],
        "margin": drift["margin"],
    }


def test_healthy_strategy_is_not_flagged(tmp_path):
    """A flat-to-improving book is measured, and is not a decay finding."""
    path = tmp_path / "self_eval_state.json"
    record(rows("trend", GOOD_PNLS), path=path, now=NOW)
    improved = [p + 0.05 for p in GOOD_PNLS]
    second = record(
        rows("trend", improved),
        path=path,
        now=NOW + timedelta(days=1),
        drift_margin=DEFAULT_DRIFT_MARGIN,
    )

    assert second["state"] == STATE_OK
    assert second["flagged"] == []
    drift = second["strategies"]["trend"]["drift"]
    assert drift["status"] == "ok"
    assert drift["flagged"] is False
    # Improving: the drop is negative, i.e. measured, not absent.
    assert drift["drop"] < 0
    assert second["proposals"] == []


def test_noop_rerun_proposes_nothing(tmp_path):
    """Re-measuring the same book must not invent a finding out of the rerun."""
    path = tmp_path / "self_eval_state.json"
    book = rows("trend", GOOD_PNLS) + rows("carry", [0.2, 0.1, -0.1] * 4)
    first = record(book, path=path, now=NOW)
    second = record(book, path=path, now=NOW)

    assert first["flagged"] == [] and second["flagged"] == []
    assert second["proposals"] == [] and second["blocked"] == []
    # Zero drop, not "no comparison": the baseline was read and matched.
    carry = second["strategies"]["carry"]["drift"]
    assert carry["status"] == "ok"
    assert carry["drop"] == 0
    assert second["state"] == STATE_OK
