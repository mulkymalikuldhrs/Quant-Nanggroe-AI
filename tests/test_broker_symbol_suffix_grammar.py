"""The suffix grammar must recognise digits, not just letters.

## The defect this pins

`_TRAILING_LOWER = re.compile(r"^[A-Z]{6}[a-z]+$")` matched a suffix made only
of lowercase letters, so every broker name whose suffix carries a digit fell
through to the `.upper()` fallback:

    split_suffix("XAUUSDm2")  ->  ('XAUUSDM2', '')   # suffix lost
    canonical("XAUUSDm2")     ->  'XAUUSDM2'         # untradeable string

`XAUUSDM2` is a string no terminal hosts. It is the same failure the module
docstring calls out for `EURUSDm` -> `EURUSDM`, reached by a different route:
the letters were visible to the old rule but the digits were not, so `m2`
failed the match entirely and the case fold then corrupted the base. A strategy
written against `XAUUSD` silently stops resolving.

These tests assert observable behaviour of `canonical` and `split_suffix`, not
the pattern itself. Every digit case below fails if the pattern is reverted to
`^[A-Z]{6}[a-z]+$`; `test_a_digit_only_tail_is_not_a_suffix` additionally fails
if it is over-widened to the naive `^[A-Z]{6}[a-z0-9]+$`.
"""

from __future__ import annotations

import pytest

from quant_nanggroe.utils.broker_symbols import canonical, split_suffix

# ── The six cases the grammar must satisfy ───────────────────────────────────


@pytest.mark.parametrize(
    "raw,expected_base,expected_suffix",
    [
        ("XAUUSDm2", "XAUUSD", "m2"),    # digits after letters — the bug
        ("XAUUSDc", "XAUUSD", "c"),      # letters-only suffix, unchanged
        ("XAUUSDvxc", "XAUUSD", "vxc"),  # multi-letter suffix, unchanged
        ("EURUSD.vx", "EURUSD", "vx"),   # the dotted path is separate
        ("XAUUSD", "XAUUSD", ""),        # bare pair, nothing to strip
        ("XAUUSDX", "XAUUSDX", ""),      # 7 uppercase is NOT pair+suffix
    ],
    ids=["digits", "letters", "multi-letter", "dot", "bare", "seven-upper"],
)
def test_suffix_grammar(raw, expected_base, expected_suffix):
    """The six named cases, on both entry points.

    `XAUUSDm2` is the one the old `[a-z]+` pattern got wrong: it returned
    `('XAUUSDM2', '')` because the digits defeated the match entirely, losing
    the suffix *and* mangling the base with the `.upper()` fallback. `XAUUSDX`
    pins the opposite direction — with no lowercase or digit tail there is no
    suffix to claim, so the name stays whole rather than being read as
    `XAUUSD` + `X`.
    """
    assert split_suffix(raw) == (expected_base, expected_suffix)
    assert canonical(raw) == expected_base


# ── Real broker names that were wrong before ─────────────────────────────────


@pytest.mark.parametrize(
    "raw,expected_base,expected_suffix",
    [
        ("XAUUSDm2", "XAUUSD", "m2"),
        ("EURUSDm2", "EURUSD", "m2"),
        ("XAUUSDmx", "XAUUSD", "mx"),
        ("XAUUSDm5", "XAUUSD", "m5"),
        ("EURUSDc2", "EURUSD", "c2"),      # digits after a lowercase letter
        ("EURUSD2c", "EURUSD", "2c"),      # digits before one
        ("XAUUSD.raw2", "XAUUSD", "raw2"),  # digits after a dotted suffix
        ("XAUUSD.m2", "XAUUSD", "m2"),     # dotted, digit-bearing
        ("US30.cash", "US30", "cash"),     # a real non-pair, dotted
        ("US30.cash2", "US30", "cash2"),
    ],
    ids=[
        "xauusd-m2",
        "eurusd-m2",
        "mx",
        "m5",
        "lowercase-c2",
        "leading-2c",
        "raw2",
        "dot-m2",
        "us30-cash",
        "us30-cash2",
    ],
)
def test_live_broker_names_resolve(raw, expected_base, expected_suffix):
    """Letter+digit suffixes in the wild, including on non-FX pairs.

    `US30.cash` is here deliberately: the suffix grammar must not assume the
    base is six letters. It arrives through the dotted branch, which this fix
    does not touch, and pinning it guards against a future "make the regex
    smarter" edit that assumes an FX pair is the only thing in play.

    `EURUSDC2` is deliberately absent — uppercase `C` makes the tail uppercase,
    so it is not a suffix at all. See the digit-only test below.
    """
    assert split_suffix(raw) == (expected_base, expected_suffix)


