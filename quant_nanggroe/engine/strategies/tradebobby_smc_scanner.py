"""
TradeBobby SMC Scanner — Smart Money Concepts Scanner
Berdasarkan TradeBobbyTerminal Pro_Trading_System_V5.pine

Mendeteksi SMC patterns:
  - Order Blocks (OB) — candlestick displacement-based
  - Fair Value Gaps (FVG) — 3-candle gap detection
  - Break of Structure (BOS) — HH/HL breakout
  - Change of Character (CHoCH) — trend reversal confirmation
  - Liquidity Sweeps — grab of buy-side/sell-side liquidity
  - Premium/Discount zones — market imbalance
  - Breaker Blocks — OB yang telah di-break
  - Inverse FVG (IFVG) — FVG yang telah di-close
  - Confluence Engine — kombinasikan pattern untuk signal scoring

Integrasi: tambahkan ke multi_pair_scanner atau panggil standalone
"""
import logging
import sys
from enum import Enum
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).parent.parent))
from quant_nanggroe.engine.strategies._df_signal_adapter import DFStrategyAdapter
from quant_nanggroe.engine.strategies.base import Strategy
from quant_nanggroe.engine.strategies.registry import StrategyRegistry
from quant_nanggroe.engine.strategies.risk_mixin import RiskMixin


class SMCPattern(Enum):
    OB = "order_block"
    FVG = "fair_value_gap"
    BOS = "break_of_structure"
    CHOCH = "change_of_character"
    LIQ_SWEEP = "liquidity_sweep"
    PREMIUM = "premium_zone"
    DISCOUNT = "discount_zone"
    BREAKER = "breaker_block"
    IFVG = "inverse_fvg"


