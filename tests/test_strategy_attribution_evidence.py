"""An absent strategy signal must never become a confident name.

`_attribute_strategy` resolved the magic through the registry FIRST. Magic
888888 is the legacy default, carried by 706 of 723 journal rows, so every one
of them was stamped `ensemble` before the comment was examined -- including
rows whose comment reads `smc:XAUUSD.vx` or `aroon:BTCUSD.vx`.

That is an absent signal being replaced by a name that makes attribution look
complete. The scorecard then reports a per-strategy PF for a bucket that
merely collected every untagged deal.

Separately, the comment scan used `if k in c` with no word boundary, so `day`
matched inside `intraday` -- the sole source of the one-row `day` bucket -- and
`ict` would match inside `strict` or `predict`.

These tests assert the resolved name for each evidence shape.
"""
import pytest

from quant_nanggroe.engine.journal_sync import _attribute_strategy


def _a(magic, comment="", symbol="XAUUSD"):
    return _attribute_strategy(magic, comment, symbol)


def test_a_comment_naming_a_strategy_beats_the_default_magic():
    """THE DEFECT: 'smc:XAUUSD.vx' was labelled 'ensemble'."""
    assert _a(888888, "smc:XAUUSD.vx") == "smc", (
        "a comment that names smc was overridden by the legacy default magic; "
        "the magic is the weaker piece of evidence and was consulted first"
    )


def test_aroon_in_a_comment_is_not_erased_by_the_default_magic():
    assert _a(888888, "aroon:BTCUSD.vx") == "aroon"


def test_an_untagged_default_magic_is_unknown_not_ensemble():
    """No evidence at all must report no evidence -- not 'ensemble'.

    706 of 723 rows carry this magic. Naming all of them 'ensemble' is how a
    bucket of untagged deals acquires a profit factor.
    """
    assert _a(888888, "") == "unknown", (
        "an untagged deal carrying the legacy default magic was labelled "
        "'ensemble' -- that is the whole defect"
    )


def test_a_bare_default_magic_with_no_comment_is_unknown():
    assert _a(888888) == "unknown"


@pytest.mark.parametrize(
    "comment,expected",
    [
        ("momentum scalp", "momentum"),
        ("ensemble_v3 run", "ensemble"),
        ("hedge_fund_v3 session", "hedge_fund_v3"),
        ("trend_follow entry", "trend_follow"),
    ],
)
def test_multiple_names_in_one_comment_pick_the_longest_real_word(comment, expected):
    """Longest-first so `trend_follow` never degrades to `trend`."""
    assert _a(888888, comment) == expected


def test_day_does_not_match_inside_intraday():
    """The substring bug. 'intraday' contains 'day'."""
    assert _a(888888, "MTF intraday1 bu") != "day", (
        "'day' matched INSIDE the word 'intraday' -- the comment scan has no "
        "word boundary, so an ordinary word invents a strategy bucket"
    )


def test_ict_does_not_match_inside_strict():
    assert _a(888888, "strict risk mode") != "ict"


def test_ict_does_not_match_inside_predict():
    assert _a(888888, "predict next bar") != "ict"


def test_a_real_ict_comment_still_resolves():
    """Positive control: the boundary must not break genuine matches."""
    assert _a(888888, "ict orderblock") == "ict"


def test_a_distinct_magic_still_resolves_without_a_comment():
    """A real, non-default magic carries identity on its own."""
    assert _a(9001, "") == "exchange_mt5_broker", (
        "a specific broker magic must still resolve with no comment -- the fix "
        "only stopped the DEFAULT magic from inventing a name"
    )


def test_unrelated_comment_text_is_unknown():
    assert _a(888888, "some free text") == "unknown"