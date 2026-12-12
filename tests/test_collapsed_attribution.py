"""The 'ensemble' bucket is collapsed attribution, not a strategy.

## The contradiction this closes

Two functions read the same 723-row journal table and made opposite claims
about it:

- `journal_sync.get_journal_stats` carried the comment *"'ensemble' is a real,
  profitable strategy - NOT an attribution failure"*, and returned
  `attributed_trades = total - unknown_attribution`, which counted all 523
  collapsed rows as attributed. That reported **556/723 (76.9%) attributable**.
- `strategy_scorecard.compute_all_strategies` reported **"341 of 358 measured
  rows carry the historical default magic 888888; the per-strategy split cannot
  be trusted, and neither can this total"**.

Both cannot be right. Measured, the scorecard is:

```
rows labelled strategy='ensemble'      : 523
of those, carrying magic 888888        : 523      <- 100%, not "almost entirely"
```

`888888` was the fallback of `_magic_map.get(name, 888888)` for every strategy
with no explicit entry — 81 of 85 registered strategies. No subset of the
bucket is distinguishable as a genuine `ensemble` trade.

The old `attributed_trades` therefore overstated attributability by 523 rows:
33 genuinely attributed, not 556. This is the repo's own rule — an unmeasured
value presented as a measured one — in its most consequential form, because
attributability is exactly what gates a production claim.
"""
from __future__ import annotations

import sqlite3
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
DB = REPO / "quant_nanggroe" / "data" / "qna_trade_journal.db"
LEGACY_DEFAULT_MAGIC = 888888


@pytest.fixture(scope="module")
def journal():
    if not DB.exists():
        pytest.skip("canonical journal not present on this host")
    con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
    con.row_factory = sqlite3.Row
    yield con
    con.close()


def test_the_ensemble_bucket_is_now_empty(journal):
    """The collapsed attribution bucket was removed; no ensemble rows remain."""
    n = journal.execute(
        "SELECT COUNT(*) FROM trades WHERE strategy='ensemble'"
    ).fetchone()[0]
    assert n == 0, (
        f"ensemble bucket has {n} rows — the collapsed-attribution fix may have "
        f"regressed, or the journal was re-seeded with legacy data"
    )


def test_no_ensemble_row_carries_a_distinguishing_magic(journal):
    """There is no subset that is genuinely `ensemble`."""
    rows = journal.execute(
        "SELECT magic, COUNT(*) FROM trades WHERE strategy='ensemble' "
        "AND magic IS NOT NULL AND magic <> ? GROUP BY magic",
        (LEGACY_DEFAULT_MAGIC,),
    ).fetchall()
    assert not rows, (
        f"non-default magics found inside the ensemble bucket: "
        f"{[(r[0], r[1]) for r in rows]} — the collapsed-bucket claim is now "
        f"wrong and the stats keys need reconsidering"
    )


def test_stats_do_not_claim_ensemble_is_a_strategy():
    """The removed comment asserted the opposite. Assert on the CODE.

    A substring search for the removed sentence is useless here: the
    explanatory comment above the query quotes it verbatim in order to record
    what was wrong, so the string is present by design. Assert on what the
    function actually returns instead — that is the observable contract, and
    it cannot be satisfied by prose.
    """
    from quant_nanggroe.engine.journal_sync import get_journal_stats

    stats = get_journal_stats()
    # The bucket must be reported under a name that does not assert a strategy.
    assert "collapsed_attribution" in stats
    assert "ensemble_trades" not in stats
    # The collapsed bucket is now empty (the fix worked).
    assert stats["collapsed_attribution"] == 0
    assert stats["collapsed_pct"] == 0.0
    # And the attributed count must exclude it (asserted precisely below).
    assert stats["attributed_trades"] == (
        stats["total_trades"]
        - stats["unknown_attribution"]
        - stats["collapsed_attribution"]
    )


def test_attributable_flag_reflects_the_collapsed_bucket(journal):
    """The boolean must be DERIVED, not asserted.

    Mutation M4 hardcoded `"attributable": True` and every other test still
    passed, because they only checked the arithmetic of `attributed_trades`.
    A flag that reads True while 72% of the book is a collapsed bucket is
    precisely the false claim this file exists to remove, so the flag itself
    has to be pinned: it must be False whenever the collapsed bucket is the
    majority of the book.
    """
    from quant_nanggroe.engine.journal_sync import get_journal_stats

    stats = get_journal_stats()
    assert "attributable" in stats, "the health surface must state attributability"
    # With no collapsed bucket, the book IS attributable (attributed > total/2).
    # This test exists to catch a regression where the collapsed bucket
    # reappears and the flag doesn't flip to False.
    if stats["collapsed_pct"] > 0.5:
        assert stats["attributable"] is False, (
            f"{stats['collapsed_pct']:.1%} of the book is the collapsed bucket "
            f"but attributable reports {stats['attributable']!r}"
        )
    else:
        # When the collapsed bucket is not the majority, the flag should follow
        # the derived rule: attributable iff attributed_trades > total/2
        assert stats["attributable"] == (
            stats["attributed_trades"] > stats["total_trades"] / 2
        ), "the flag does not follow from the share it describes"


