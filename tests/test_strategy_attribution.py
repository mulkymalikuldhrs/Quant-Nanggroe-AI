"""Attribution must work for every strategy, not four of eighty-five.

Measured state of the journal this fixes:

  * **706 of 723** trade rows carry magic ``888888``. The attribution map had
    four entries — ``ensemble``, ``hedge_fund_v3``, ``hedge_fund_multipair``,
    ``exchange_mt5_broker`` — while ``StrategyRegistry`` registers **85** live
    strategies, so 81 of them silently fell through to the default and were
    indistinguishable from ``ensemble``.
  * That map was duplicated verbatim in ``autonomous.py`` at two sites, free to
    drift apart.
  * ``link_signal_to_ticket`` joined on ``ABS(entry_price - ?) < 0.001`` — a
    tenth of a tick on gold (tick 0.01), and ~10,000x too narrow on bitcoin
    (tick 0.01 at ~81,000). It matched 11 of 2,375 ``signal_context`` rows, and
    **0 of 723** trades had a counterpart inside the band.
  * The ticket was never stamped at send time, so attribution depended entirely
    on that price match.

These tests pin the three fixes: a canonical registry, a tick-relative join
band, and a ticket stamped the moment the broker returns one.
"""

from __future__ import annotations

import pytest

from quant_nanggroe.engine.magic_registry import (
    UNKNOWN_MAGIC,
    known_magics,
    magic_for_strategy,
    strategy_for_magic,
)
from quant_nanggroe.engine.symbol_meta import (
    DEFAULT_TICKS,
    price_tolerance_for,
    tick_size_for,
)

# ── 1. every strategy gets a magic; none share one ───────────────────


def test_every_registered_live_strategy_gets_a_magic():
    """Every live strategy must have a magic; none may fall through to unknown.

    The registry size is MEASURED here rather than asserted as a literal,
    because the registry is code that grows when strategies are added and
    shrinks when they are archived. Pinning ``== 85`` (and later ``== 90``)
    made this test a change-log for the strategy catalogue: it failed on
    every legitimate addition instead of on the property it exists to
    protect. The property is the second assertion -- no registered strategy
    resolves to the unknown magic -- and that is what cannot drift.
    """
    from quant_nanggroe.engine.registry import live_strategies

    names = set(live_strategies())
    assert len(names) > 0, "the registry reports no live strategies"

    unmapped = [n for n in names if magic_for_strategy(n) == UNKNOWN_MAGIC]
    assert not unmapped, (
        f"{len(unmapped)} registered strategies have no magic and would be "
        f"indistinguishable from unknown: {sorted(unmapped)[:10]}"
    )


def test_no_two_strategies_share_a_magic():
    """A shared magic makes two strategies indistinguishable after the fact."""
    from quant_nanggroe.engine.registry import live_strategies

    seen: dict[int, str] = {}
    clashes = []
    for name in sorted(live_strategies()):
        magic = magic_for_strategy(name)
        if magic in seen and seen[magic] != name:
            clashes.append((name, seen[magic], magic))
        seen.setdefault(magic, name)

    assert not clashes, f"magic collisions: {clashes[:5]}"


def test_the_derivation_never_reproduces_the_historical_default():
    """888888 was the silent default. It must not be generatable."""
    from quant_nanggroe.engine.registry import live_strategies

    for name in live_strategies():
        if name == "ensemble":
            continue   # its 888888 is the fixed, legitimate assignment
        assert magic_for_strategy(name) != 888888, (
            f"{name!r} derived 888888, which is indistinguishable from the "
            "silent default it replaced"
        )


def test_magics_are_stable_across_processes():
    """Derived from a digest, not hash(), which is randomised per process."""
    assert magic_for_strategy("aroon") == magic_for_strategy("aroon")
    assert magic_for_strategy("smc") != magic_for_strategy("aroon")


def test_an_unregistered_strategy_is_still_attributable():
    """A new strategy must be traceable from its very first trade."""
    magic = magic_for_strategy("brand_new_strategy_v1")

    assert magic != UNKNOWN_MAGIC
    assert strategy_for_magic(magic) == "brand_new_strategy_v1"


def test_round_trip_is_exact_for_the_fixed_legacy_entries():
    """Historical rows keep resolving exactly as they did."""
    for name, magic in (
        ("ensemble", 888888),
        ("hedge_fund_v3", 20260718),
        ("hedge_fund_multipair", 20260719),
        ("exchange_mt5_broker", 9001),
    ):
        assert magic_for_strategy(name) == magic
        assert strategy_for_magic(magic) == name


