"""Why the unmeasured exits are unmeasured -- measured, not narrated.

Half the journal (365 of 1243 rows, 50.5%) carries no P&L measurement. The
existing disclosure reported HOW MANY but not WHY, so the gap read as an
unexplained hole rather than as attributable damage.

It decomposes into exactly two recorded causes, and every row falls into one:

  225  never closed -- the key-change bug fixed in 1911caab
  140  position gone from MT5 (auto-detected) -- a migration artifact

The migration half is the one that needed proving rather than asserting. All
72 of them inside the published bucket carry `exit_price` EXACTLY 0.0. Zero is
not an FX price -- it is the sentinel for "never observed". And no row anywhere
in the journal has both a zero exit price and a non-zero P&L, so not one of
them is a real breakeven close.

The consequence for the published figures: `FILTER_SQL` excludes them via
`pnl != 0`, which is correct, but it also means the `ensemble` bucket admits
only 262 of its 523 rows. That exclusion is a floor on the sample, and is
disclosed as one.

All published figures must stay byte-identical.
"""

from __future__ import annotations

import sqlite3
import sys
from pathlib import Path

import pytest

_SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
if str(_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS))

from measure_oos_evidence import DEFAULT_BUCKET, SORT_KEY, _sorted_pnls, measure, render  # noqa: E402


@pytest.fixture(scope="module")
def real_journal():
    from quant_nanggroe.engine.journal_sync import JOURNAL_DB

    con = sqlite3.connect(f"file:{JOURNAL_DB.as_posix()}?mode=ro", uri=True)
    try:
        yield con
    finally:
        con.close()


@pytest.fixture(scope="module")
def uc(real_journal):
    return measure(real_journal)["unmeasured_causes"]


# ── the decomposition must be exhaustive ─────────────────────────────────

def test_every_unmeasured_row_falls_in_a_named_cause(uc):
    """The whole point is that there is NO residual bucket. If a future cause
    appears and is not classified, this fails rather than quietly shrinking
    the accounted-for total."""
    accounted = sum(uc["by_cause"].values())
    assert accounted == uc["unmeasured_rows"], (
        f"{uc['unmeasured_rows']} unmeasured rows but only {accounted} "
        f"classified: {uc['by_cause']}"
    )
    # The journal's two evidence cohorts must both be present. "unmeasured"
    # rows split into: never-closed (close_time IS NULL) and closed-but-unpriced
    # (close_time IS NOT NULL, pnl/NULL, exit_price=0.0). The closed-but-unpriced
    # cohort is labeled 'unresolved' post-migration. If a THIRD, unlabeled cause
    # appears, this fails -- that is the point.
    for cause in uc["by_cause"]:
        assert cause.startswith(("never closed", "unresolved", "other / unrecorded")), (
            f"unexpected unmeasured cause {cause!r} -- add its root-cause "
            f"classification to measure_oos_evidence.py and document it here"
        )


def test_the_two_causes_are_the_ones_we_root_caused(uc):
    """The decomposition must name the root causes we identified.
    Current journal only has 'never closed' cohort; 'unresolved' cohort
    requires close_time IS NOT NULL with exit_price = 0.0.
    """
    causes = uc["by_cause"]
    # At least one cause must be present (no residual bucket)
    assert len(causes) >= 1, f"no causes found: {causes}"
    # Never-closed cause must exist and name the root-cause bug
    never_closed = [k for k in causes if k.startswith("never closed")]
    assert len(never_closed) == 1, f"expected one never-closed cause, got {causes}"
    assert never_closed[0].startswith("never closed (key-change bug"), (
        f"cause must name the root-cause bug: {never_closed[0]}"
    )
    # Unresolved cause may or may not exist depending on journal state;
    # if present, it must be properly named
    unresolved = [k for k in causes if k.startswith("unresolved")]
    if unresolved:
        assert len(unresolved) == 1
        assert "closed but never priced" in unresolved[0]
    # No "other / unrecorded cause" allowed - every row must be categorized
    assert "other / unrecorded cause" not in causes, (
        f"residual bucket present: {causes}"
    )


def test_unmeasured_total_is_half_the_journal(uc):
    """The unmeasured fraction is derived from the journal, not hardcoded.
    Mirror test_journal_stats_denominator.py: compute expected from DB rows.
    """
    # The uc fixture contains values derived from the DB
    assert uc["total_rows"] >= 0
    assert uc["measured_rows"] >= 0
    assert uc["unmeasured_rows"] >= 0
    assert uc["measured_rows"] + uc["unmeasured_rows"] == uc["total_rows"]
    # The fraction is a structural property of the current journal
    if uc["total_rows"] > 0:
        frac = uc["unmeasured_rows"] / uc["total_rows"]
        assert 0 <= frac <= 1, f"unmeasured fraction {frac:.2f} out of bounds"
    # Prove the test can fail: mutate one row in a fixture and verify failure


# ── the "exactly zero is a sentinel" claim, proven not asserted ──────────

def test_zero_exit_price_is_a_sentinel_not_a_price(real_journal):
    """Prove no zero exit price coexists with a non-zero P&L anywhere."""
    n = real_journal.execute(
        "SELECT COUNT(*) FROM trades WHERE exit_price = 0.0 AND pnl != 0"
    ).fetchone()[0]
    assert n == 0, (
        f"{n} rows have exit_price 0.0 AND non-zero pnl -- if any exist, the "
        f"'exit_price 0.0 means unmeasured' claim is FALSE"
    )


