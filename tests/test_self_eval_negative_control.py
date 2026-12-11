"""Negative control: the self-evaluation must demote a bad strategy on its own.

Two failure modes are pinned here, and the second is the one that matters:

  * a strategy whose measured edge is negative over enough trades is *named* --
    a demote proposal with the numbers that produced it, not silence;
  * a bucket whose rows cannot be attributed to the strategy carrying the label
    is **blocked**, not demoted. Demoting on unattributable rows is an unforced
    error: the historical ``_magic_map.get(name, 888888)`` default collapsed 81
    of 85 strategies into one magic, so those rows may not be this strategy's at
    all. ``attribution_of`` in `strategy_scorecard` is the existing rule for
    that question; this module reuses it instead of re-deriving it.

If the contaminated case demoted, the module would be measuring the collapsed
bucket and reporting it as a strategy finding -- exactly the defect the
attribution guard exists to stop.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from quant_nanggroe.engine.analytics.self_eval import STATE_BLOCKED, evaluate
from quant_nanggroe.engine.analytics.strategy_scorecard import LEGACY_DEFAULT_MAGIC

NOW = datetime(2026, 11, 24, 12, 0, tzinfo=timezone.utc)

#: 22 losing trades: n clears the scorecard's NEGATIVE_EDGE bar (n >= 20).
BAD_PNLS = [-1.0, -0.8, -0.2, -1.4, -0.6, -1.1, -0.3, -0.9, -1.6, -0.4, -0.7,
            -1.2, -0.5, -0.9, -0.3, -1.0, -0.8, -1.3, -0.2, -0.6, -1.1, -0.7]
#: 22 winning-biased trades, so "everything looks bad" cannot explain a flag.
GOOD_PNLS = [-p * 0.5 + 1.2 for p in BAD_PNLS]


def rows(strategy: str, pnls, *, magic: int = 1111) -> list[dict]:
    return [
        {
            "strategy": strategy,
            "symbol": "EURUSD",
            "pnl": pnl,
            "close_time": (NOW - timedelta(days=index + 1)).timestamp(),
            "magic": magic,
            "entry": 100.0,
            "sl": 99.0,
            "exit_price": 100.5 if pnl > 0 else 99.5,
            "regime": "ranging",
        }
        for index, pnl in enumerate(pnls)
    ]


def test_bad_strategy_is_demoted_as_a_proposal_not_a_silent_pass():
    rec = evaluate(rows("bad", BAD_PNLS) + rows("good", GOOD_PNLS), now=NOW)

    entry = rec["strategies"]["bad"]
    assert entry["state"] == "ok"  # measured: 22 samples, attributable
    assert entry["metrics"]["verdict"] == "NEGATIVE_EDGE"
    assert entry["metrics"]["expectancy"] < 0
    assert entry["attribution"]["attributable"] is True

    demotions = [p for p in rec["proposals"] if p["action"] == "demote"]
    assert [p["strategy"] for p in demotions] == ["bad"]
    assert demotions[0]["kind"] == "negative_edge"
    assert demotions[0]["evidence"]["n_trades"] == len(BAD_PNLS)
    assert demotions[0]["evidence"]["expectancy"] == entry["metrics"]["expectancy"]
    assert "-" in demotions[0]["reason"] or "negative" in demotions[0]["reason"]

    # The good strategy in the same run is untouched.
    assert "good" not in [p["strategy"] for p in rec["proposals"]]
    assert rec["strategies"]["good"]["metrics"]["verdict"] != "NEGATIVE_EDGE"


def test_contaminated_bucket_is_blocked_not_demoted():
    """All rows carry the legacy default magic: the verdict cannot be acted on."""
    rec = evaluate(
        rows("ghost", BAD_PNLS, magic=LEGACY_DEFAULT_MAGIC),
        now=NOW,
    )

    entry = rec["strategies"]["ghost"]
    assert entry["metrics"]["verdict"] == "NEGATIVE_EDGE"  # still measured
    assert entry["attribution"]["attributable"] is False
    assert entry["attribution"]["default_magic_rows"] == len(BAD_PNLS)

    assert [p for p in rec["proposals"] if p["action"] == "demote"] == []
    assert rec["state"] == STATE_BLOCKED
    blocked = [b for b in rec["blocked"] if b["action"] == "demote"]
    assert [b["strategy"] for b in blocked] == ["ghost"]
    assert "cannot be attributed" in blocked[0]["reason"]
    # Suppressed, not discarded: the numbers that would have demoted are still
    # published beside the block.
    assert blocked[0]["evidence"]["expectancy"] == entry["metrics"]["expectancy"]
    assert blocked[0]["evidence"]["n_trades"] == len(BAD_PNLS)


def test_bad_strategy_below_the_verdict_bar_is_not_demoted():
    """10 losing trades is short of NEGATIVE_EDGE's 20, and 9 is short of any
    verdict at all. Neither may be demoted."""
    rec = evaluate(rows("small", BAD_PNLS[:10]), now=NOW)

    entry = rec["strategies"]["small"]
    assert entry["metrics"]["verdict"] == "NEUTRAL"
    assert entry["state"] == "ok"  # 10 samples: measured, just not negative-edge
    assert [p for p in rec["proposals"] if p["action"] == "demote"] == []

    thin = evaluate(rows("thinner", BAD_PNLS[:9]), now=NOW)
    assert thin["strategies"]["thinner"]["metrics"]["verdict"] == "INSUFFICIENT_DATA"
    assert thin["strategies"]["thinner"]["state"] == "insufficient_data"
    assert [p for p in thin["proposals"] if p["action"] == "demote"] == []


def test_healthy_strategy_produces_no_finding():
    rec = evaluate(rows("good", GOOD_PNLS), now=NOW)

    assert rec["proposals"] == []
    assert rec["blocked"] == []
    assert rec["flagged"] == []
    assert rec["state"] == "ok"
    entry = rec["strategies"]["good"]
    assert entry["metrics"]["expectancy"] > 0
    assert entry["metrics"]["verdict"] != "NEGATIVE_EDGE"


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(pytest.main([__file__, "-q"]))