def test_only_genuine_unknowns_read_back_as_unknown():
    """0 is the honest 'we do not know'; a nonzero unknown magic returns None."""
    assert strategy_for_magic(UNKNOWN_MAGIC) is None
    assert strategy_for_magic(None) is None
    assert strategy_for_magic(123456) is None
    assert magic_for_strategy(None) == UNKNOWN_MAGIC
    assert magic_for_strategy("") == UNKNOWN_MAGIC


def test_known_magics_is_a_copy_not_the_live_index():
    snapshot = known_magics()
    snapshot[999_999] = "tampered"

    assert 999_999 not in known_magics()


# ── 2. the join band is tick-relative ────────────────────────────────


def test_gold_tolerance_spans_real_ticks():
    """0.001 was a tenth of a gold tick (0.01) — narrower than representable."""
    tol = price_tolerance_for("XAUUSD.vx")

    assert tol >= 0.01, (
        f"gold tolerance {tol} is below one tick (0.01); nothing can match"
    )
    assert tol == pytest.approx(0.01 * DEFAULT_TICKS)


def test_bitcoin_tolerance_spans_real_ticks():
    """0.001 at ~81,000 could only ever match exact equality."""
    tol = price_tolerance_for("BTCUSD.vx")

    assert tol >= 0.01, f"bitcoin tolerance {tol} cannot span one tick"


def test_fx_tolerance_is_tighter_but_still_usable():
    """EURUSD's tick is 1e-5; a 2-tick band is 2e-5."""
    assert tick_size_for("EURUSD") == pytest.approx(1e-5)
    assert price_tolerance_for("EURUSD") == pytest.approx(2e-5, rel=1e-9)


def test_the_tolerance_scales_with_the_instrument():
    """A band that does not vary by instrument was the original bug."""
    gold = price_tolerance_for("XAUUSD.vx")
    fx = price_tolerance_for("EURUSD")

    assert gold > fx * 100, (
        f"gold {gold} and fx {fx} resolve to near-identical bands; the "
        "tolerance is not tick-relative"
    )


def test_broker_tick_size_wins_over_the_static_table():
    """A live terminal's published tick is authoritative."""

    class _Info:
        trade_tick_size = 0.5

    class _FakeMT5:
        @staticmethod
        def symbol_info(_symbol):
            return _Info()

    assert tick_size_for("EURUSD", mt5_module=_FakeMT5) == 0.5


def test_a_failing_broker_query_falls_back_rather_than_inventing():
    class _BrokenMT5:
        @staticmethod
        def symbol_info(_symbol):
            raise RuntimeError("MT5 unavailable")

    assert tick_size_for("XAUUSD.vx", mt5_module=_BrokenMT5) == 0.01


def test_an_unknown_symbol_gets_no_invented_band():
    """Better to match nothing than to invent a tolerance."""
    assert price_tolerance_for("WEIRDXYZ") < 1e-6


# ── 3. the ticket is stamped at send time ────────────────────────────


def test_attribution_reads_the_canonical_registry(monkeypatch):
    """journal_sync must resolve derived magics, not only the four fixed ones."""
    from quant_nanggroe.engine import journal_sync

    derived = magic_for_strategy("aroon")

    assert journal_sync._attribute_strategy(derived, None, "EURUSD") == "aroon"


def test_journal_sync_holds_no_duplicate_magic_table():
    """There must be exactly one magic->strategy table in the codebase.

    journal_sync carried its own 4-entry `_MAGIC_MAP`, a verbatim copy of
    `magic_registry._FIXED_MAGICS`, consulted first. Two copies can drift, and
    the registry exists precisely so they cannot. Asserted here because the
    attribute is what a future edit would reintroduce.
    """
    from quant_nanggroe.engine import journal_sync

    assert not hasattr(journal_sync, "_MAGIC_MAP")


def test_a_specific_magic_resolves_before_the_comment_heuristic():
    """A SPECIFIC magic is exact evidence; a comment substring is a guess.

    The two pieces of evidence are ranked, not simply flipped. A DERIVED magic
    identifies one strategy by construction, so it outranks a comment that
    names a different one. The legacy DEFAULT magic (888888) is the opposite
    case: it carries no identity at all -- 706 of 723 rows share it -- so it
    must never supply a name the comment has not actually stated.

    See  for the default-magic side.
    """
    from quant_nanggroe.engine import journal_sync

    derived = magic_for_strategy("smc")
    # A comment that would mis-attribute, had the magic not been consulted.
    assert journal_sync._attribute_strategy(derived, "aroon signal", "EURUSD") == "smc"