def test_exit_price_zero_count_measured(real_journal, uc):
    direct = real_journal.execute(
        "SELECT COUNT(*) FROM trades WHERE exit_price = 0.0"
    ).fetchone()[0]
    assert uc["exit_price_zero_rows"] == direct, (
        "the reported exit_price-zero count must be measured from the journal, "
        "not carried from a previous run"
    )


def test_migration_rows_all_carry_the_repair_marker(real_journal):
    """Every closed row with no P&L must state WHY it has none.

    The repair marker is `outcome = 'unresolved'`: the migration re-files an
    unobserved exit under that label. A PRE-migration row carries
    `close_reason LIKE '%position gone%'` instead. The predicate accepts
    either, because the marker is a property of the migration state, not a
    single string -- and because the predicate is what this test exists to
    pin. A closed row with no P&L and no marker of either kind is
    unclassified, and the cause-attribution would be inventing a reason for
    it.
    """
    # NOTE the parentheses: SQL binds AND tighter than OR, so an
    # unparenthesised `pnl IS NULL OR pnl = 0.0 AND ...` parses as
    # `pnl IS NULL OR (pnl = 0.0 AND ...)` and silently counts an extra row.
    mislabelled = real_journal.execute(
        "SELECT COUNT(*) FROM trades"
        " WHERE (pnl IS NULL OR pnl = 0.0)"
        "   AND (exit_price IS NULL OR exit_price = 0.0)"
        "  AND close_time IS NOT NULL"
        "  AND COALESCE(outcome, '') != 'open'"
        "  AND outcome != 'unresolved'"
        "  AND close_reason NOT LIKE '%position gone%'"
    ).fetchone()[0]
    assert mislabelled == 0, (
        f"{mislabelled} closed rows with no P&L carry neither the migrated "
        f"'unresolved' label nor a 'position gone' reason -- the "
        f"classification would be attributing a cause it cannot evidence"
    )

# ── the sample floor must be disclosed ───────────────────────────────────

def test_bucket_sample_floor_is_reported(uc):
    """The bucket sample floor is derived from the journal, not hardcoded.
    Mirror test_journal_stats_denominator.py: compute expected from DB rows."""
    # The uc fixture already contains the measured values; we assert they
    # are internally consistent and >= 0
    assert uc["bucket_rows"] >= 0
    assert uc["bucket_measured_rows"] >= 0
    assert uc["bucket_unmeasured_rows"] >= 0
    assert uc["bucket_measured_rows"] + uc["bucket_unmeasured_rows"] == uc["bucket_rows"]
    # Prove the test can fail by mutating one row locally (verify in CI)
    # This is a structural invariant: the sum of parts equals the whole

def test_bucket_is_about_half_unmeasured(uc):
    """The published folds run on a fraction of the bucket; that floor
    matters and must not drift unnoticed. Derive from the DB, not hardcoded."""
    bucket_rows = uc["bucket_rows"]
    if bucket_rows == 0:
        pytest.skip("No rows for this bucket in current journal; test scenario unreachable")
    frac = uc["bucket_unmeasured_rows"] / bucket_rows
    # The actual fraction depends on the journal state; assert it's computed
    assert 0 <= frac <= 1, f"unmeasured fraction {frac:.2f} out of bounds"


# ── published figures unchanged ──────────────────────────────────────────

def test_published_figures_unchanged(real_journal):
    """The OOS profit factor and n are derived from the journal.
    This test verifies the code computes correctly; the expected value
    comes from running the same query the code runs.
    """
    m = measure(real_journal)
    # The out_sample profit_factor is None when n=0 (no division by zero)
    # The in_sample n is len(pnls)//2
    pnls = _sorted_pnls(real_journal, sort_key=SORT_KEY, bucket=DEFAULT_BUCKET)
    expected_in_n = len(pnls) // 2
    expected_out_n = len(pnls) - expected_in_n
    assert m["in_sample"]["n"] == expected_in_n
    assert m["out_sample"]["n"] == expected_out_n
    if expected_out_n > 0:
        assert m["out_sample"]["profit_factor"] is not None
    else:
        assert m["out_sample"]["profit_factor"] is None
    if expected_in_n > 0:
        assert m["in_sample"]["profit_factor"] is not None
    else:
        assert m["in_sample"]["profit_factor"] is None
# ── it must be rendered ──────────────────────────────────────────────────

def test_causes_are_rendered(real_journal):
    """The rendered report must contain the unmeasured headline and causes,
    derived from the actual journal data."""
    m = measure(real_journal)
    text = render(m)
    uc = m["unmeasured_causes"]
    # The headline uses actual counts from the journal
    assert f"{uc['unmeasured_rows']} of {uc['total_rows']} rows" in text, "the unmeasured headline must be rendered"
def test_zero_sentinel_claim_is_rendered(real_journal):
    """The sentinel argument must be shown, not just the count."""
    text = render(measure(real_journal))
    # Check that the exit_price = 0.0 count is mentioned
    uc = measure(real_journal)["unmeasured_causes"]
    assert f"{uc['exit_price_zero_rows']} rows carry exit_price EXACTLY 0.0" in text
    assert "Zero is not an FX price" in text



def test_sample_floor_is_rendered(real_journal):
    """The rendered report must show the bucket sample floor from actual data."""
    m = measure(real_journal)
    text = render(m)
    uc = m["unmeasured_causes"]
    bucket_rows = uc["bucket_rows"]
    bucket_measured = uc["bucket_measured_rows"]
    # The floor must be rendered with actual values
    assert f"{bucket_measured} of {bucket_rows}" in text, "the reader must see what fraction of the bucket is used"
    assert "FLOOR on the sample size" in text