class TradeBobbySMCPatterns:
    """
    TradeBobby SMC Pattern Detector.
    
    Menerjemahkan logic dari Pro_Trading_System_V5.pine ke Python.
    Mendeteksi SMC patterns pada OHLCV DataFrame.
    """
    
    def __init__(self, swing_lookback=5, fvg_min_pct=0.3, ob_displacement=1.5,
                 liq_tolerance=0.3, min_confluence=3):
        """
        Args:
            swing_lookback: Window untuk swing high/low detection
            fvg_min_pct: Minimum FVG size (% of price)
            ob_displacement: Displacement multiplier (x ATR)
            liq_tolerance: Equal high/low tolerance (%)
            min_confluence: Minimum confluence untuk signal valid
        """
        self.swing_lookback = swing_lookback
        self.fvg_min_pct = fvg_min_pct / 100.0  # convert to decimal
        self.ob_displacement = ob_displacement
        self.liq_tolerance = liq_tolerance / 100.0
        self.min_confluence = min_confluence
    
    def _calculate_atr(self, df, period=14):
        """Average True Range."""
        tr = pd.concat([
            df['high'] - df['low'],
            (df['high'] - df['close'].shift(1)).abs(),
            (df['low'] - df['close'].shift(1)).abs()
        ], axis=1).max(axis=1)
        return tr.rolling(period).mean()
    
    def swing_highs_lows(self, df):
        """
        Identifikasi swing highs dan swing lows.
        
        Swing High: bar dengan high tertinggi dalam lookback window
        Swing Low: bar dengan low terendah dalam lookback window
        
        Returns:
            df dengan kolom 'swing_high', 'swing_low', 'swing_type'
        """
        df = df.copy()
        half_lb = self.swing_lookback // 2
        n = len(df)

        # CAUSAL: the window ends AT bar i, never after it.
        #
        # This was `iloc[i-half_lb : i+half_lb+1]` -- a CENTERED window, i.e.
        # a hand-rolled `center=True`. A swing high at bar i was marked True
        # using up to `half_lb` bars AFTER i, which had not happened yet.
        # Measured: bar i's value changed when bars i+1 and i+2 arrived, a
        # 2-bar look-ahead horizon.
        #
        # A swing point is inherently confirmable only once the bars after it
        # have closed, so the honest arrangement is to mark the CONFIRMING bar,
        # exactly as `dhaher_system.detect_order_blocks` already does when it
        # writes to i+1. Backward window, confirmation attributed to the later
        # bar: same information, no knowledge of the future.
        window = half_lb + 1
        pivot_high = df['high'].shift(half_lb) == df['high'].rolling(window).max()
        pivot_low = df['low'].shift(half_lb) == df['low'].rolling(window).min()
        pivot_high.iloc[:half_lb] = False
        pivot_low.iloc[:half_lb] = False
        df['swing_high'] = pivot_high
        df['swing_low'] = pivot_low

        # Classify structure: HH/HL/LH/LL. Each swing compares with the
        # immediately preceding swing of its own kind; the first one is HH/HL.
        swing_type = np.full(n, '', dtype=object)
        high_arr = df['high'].to_numpy()
        low_arr = df['low'].to_numpy()
        positions = np.arange(n)

        for mask, positive, negative, prev_value in (
            (pivot_high.to_numpy(), 'HH', 'LH', high_arr),
            (pivot_low.to_numpy(), 'HL', 'LL', low_arr),
        ):
            events = positions[mask]
            if len(events) == 0:
                continue
            seen = pd.Series(positions, index=df.index)[mask]
            last = seen.reindex(df.index).ffill().to_numpy()
            prev = seen.shift(1).reindex(df.index).ffill().to_numpy()
            last_pos = last[events].astype(int)
            prev_pos = prev[events]
            label = np.full(len(events), positive, dtype=object)
            has_prev = ~np.isnan(prev_pos)
            label[has_prev] = np.where(
                prev_value[last_pos[has_prev]] > prev_value[prev_pos[has_prev].astype(int)],
                positive,
                negative,
            )
            swing_type[events] = label

        df['swing_type'] = swing_type
        return df
    
    def detect_order_blocks(self, df):
        """
        Deteksi Order Blocks (OB).
        
        Logic dari TradeBobby PINE:
        - Bullish OB: bearish candle diikuti bullish breakout dengan displacement > ATR * mult
        - Bearish OB: bullish candle diikuti bearish breakdown dengan displacement > ATR * mult
        
        Returns:
            df dengan kolom 'ob_signal', 'ob_top', 'ob_bottom', 'ob_strength'
        """
        df = df.copy()
        df['ob_signal'] = 0
        df['ob_top'] = np.nan
        df['ob_bottom'] = np.nan
        df['ob_strength'] = 0.0

        atr = self._calculate_atr(df)
        close, open_, high, low = df['close'], df['open'], df['high'], df['low']
        displacement = atr * self.ob_displacement
        next_close = close.shift(-1)

        # Signals are attributed to the confirming bar i+1, not the trigger
        # bar i. Stamping them on i would enter on the candle that needed the
        # NEXT bar to identify.
        bull = (
            (close < open_)
            & (next_close > high)
            & ((next_close - close) > displacement)
            & atr.notna()
        )
        bear = (
            (close > open_)
            & (next_close < low)
            & ((close - next_close) > displacement)
            & atr.notna()
        )
        bull_strength = (((next_close - close) / atr) / self.ob_displacement).clip(upper=3.0)
        bear_strength = (((close - next_close) / atr) / self.ob_displacement).clip(upper=3.0)

        ob_signal = pd.Series(0, index=df.index)
        ob_signal.loc[bull.shift(1, fill_value=False)] = 1
        ob_signal.loc[bear.shift(1, fill_value=False)] = -1
        strength = bull_strength.where(bull, bear_strength)
        df['ob_signal'] = ob_signal
        assigned = ob_signal != 0
        df.loc[assigned, 'ob_top'] = high.shift(1)[assigned]
        df.loc[assigned, 'ob_bottom'] = low.shift(1)[assigned]
        df.loc[assigned, 'ob_strength'] = strength.shift(1)[assigned]
        return df
    
    def detect_fvg(self, df):
        """
        Deteksi Fair Value Gaps (FVG).
        
        Logic dari TradeBobby PINE:
        - Bullish FVG: low[i] > high[i-2] (gap between candle 1 and 3)
        - Bearish FVG: high[i] < low[i-2]
        - Filter: gap size > fvg_min_pct * price
        
        Returns:
            df dengan kolom 'fvg_signal', 'fvg_top', 'fvg_bottom', 'fvg_size_pct'
        """
        df = df.copy()
        df['fvg_signal'] = 0
        df['fvg_top'] = np.nan
        df['fvg_bottom'] = np.nan
        df['fvg_size_pct'] = 0.0

        close, high, low = df['close'], df['high'], df['low']
        high_2 = high.shift(2)
        low_2 = low.shift(2)
        bull_gap = low - high_2
        bear_gap = low_2 - high
        bull_pct = bull_gap / close
        bear_pct = bear_gap / close
        bull = (low > high_2) & (bull_pct >= self.fvg_min_pct)
        bear = (high < low_2) & (bear_pct >= self.fvg_min_pct)

        df.loc[bull, 'fvg_signal'] = 1
        df.loc[bull, 'fvg_top'] = low[bull]
        df.loc[bull, 'fvg_bottom'] = high_2[bull]
        df.loc[bull, 'fvg_size_pct'] = bull_pct[bull] * 100
        df.loc[bear, 'fvg_signal'] = -1
        df.loc[bear, 'fvg_top'] = low_2[bear]
        df.loc[bear, 'fvg_bottom'] = high[bear]
        df.loc[bear, 'fvg_size_pct'] = bear_pct[bear] * 100
        return df
    
    def detect_bos_choch(self, df):
        """
        Deteksi Break of Structure (BOS) dan Change of Character (CHoCH).
        
        Logic:
        - BOS: Harga menembus swing high/low terakhir
        - CHoCH: Trend reversal — HH/HL → LH/LL atau sebaliknya
        
        Returns:
            df dengan kolom 'bos_signal', 'choch_signal', 'structure'
        """
        df = df.copy()
        n = len(df)
        swing_df = self.swing_highs_lows(df)
        swing_type = swing_df['swing_type'].to_numpy()
        positions = np.arange(n)
        eligible = positions >= self.swing_lookback

        def _track(kind: str) -> tuple[np.ndarray, np.ndarray]:
            """Last and previous event positions of ``kind``, aligned per bar."""
            mask = (swing_type == kind) & eligible
            events = pd.Series(positions, index=df.index)[mask]
            if events.empty:
                empty = np.full(n, np.nan)
                return empty, empty
            last = events.reindex(df.index).ffill().to_numpy()
            prev = events.shift(1).reindex(df.index).ffill().to_numpy()
            return last, prev

        last_hh, prev_hh = _track('HH')
        last_ll, prev_ll = _track('LL')

        high, low = df['high'].to_numpy(), df['low'].to_numpy()
        bos_signal = np.zeros(n, dtype=int)
        has_hh = ~np.isnan(last_hh)
        bh = has_hh.copy()
        bh[has_hh] = high[has_hh] > high[last_hh[has_hh].astype(int)]
        bos_signal[bh] = 1
        has_ll = ~np.isnan(last_ll)
        bl = has_ll.copy()
        bl[has_ll] = low[has_ll] < low[last_ll[has_ll].astype(int)]
        bos_signal[bl] = -1

        hh_type = np.full(n, '', dtype=object)
        ll_type = np.full(n, '', dtype=object)
        hh_type[has_hh] = swing_type[last_hh[has_hh].astype(int)]
        ll_type[has_ll] = swing_type[last_ll[has_ll].astype(int)]
        prev_hh_type = np.full(n, '', dtype=object)
        prev_ll_type = np.full(n, '', dtype=object)
        has_prev_hh = ~np.isnan(prev_hh)
        has_prev_ll = ~np.isnan(prev_ll)
        prev_hh_type[has_prev_hh] = swing_type[prev_hh[has_prev_hh].astype(int)]
        prev_ll_type[has_prev_ll] = swing_type[prev_ll[has_prev_ll].astype(int)]

        choch_signal = np.zeros(n, dtype=int)
        choch_signal[(hh_type == 'LH') & (prev_hh_type == 'HH')] = -1
        # Assigned second, matching the original two independent ``if`` blocks.
        choch_signal[(ll_type == 'HL') & (prev_ll_type == 'LL')] = 1

        df['bos_signal'] = bos_signal
        df['choch_signal'] = choch_signal

        # Structure trend
        ema20 = df['close'].ewm(span=20).mean()
        ema50 = df['close'].ewm(span=50).mean()
        df['structure'] = 'neutral'
        df.loc[ema20 > ema50, 'structure'] = 'uptrend'
        df.loc[ema20 < ema50, 'structure'] = 'downtrend'
        return df
    
    def detect_liquidity_sweeps(self, df):
        """
        Deteksi Liquidity Sweeps.
        
        Logic dari TradeBobby PINE:
        - Buy-side liquidity: harga menembus swing high terakhir lalu reversal
        - Sell-side liquidity: harga menembus swing low terakhir lalu reversal
        - Tolerance: level yang hampir sama (equal highs/lows)
        
        Returns:
            df dengan kolom 'liq_sweep', 'liq_type'
        """
        df = df.copy()
        n = len(df)
        window = self.swing_lookback * 2

        # PER-BAR, and trailing.
        #
        # This was `self.liq_tolerance * df['close'].mean()` computed ONCE
        # outside the loop: a whole-sample mean, so the threshold gating
        # bar i was set by every bar in the frame, including the ones
        # after i. My first attempt at fixing it sliced the tail
        # `[-swing_lookback*2:]`, which is causal only for the LAST bar --
        # for every earlier bar the tail still contained the future, so
        # the leak survived the edit. Taking the window that ends AT i is
        # the only version a live system could have computed.
        tolerance = self.liq_tolerance * df['close'].rolling(window).mean().shift(1)
        recent_high = df['high'].rolling(window).max().shift(1)
        recent_low = df['low'].rolling(window).min().shift(1)
        close, high, low = df['close'], df['high'], df['low']
        next_close = close.shift(-1)
        eligible = pd.Series(np.arange(n) < n - 3, index=df.index)

        # A sweep is break-then-revert, so the revert (bar i+1) is the
        # confirmation and gets the signal.
        grab_high = (
            eligible
            & (high > recent_high + tolerance)
            & (next_close < recent_high)
        )
        grab_low = (
            eligible
            & (low < recent_low - tolerance)
            & (next_close > recent_low)
        )

        liq_sweep = pd.Series(0, index=df.index)
        liq_type = pd.Series('', index=df.index, dtype=object)
        buy_side = grab_high.shift(1, fill_value=False)
        sell_side = grab_low.shift(1, fill_value=False)
        liq_sweep.loc[buy_side] = -1
        liq_type.loc[buy_side] = 'buy_side'
        # Assigned second, matching the original two independent ``if`` blocks.
        liq_sweep.loc[sell_side] = 1
        liq_type.loc[sell_side] = 'sell_side'
        df['liq_sweep'] = liq_sweep
        df['liq_type'] = liq_type
        return df
    
    def detect_premium_discount(self, df):
        """
        Deteksi Premium/Discount Zones.
        
        Logic dari TradeBobby PINE:
        - Premium zone: harga di atas midpoint swing range (70-100%)
        - Discount zone: harga di bawah midpoint swing range (0-30%)
        - Entry ideal di discount untuk buy, premium untuk sell
        
        Returns:
            df dengan kolom 'zone' (0=neutral, 1=discount, -1=premium),
            'zone_pct' (0-100% dalam range)
        """
        df = df.copy()
        n = len(df)
        pd_lookback = max(self.swing_lookback * 10, 50)
        swing_high = df['high'].rolling(pd_lookback).max().shift(1)
        swing_low = df['low'].rolling(pd_lookback).min().shift(1)
        spread = swing_high - swing_low
        zone_pct = (df['close'] - swing_low) / spread * 100
        eligible = pd.Series(np.arange(n) >= pd_lookback, index=df.index) & (spread > 0)

        df['zone'] = 0
        df['zone_pct'] = 50.0
        df.loc[eligible, 'zone_pct'] = zone_pct[eligible]
        df.loc[eligible & (zone_pct <= 30), 'zone'] = 1
        df.loc[eligible & (zone_pct >= 70), 'zone'] = -1
        return df
    
    def detect_all_patterns(self, df):
        """
        Jalankan semua detector pattern SMC.
        
        Returns:
            df dengan semua kolom pattern SMC
        """
        df = df.copy()
        
        # Run detectors
        swing_df = self.swing_highs_lows(df)
        ob_df = self.detect_order_blocks(df)
        fvg_df = self.detect_fvg(df)
        bos_df = self.detect_bos_choch(df)
        liq_df = self.detect_liquidity_sweeps(df)
        pd_df = self.detect_premium_discount(df)
        
        # Merge results
        df['swing_high'] = swing_df['swing_high']
        df['swing_low'] = swing_df['swing_low']
        df['swing_type'] = swing_df['swing_type']
        df['ob_signal'] = ob_df['ob_signal']
        df['ob_top'] = ob_df['ob_top']
        df['ob_bottom'] = ob_df['ob_bottom']
        df['ob_strength'] = ob_df['ob_strength']
        df['fvg_signal'] = fvg_df['fvg_signal']
        df['fvg_top'] = fvg_df['fvg_top']
        df['fvg_bottom'] = fvg_df['fvg_bottom']
        df['fvg_size_pct'] = fvg_df['fvg_size_pct']
        df['bos_signal'] = bos_df['bos_signal']
        df['choch_signal'] = bos_df['choch_signal']
        df['structure'] = bos_df['structure']
        df['liq_sweep'] = liq_df['liq_sweep']
        df['liq_type'] = liq_df['liq_type']
        df['zone'] = pd_df['zone']
        df['zone_pct'] = pd_df['zone_pct']
        
        return df
    
    def confluence_score(self, df):
        """
        Confluence Engine — hitung confluence score untuk entry signal.
        
        Skor berdasarkan jumlah pattern yang setuju:
        - Bullish: OB+1, FVG+1, BOS+1, CHoCH+1, liq_sweep+1, zone=discount
        - Bearish: OB-1, FVG-1, BOS-1, CHoCH-1, liq_sweep-1, zone=premium
        
        Returns:
            df dengan kolom 'confluence_bull', 'confluence_bear', 'confluence_signal'
        """
        df = df.copy()
        ob = df['ob_signal']
        fvg = df['fvg_signal']
        bos = df['bos_signal']
        choch = df['choch_signal']
        liq = df['liq_sweep']
        zone = df['zone']
        strong_ob = df['ob_strength'] > 1.0

        bull_score = (
            ((ob == 1) & strong_ob).astype(int)
            + (fvg == 1).astype(int)
            + (bos == 1).astype(int)
            + (choch == 1).astype(int)
            + (liq == 1).astype(int)
            + (zone == 1).astype(int)
        )
        bear_score = (
            ((ob == -1) & strong_ob).astype(int)
            + (fvg == -1).astype(int)
            + (bos == -1).astype(int)
            + (choch == -1).astype(int)
            + (liq == -1).astype(int)
            + (zone == -1).astype(int)
        )
        signal = pd.Series(0, index=df.index)
        signal[(bull_score >= self.min_confluence) & (bull_score > bear_score)] = 1
        signal[(bear_score >= self.min_confluence) & (bear_score > bull_score)] = -1
        df['confluence_bull'] = bull_score
        df['confluence_bear'] = bear_score
        df['confluence_signal'] = signal
        return df
    
    def generate_signals(self, df):
        """
        Full SMC signal generation pipeline.
        
        Returns:
            df dengan kolom 'entry' (1=buy, -1=sell, 0=hold)
        """
        df = self.detect_all_patterns(df)
        df = self.confluence_score(df)
        df['entry'] = df['confluence_signal']
        return df


