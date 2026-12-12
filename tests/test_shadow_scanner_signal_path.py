"""Regression pin for the shadow scanner's signal-construction path.

`ShadowScanner._evaluate_rule` returns a `ShadowSignal` whose `strategy_id` field
was filled from a bare name `strategy_id` that the method never receives as a
parameter and never binds locally. Every rule whose entry conditions are met
therefore raised `NameError` at `scanner.py:177` instead of returning a signal --
the shadow scanner could not produce a single signal, ever.

This test drives the REAL method with an RSI condition that is guaranteed to be
satisfied (a monotone uptrend pins RSI at 100, so `rsi > 40` holds
on every evaluation), so it reaches the `return ShadowSignal(...)` statement on
every run rather than depending on indicator luck.

Delete this test only when the shadow scanner is deliberately deleted.
"""

import pandas as pd

from quant_nanggroe.engine.shadow.extractor import ExtractedRule, ExtractedStrategy
from quant_nanggroe.engine.shadow.scanner import ShadowScanner


def _uptrend_ohlcv(n: int = 60) -> pd.DataFrame:
    """Strictly rising OHLCV, so RSI saturates at 100 on every run.

    A FLAT series is the wrong fixture here: `_calculate_rsi` returns None when
    there is no price change at all (it guards the zero-average case), and
    `_check_conditions` then fails closed with `return False`. A flat series
    therefore never reaches the code under test -- it proves nothing. A monotone
    rise gives RSI == 100 and ATR == 2.0 deterministically.
    """
    return pd.DataFrame(
        {
            "open": [100.0 + i for i in range(n)],
            "high": [101.0 + i for i in range(n)],
            "low": [99.0 + i for i in range(n)],
            "close": [100.5 + i for i in range(n)],
            "volume": [1000.0] * n,
        }
    )


def _rule() -> ExtractedRule:
    return ExtractedRule(
        rule_id="r1",
        human_text="buy when RSI is not oversold",
        entry_conditions={"rsi": {"operator": "gt", "value": 40}},
        exit_conditions={"stop_loss": {"value": 95.0}, "take_profit": {"value": 110.0}},
        direction="long",
    )


def test_a_matched_rule_returns_a_signal_instead_of_raising_nameerror():
    """A rule whose entry conditions are met must yield a signal, not NameError.

    This is the behaviour `scan_symbol` depends on: the loop appends whatever
    `_evaluate_rule` returns, so an exception here takes down the whole scan for
    that symbol.
    """
    scanner = ShadowScanner()

    signal = scanner._evaluate_rule("momentum_v1", _rule(), "EURUSD", _uptrend_ohlcv(), 100.0)

    assert signal is not None, "entry conditions were met but no signal was produced"
    assert signal.symbol == "EURUSD"
    assert signal.rule_id == "r1"
    assert signal.direction == "long"
    # Explicit exit values from the rule must be used verbatim.
    assert signal.stop_loss == 95.0
    assert signal.take_profit == 110.0


def test_the_signal_carries_the_strategy_id_that_was_requested():
    """The emitted signal must identify the strategy it was scanned for.

    `ShadowSignal.strategy_id` is not decorative: `get_signals_summary`
    (`scanner.py:327-337`) filters scan history by it, so a signal that cannot
    name its strategy is invisible to the summary API.
    """
    scanner = ShadowScanner()
    scanner.register_strategy(
        ExtractedStrategy(
            strategy_id="momentum_v1",
            source_text="buy when RSI is not oversold",
            source_hash="abc",
            extracted_at="2026-01-01T00:00:00",
            rules=[_rule()],
        )
    )

    result = scanner.scan_symbol("momentum_v1", "EURUSD", _uptrend_ohlcv(), 100.0)

    assert len(result.signals) == 1, f"expected 1 signal, got {len(result.signals)}"
    assert result.signals[0].strategy_id == "momentum_v1"
    assert result.strategy_id == "momentum_v1"