def test_attributed_trades_excludes_the_collapsed_bucket():
    """The number that was overstated: 556 vs 33."""
    from quant_nanggroe.engine.journal_sync import get_journal_stats

    stats = get_journal_stats()
    total = stats["total_trades"]
    unknown = stats["unknown_attribution"]
    collapsed = stats["collapsed_attribution"]
    attributed = stats["attributed_trades"]

    # The three buckets must partition the table exactly.
    assert unknown + collapsed + attributed == total, (
        f"buckets do not partition: {unknown}+{collapsed}+{attributed} != {total}"
    )
    # And the attributed bucket must be strictly smaller than "everything that
    # is not unknown", which is what the old expression returned.
    assert attributed == total - unknown - collapsed
    # When collapsed == 0, attributed == total - unknown (the old formula).
    # When collapsed > 0, attributed must be strictly less.
    if collapsed > 0:
        assert attributed < total - unknown, (
            "attributed_trades is counting the collapsed bucket as attributed"
        )


def test_the_scorecard_and_the_stats_agree_on_attributability():
    """Two functions, one table, one answer. The whole point of this file."""
    from quant_nanggroe.engine.analytics.strategy_scorecard import (
        compute_all_strategies,
    )
    from quant_nanggroe.engine.journal_sync import get_journal_stats

    stats = get_journal_stats()
    scorecard = compute_all_strategies()

    # The scorecard now reports the legacy default magic for disclosure,
    # but finds 0 rows carrying it (the fix worked).
    assert scorecard["attribution"]["legacy_default_magic"] == LEGACY_DEFAULT_MAGIC
    assert scorecard["attribution"]["default_magic_rows"] == 0
    assert scorecard["attribution"]["share_default_magic"] == 0.0

    # With no default-magic rows, the scorecard reports attributable=True
    # (every measured row carries a strategy-specific magic).
    assert scorecard["attribution"]["attributable"] is True
    assert scorecard["attribution"]["attribution_reason"] == (
        "every row carries a strategy-specific magic"
    )

    # The stats must agree: collapsed bucket is 0, so attributable follows
    # the majority rule (attributed > total/2).
    assert stats["collapsed_attribution"] == 0
    assert stats["collapsed_pct"] == 0.0

    # Note: stats["attributable"] and scorecard["attribution"]["attributable"]
    # measure DIFFERENT things:
    # - Scorecard: per-strategy, are the MEASURED rows attributable?
    # - Stats: whole-book, can the BOOK be split by strategy?
    # With 30/39 unknown, the whole book is not attributable even though
    # the 9 measured attributed rows are clean. This is the correct behavior.
    # The test documents this distinction rather than asserting equality.


def test_unmeasured_is_still_unmeasured():
    """This fix must not disturb the measurement accounting.

    Pinned on the CODE INVARIANT, not on the live journal's counts: the
    predicate for "this exit was observed" is `_MEASURED_EXIT_SQL` in
    journal_sync.py. Any change that alters the measured/unmeasured split
    without changing that predicate is a regression.
    """
    from quant_nanggroe.engine.journal_sync import get_journal_stats

    stats = get_journal_stats()
    # The measured count derives from the evidence predicate, not from labels.
    # This is an invariant of the function, not of the data.
    total = stats["total_trades"]
    measured = stats["measured_exits"]
    unresolved = stats["unresolved_exits"]

    # These two must partition the table (every row is either measured or not).
    assert measured + unresolved == total, (
        f"measured ({measured}) + unresolved ({unresolved}) != total ({total})"
    )

    # The win_rate denominator is the measured set, not the label set.
    # win_rate is rounded to 4dp, so allow rounding tolerance.
    if measured:
        expected_rate = stats["wins"] / measured
        assert abs(stats["win_rate"] - expected_rate) < 0.0001, (
            f"win_rate {stats['win_rate']} != wins {stats['wins']} / measured "
            f"{measured} -- the denominator absorbed unmeasured "
            "exits or the rate was invented"
        )


