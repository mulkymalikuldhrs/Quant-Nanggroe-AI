"""CPCV purge/embargo must cover every test run, not the global span.

The pre-fix implementation collapsed a multi-group test set to
``min(test)/max(test)``. With ``n_test_groups > 1`` that kept the training
samples sitting in the gap BETWEEN two separated test groups, although they
carry future information for the earlier group. These tests pin the per-run
behaviour and include the exact leakage shape that used to pass.
"""

from __future__ import annotations

from quant_nanggroe.engine.backtest.cpcv import CombinatorialPurgedCV


def _cv(**kwargs) -> CombinatorialPurgedCV:
    baseline = dict(n_groups=6, n_test_groups=2, purge_gap=5, embargo=3)
    baseline.update(kwargs)
    return CombinatorialPurgedCV(**baseline)


def test_only_purge_windows_are_removed_between_separated_runs():
    """Runs [10..15] and [40..45], train over the whole span.

    The old global-min/max logic treated the entire span 10..45 as test and
    discarded the whole inter-group gap (20..34), destroying valid training
    data. Per-run semantics keep the gap and remove only the windows that
    actually touch a test boundary: 5..9 and 35..39.
    """
    cv = _cv()
    test = list(range(10, 16)) + list(range(40, 46))
    train = [i for i in range(60) if i not in set(test)]

    purged, n_purged = cv._apply_purging(train, test, timestamps=list(range(60)))

    for idx in range(35, 40):
        assert idx not in purged, f"{idx} (pre-run purge window) was kept"
    for idx in range(5, 10):
        assert idx not in purged, f"{idx} (pre-run purge window) was kept"
    for idx in range(25, 35):
        assert idx in purged, f"{idx} is valid training data and was purged"
    assert n_purged == 10
    # Far-away training samples survive.
    assert 0 in purged and 50 in purged


def test_purge_window_applies_before_each_run_not_only_the_first():
    cv = _cv()
    train = list(range(0, 60))
    test = [10, 11, 12, 40, 41, 42]

    purged, _ = cv._apply_purging(train, test, timestamps=list(range(60)))

    # 35..39 precede the second run start (40) within purge_gap=5.
    for idx in range(35, 40):
        assert idx not in purged, f"{idx} leaked into training"
    # 5..9 precede the first run start (10).
    for idx in range(5, 10):
        assert idx not in purged, f"{idx} leaked into training"
    # Beyond both windows.
    assert 30 in purged
    assert 50 in purged


def test_embargo_follows_every_run_end():
    cv = _cv()
    train = list(range(0, 60))
    test = [10, 11, 12, 40, 41, 42]

    embargoed, n_embargoed = cv._apply_embargo(
        train, test, timestamps=list(range(60))
    )

    # 13..15 follow the first run; old code only embargoed after 42.
    for idx in range(13, 16):
        assert idx not in embargoed, f"{idx} escaped the first-run embargo"
    for idx in range(43, 46):
        assert idx not in embargoed, f"{idx} escaped the final-run embargo"
    assert n_embargoed == 6
    assert 12 in embargoed and 42 in embargoed


def test_split_never_trains_inside_a_test_run_or_its_windows():
    """End-to-end invariant over every generated split."""
    cv = _cv(n_groups=6, n_test_groups=2, purge_gap=5, embargo=3)
    timestamps = list(range(60))

    for train, test in cv.split(timestamps):
        test_set = set(int(i) for i in test)
        runs = cv._contiguous_runs(sorted(test_set))
        for idx in (int(i) for i in train):
            assert idx not in test_set
            for start, end in runs:
                assert not (start <= idx <= end), (
                    f"train {idx} inside test run [{start},{end}]"
                )
                assert not (start - cv.purge_gap <= idx < start), (
                    f"train {idx} inside purge window before {start}"
                )
                assert not (end < idx <= end + cv.embargo), (
                    f"train {idx} inside embargo window after {end}"
                )