@pytest.mark.parametrize(
    "raw",
    [
        "XAUUSDm2",
        "EURUSDm2",
        "XAUUSDmx",
        "US30.cash",
        "XAUUSD.m2",
        "EURUSD2c",
        "XAUUSD.raw2",
    ],
)
def test_canonical_never_disagrees_with_split_suffix(raw):
    """`canonical` and `split_suffix` share one rule, so they cannot diverge.

    They are two separate functions reading two separate branches (dot vs no
    dot), each with its own `.upper()` fallback. When they drift, `resolve()`
    and `discover_suffixes()` disagree about which pair a name belongs to — the
    failure where a symbol resolves under one path and is reported under the
    other. Asserting the invariant catches divergence introduced anywhere,
    rather than restating either function's output.
    """
    base, _suffix = split_suffix(raw)
    assert canonical(raw) == base


def test_a_seven_uppercase_letter_name_is_not_split():
    """No lowercase or digit tail means no suffix — the name is opaque.

    This guards against reading `XAUUSDX` as `XAUUSD` + `X`. It is not
    hypothetical padding: the MetaQuotes demo terminal (login 113901763, server
    MetaQuotes-Demo, 12306 symbols) hosts `USTECH100M`, whose tail is uppercase
    and which must therefore be left whole by any suffix rule.
    """
    for raw in ("XAUUSDX", "USTECH100M", "ABCDEFG"):
        base, suffix = split_suffix(raw)
        assert suffix == "", f"{raw} must not be split, got {base!r}/{suffix!r}"
        assert canonical(raw) == raw


def test_a_digit_only_tail_is_not_a_suffix():
    """`TECHDE30` is a real index, and splitting it would invent `TECHDE`.

    The naive widening `^[A-Z]{6}[a-z0-9]+$` matches this and returns
    `('TECHDE', '30')` — manufacturing a pair that exists on no terminal out of
    a name the terminal really does host, which is the one thing this module
    must never do. The grammar therefore requires the tail to carry at least
    one lowercase letter, and leaves purely numeric tails unresolved.

    `USTECH100M` is the sibling case: digits *and* an uppercase letter in the
    tail, equally unsplit for the same reason.
    """
    assert split_suffix("TECHDE30") == ("TECHDE30", "")
    assert canonical("TECHDE30") == "TECHDE30"
    assert split_suffix("USTECH100M") == ("USTECH100M", "")


@pytest.mark.parametrize("garbage", ["", "   ", "???", "123", "x", ".", "..", "-"])
def test_junk_input_does_not_raise(garbage):
    """Garbage in must not raise; the module returns a name instead.

    These functions are reached from API handlers and health checks on whatever
    string arrives, so an IndexError or a re.error on a malformed symbol would
    take down the endpoint rather than reporting one unresolved pair. Degenerate
    dotted input returns a degenerate answer — `'..'` yields `('.', '')` — which
    is pre-existing dotted-branch behaviour and is the contract worth holding:
    a string comes back, not an exception.
    """
    base, suffix = split_suffix(garbage)
    assert isinstance(base, str)
    assert isinstance(suffix, str)
    assert isinstance(canonical(garbage), str)


def test_the_four_pre_existing_user_named_cases_still_parse_exactly():
    """The cases already pinned in `test_pending_orders_and_symbols.py`.

    Widening the grammar must not disturb any of them — the regression guard on
    the fix itself, independent of the new cases above.
    """
    expected = {
        "EURUSD.vx": ("EURUSD", "vx"),      # Valetax
        "EUR-USD.vx": ("EURUSD", "vx"),
        "EURUSDm": ("EURUSD", "m"),         # ECN
        "EURUSD.pro": ("EURUSD", "pro"),    # prop firm
    }
    for raw, want in expected.items():
        assert split_suffix(raw) == want
        assert canonical(raw) == want[0]


def test_suffix_case_is_preserved_for_symbol_select():
    """`split_suffix` keeps the suffix's exact case; `symbol_select` needs it.

    The fix adds characters to the tail but must not normalise them: Valetax
    uses lowercase `.vx`, and upper-casing a suffix breaks the lookup. A
    letter+digit suffix is only useful if its digits survive verbatim too.
    """
    assert split_suffix("EURUSD.vx")[1] == "vx"
    assert split_suffix("XAUUSDm2")[1] == "m2"
    assert split_suffix("EURUSDc2")[1] == "c2"