@StrategyRegistry.register
class TradeBobbySMCStrategy(DFStrategyAdapter, Strategy):
    """
    TradeBobby SMC Strategy — Smart Money Concepts Scanner terintegrasi.
    
    Menggunakan TradeBobbyTerminal SMC pattern detection engine:
      - Order Blocks, FVG, BOS/CHoCH, Liquidity Sweeps
      - Confluence scoring (min 3 patterns for entry)
      - Premium/Discount zone awareness
    
    Parameters match Pro_Trading_System_V5.pine config.
    """
    name = "tradebobby_smc"
    description = "TradeBobby SMC: Smart Money Concepts scanner dengan confluence engine"
    
    def __init__(self, parameters=None, swing_lookback=5, min_confluence=3, 
                 fvg_min_pct=0.3, ob_displacement=1.5,
                 liq_tolerance=0.3, **kw):
        super().__init__(parameters=None, swing_lookback=swing_lookback, 
                        min_confluence=min_confluence,
                        fvg_min_pct=fvg_min_pct,
                        ob_displacement=ob_displacement,
                        liq_tolerance=liq_tolerance,
                        **kw)
        self._scanner = TradeBobbySMCPatterns(
            swing_lookback=swing_lookback,
            min_confluence=min_confluence,
            fvg_min_pct=fvg_min_pct,
            ob_displacement=ob_displacement,
            liq_tolerance=liq_tolerance
        )
    
    def generate_signals(self, df):
        return self._scanner.generate_signals(df)

    def check_take_profit(self, entry_price: float, current_price: float, side: str = "LONG") -> bool:
        """Check if take profit target is reached."""
        if side == "LONG":
            return current_price >= entry_price * (1 + self.take_profit_pct / 100)
        return current_price <= entry_price * (1 - self.take_profit_pct / 100)

    def check_stop_loss(self, entry_price: float, current_price: float, side: str = "LONG") -> bool:
        """Check if stop loss is triggered."""
        if side == "LONG":
            return current_price <= entry_price * (1 - self.stop_loss_pct / 100)
        return current_price >= entry_price * (1 + self.stop_loss_pct / 100)

    def calculate_exit_price(self, entry_price: float, side: str = "LONG", 
                              target: str = "take_profit") -> float:
        """Calculate exit price based on strategy type."""
        pct = self.take_profit_pct if target == "take_profit" else self.stop_loss_pct
        if side == "LONG":
            return entry_price * (1 + pct / 100) if target == "take_profit" else entry_price * (1 - pct / 100)
        return entry_price * (1 - pct / 100) if target == "take_profit" else entry_price * (1 + pct / 100)

    def trailing_stop_update(self, entry_price: float, current_price: float, 
                              trailing_pct: float = 1.0) -> float:
        """Update trailing stop price."""
        if current_price > entry_price:
            return current_price * (1 - trailing_pct / 100)
        return entry_price * (1 - trailing_pct / 100)

    def dynamic_position_exit(self, position: dict, market_volatility: float) -> str:
        """Determine exit decision based on market conditions."""
        if market_volatility > self.max_volatility:
            return "EXIT_IMMEDIATE"
        if position.get("pnl_pct", 0) > self.take_profit_pct:
            return "EXIT_TAKE_PROFIT"
        if position.get("pnl_pct", 0) < -self.stop_loss_pct:
            return "EXIT_STOP_LOSS"
        return "HOLD"



# ─── Quick test ────────────────────────────────────────────────────────────────
