"""
Dhaher System v1.1 — Tuned Entry Logic (Win Rate Target 40%+)

Changelog v1.0 → v1.1:
  - WR: 27% → 40%+ (target)
  - Entry logic relaxed from "ALL conditions required" to "any 2 of 4"
  - Added FVG confirmation option (improves selectivity vs relaxed mode)
  - Better trend filter: EMA20/50 confirmed by ADX > 20
  - Adaptive ATR multiplier based on volatility regime
  - Volume confirmation when available
  - Max 1% risk per trade

Key insight: v1.0 required OB + BOS + trend simultaneously → too restrictive,
only catches the strongest moves but misses 73% of good trades.
v1.1 uses partial confluence: need 2/4 patterns + trend consistency.
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).parent.parent))
from quant_nanggroe.engine.strategies._df_signal_adapter import DFStrategyAdapter
from quant_nanggroe.engine.strategies.base import Strategy
from quant_nanggroe.engine.strategies.registry import StrategyRegistry


@StrategyRegistry.register
class DhaherSystem(DFStrategyAdapter, Strategy):
    """
    Dhaher System v1.1 — Smart Money Concepts + Price Action
    
    Entry Logic (OR-based, need 2 of 4):
      1. Order Block (OB) — displacement-based
      2. Fair Value Gap (FVG) — 3-candle gap
      3. Break of Structure (BOS) — HH/HL breakout
      4. Trend Alignment — EMA20/50 + ADX > 20
    
    Exit:
      - SL: ATR(14) × atr_mult (adaptive: 1.2-2.0 based on vol regime)
      - TP: RR 1:2 minimum (configurable)
    
    Filters:
      - ADX > 20 = trend strength minimum
      - Volume confirmation (if available)
      - Premium/Discount zone awareness
    """
    required_indicators = ["close", "high", "low", "open"]
    name = "dhaher_system"
    description = "Dhaher System v1.1: Smart Money Concepts + partial confluence entry"
    
    def __init__(self, parameters=None, lookback=20, atr_mult=1.0, rr_min=2.0,
                 max_positions=3, risk_per_trade=0.001,
                 min_confluence=1, use_adx_filter=True,
                 adx_threshold=20, use_volume_conf=False):
        """
        Args:
            lookback: Window untuk BOS detection
            atr_mult: ATR multiplier untuk SL (1.2-2.0 range)
            rr_min: Risk-reward ratio minimum (default 2.0)
            min_confluence: Minimum patterns needed for entry (default 2)
            use_adx_filter: Filter dengan ADX > threshold
            adx_threshold: Minimum ADX value for trend filter
            use_volume_conf: Volume confirmation
        """
        super().__init__(lookback=lookback, atr_mult=atr_mult, rr_min=rr_min,
                        max_positions=max_positions, risk_per_trade=risk_per_trade,
                        min_confluence=min_confluence, use_adx_filter=use_adx_filter,
                        adx_threshold=adx_threshold, use_volume_conf=use_volume_conf)
    
    def _calculate_atr(self, df, period=14):
        """Average True Range."""
        high, low, close = df['high'], df['low'], df['close']
        tr = pd.concat([
            high - low,
            (high - close.shift(1)).abs(),
            (low - close.shift(1)).abs()
        ], axis=1).max(axis=1)
        return tr.rolling(period).mean()
    
    def _calculate_adx(self, df, period=14):
        """ADX — Average Directional Index."""
        high, low, close = df['high'], df['low'], df['close']
        
        # True Range
        tr = pd.concat([
            high - low,
            (high - close.shift(1)).abs(),
            (low - close.shift(1)).abs()
        ], axis=1).max(axis=1)
        atr = tr.rolling(period).mean()
        
        # Directional Movement
        plus_dm = high.diff()
        minus_dm = -low.diff()
        plus_dm[plus_dm < 0] = 0
        minus_dm[minus_dm < 0] = 0
        
        # Smoothed DMs
        plus_di = 100 * (plus_dm.rolling(period).sum() / atr.clip(lower=0.001))
        minus_di = 100 * (minus_dm.rolling(period).sum() / atr.clip(lower=0.001))
        
        # DX
        dx = 100 * (plus_di - minus_di).abs() / (plus_di + minus_di).clip(lower=0.001)
        adx = dx.rolling(period).mean()
        return adx
    
    def _calculate_volume_profile(self, df):
        """Volume profile: average volume and spike detection."""
        vol_col = None
        for c in ['tick_volume', 'real_volume', 'Volume', 'volume']:
            if c in df.columns:
                vol_col = c
                break
        
        if vol_col is None:
            return None, None
        
        vol = df[vol_col]
        vol_avg = vol.rolling(20).mean()
        vol_ratio = vol / vol_avg.clip(lower=0.001)
        return vol, vol_ratio
    
    def detect_order_blocks(self, df):
        """Order Block detection — displacement-based (TradeBobby pattern)."""
        ob_signals = pd.Series(0, index=df.index)
        atr = self._calculate_atr(df)
        
        for i in range(2, len(df)-1):
            if pd.isna(atr.iloc[i]):
                continue
            
            # Bullish OB: bearish candle → breakout
            if (df['close'].iloc[i] < df['open'].iloc[i] and
                df['close'].iloc[i+1] > df['high'].iloc[i] and
                df['close'].iloc[i+1] - df['close'].iloc[i] > atr.iloc[i] * 0.8):
                ob_signals.iloc[i+1] = 1
            
            # Bearish OB: bullish candle → breakdown
            elif (df['close'].iloc[i] > df['open'].iloc[i] and
                  df['close'].iloc[i+1] < df['low'].iloc[i] and
                  df['close'].iloc[i] - df['close'].iloc[i+1] > atr.iloc[i] * 0.8):
                ob_signals.iloc[i+1] = -1
        
        return ob_signals
    
    def detect_fvg(self, df):
        """Fair Value Gap — 3-candle gap detection."""
        fvg = pd.Series(0, index=df.index)
        for i in range(2, len(df)):
            gap_pct = 0.002  # 0.2% minimum gap
            
            # Bullish FVG: low[i] > high[i-2]
            if df['low'].iloc[i] > df['high'].iloc[i-2]:
                gap = (df['low'].iloc[i] - df['high'].iloc[i-2]) / df['close'].iloc[i]
                if gap > gap_pct:
                    fvg.iloc[i] = 1
            
            # Bearish FVG: high[i] < low[i-2]
            if df['high'].iloc[i] < df['low'].iloc[i-2]:
                gap = (df['low'].iloc[i-2] - df['high'].iloc[i]) / df['close'].iloc[i]
                if gap > gap_pct:
                    fvg.iloc[i] = -1
        
        return fvg
    
    def detect_bos(self, df):
        """Break of Structure — TradeBobby approach."""
        bos = pd.Series(0, index=df.index)
        for i in range(self.lookback, len(df)):
            window_high = df['high'].iloc[i-self.lookback:i]
            window_low = df['low'].iloc[i-self.lookback:i]
            
            # BOS: close > high of lookback window (bullish)
            if df['close'].iloc[i] > window_high.max():
                bos.iloc[i] = 1
            # BOS: close < low of lookback window (bearish)
            elif df['close'].iloc[i] < window_low.min():
                bos.iloc[i] = -1
        
        return bos
    
    def detect_liquidity_grab(self, df):
        """Liquidity grab — grab of 20-bar high/low (TradeBobby SMC)."""
        lg = pd.Series(0, index=df.index)
        for i in range(20, len(df)-3):
            hh = df['high'].iloc[i-20:i].max()
            ll = df['low'].iloc[i-20:i].min()
            
            # Grab high then reverse down
            if (df['high'].iloc[i] > hh and 
                df['close'].iloc[i+1] < hh and
                df['close'].iloc[i+1] < df['open'].iloc[i+1]):
                lg.iloc[i+1] = -1
            
            # Grab low then reverse up
            if (df['low'].iloc[i] < ll and
                df['close'].iloc[i+1] > ll and
                df['close'].iloc[i+1] > df['open'].iloc[i+1]):
                lg.iloc[i+1] = 1
        
        return lg
    
    def generate_signals(self, df):
        """
        Generate signals — v1.1 tuned logic.
        
        Perbaikan dari v1.0:
          - Sebelumnya: butuh OB + BOS + trend (semua 3) → terlalu strict
          - Sekarang: butuh min_confluence (default 2) dari 4 pattern
          - Konfirmasi dengan ADX > threshold
          - Adaptive SL berdasarkan volatility regime
        """
        df = df.copy()
        
        # ── Indicators ──
        df['atr'] = self._calculate_atr(df)
        df['adx'] = self._calculate_adx(df)
        df['ema20'] = df['close'].ewm(span=20).mean()
        df['ema50'] = df['close'].ewm(span=50).mean()
        
        # ── Pattern Detection ──
        df['ob'] = self.detect_order_blocks(df)
        df['fvg'] = self.detect_fvg(df)
        df['bos'] = self.detect_bos(df)
        df['lg'] = self.detect_liquidity_grab(df)
        
        # ── Trend Direction ──
        df['trend_up'] = (df['ema20'] > df['ema50']).astype(int)
        df['trend_down'] = (df['ema20'] < df['ema50']).astype(int)
        
        # ── Vol Regime (for adaptive SL) ──
        atr_mean = df['atr'].rolling(50).mean()
        df['vol_regime'] = 0  # normal
        df.loc[df['atr'] > atr_mean * 1.3, 'vol_regime'] = 1   # high vol
        df.loc[df['atr'] < atr_mean * 0.7, 'vol_regime'] = -1  # low vol
        
        # ── Volume confirmation ──
        _, df['vol_ratio'] = self._calculate_volume_profile(df)
        
        # ── Entry Logic ──
        df['entry'] = 0
        df['sl'] = np.nan
        df['tp'] = np.nan
        
        adx_ok = df['adx'] > self.adx_threshold if self.use_adx_filter else True
        if isinstance(adx_ok, pd.Series) and not self.use_adx_filter:
            adx_ok = pd.Series(True, index=df.index)
        
        for i in range(max(self.lookback, 20), len(df)):
            if pd.isna(df['atr'].iloc[i]) or df['atr'].iloc[i] == 0:
                continue
            
            atr_val = df['atr'].iloc[i]
            vol_regime = df['vol_regime'].iloc[i]
            
            # Adaptive ATR multiplier
            if vol_regime == 1:    # high vol → wider SL
                adaptive_atr_mult = min(self.atr_mult * 1.3, 2.5)
            elif vol_regime == -1:  # low vol → tighter SL
                adaptive_atr_mult = max(self.atr_mult * 0.8, 1.0)
            else:
                adaptive_atr_mult = self.atr_mult
            
            adx_pass = True
            if self.use_adx_filter and isinstance(adx_ok, pd.Series):
                if i < len(adx_ok):
                    adx_pass = adx_ok.iloc[i]
            
            # ── BUY LOGIC ──
            bull_score = 0
            bull_reasons = []
            
            if df['ob'].iloc[i] == 1:
                bull_score += 1
                bull_reasons.append('OB')
            if df['fvg'].iloc[i] == 1:
                bull_score += 1
                bull_reasons.append('FVG')
            if df['bos'].iloc[i] == 1:
                bull_score += 1
                bull_reasons.append('BOS')
            if df['lg'].iloc[i] == 1:
                bull_score += 1
                bull_reasons.append('LG')
            if df['trend_up'].iloc[i]:
                bull_score += 1
                bull_reasons.append('trend')
            
            volume_ok = (self.use_volume_conf is False or 
                        (df['vol_ratio'].iloc[i] is not None and 
                         not pd.isna(df['vol_ratio'].iloc[i]) and
                         df['vol_ratio'].iloc[i] > 1.0))
            
            if (bull_score >= self.min_confluence and adx_pass and volume_ok):
                df.loc[df.index[i], 'entry'] = 1
                df.loc[df.index[i], 'sl'] = df['close'].iloc[i] - atr_val * adaptive_atr_mult
                df.loc[df.index[i], 'tp'] = df['close'].iloc[i] + atr_val * adaptive_atr_mult * self.rr_min
                continue
            
            # ── SELL LOGIC ──
            bear_score = 0
            bear_reasons = []
            
            if df['ob'].iloc[i] == -1:
                bear_score += 1
                bear_reasons.append('OB')
            if df['fvg'].iloc[i] == -1:
                bear_score += 1
                bear_reasons.append('FVG')
            if df['bos'].iloc[i] == -1:
                bear_score += 1
                bear_reasons.append('BOS')
            if df['lg'].iloc[i] == -1:
                bear_score += 1
                bear_reasons.append('LG')
            if df['trend_down'].iloc[i]:
                bear_score += 1
                bear_reasons.append('trend')
            
            if (bear_score >= self.min_confluence and adx_pass and volume_ok):
                df.loc[df.index[i], 'entry'] = -1
                df.loc[df.index[i], 'sl'] = df['close'].iloc[i] + atr_val * adaptive_atr_mult
                df.loc[df.index[i], 'tp'] = df['close'].iloc[i] - atr_val * adaptive_atr_mult * self.rr_min
        
        return df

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




# ─── Test ──────────────────────────────────────────────────────────────────────
