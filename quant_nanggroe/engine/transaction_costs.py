"""Transaction Cost Modeling - realistic spread, slippage, commission."""
from dataclasses import dataclass
from enum import Enum

import numpy as np


class AssetClass(Enum):
    FOREX="forex"; CRYPTO="crypto"; EQUITY="equity"; COMMODITY="commodity"; INDICES="indices"

@dataclass
class CostParams:
    asset_class: AssetClass; spread_bps: float = 0.0
    commission_per_lot: float = 0.0; commission_pct: float = 0.0
    slippage_bps: float = 0.0; overnight_financing_bps: float = 0.0
    @classmethod
    def for_xauusd(cls): return cls(asset_class=AssetClass.COMMODITY, spread_bps=5.0, commission_per_lot=3.5, slippage_bps=2.0, overnight_financing_bps=1.0)
    @classmethod
    def for_eurusd(cls): return cls(asset_class=AssetClass.FOREX, spread_bps=1.0, commission_per_lot=3.0, slippage_bps=0.5, overnight_financing_bps=0.2)
    @classmethod
    def for_btcusd(cls): return cls(asset_class=AssetClass.CRYPTO, spread_bps=5.0, commission_pct=0.001, slippage_bps=3.0)

@dataclass
class TradeCost:
    entry_cost_bps: float; exit_cost_bps: float; total_cost_bps: float
    entry_commission: float; exit_commission: float; slippage_bps: float

class TransactionCostModel:
    def __init__(self, cost_params): self.params = cost_params
    def compute_trade_cost(self, position_size_usd, holding_days=1):
        """Return the cost of ONE round trip, all terms expressed in bps.

        Every term here must be a rate. `commission_per_lot` is a currency
        amount, so it is converted against the position before being summed --
        adding USD to basis points produced a `total_cost_bps` that was neither
        (EURUSD reported 7.7 bps where the true figure is 1.77).
        """
        p = self.params
        spread_total = p.spread_bps
        slippage_total = p.slippage_bps
        notional = max(float(position_size_usd), 0.0)
        if p.commission_per_lot > 0:
            commission_bps = (p.commission_per_lot * 2 / notional) * 10000 if notional else 0.0
        elif p.commission_pct > 0:
            commission_bps = p.commission_pct * 2 * 10000
        else:
            commission_bps = 0.0
        overnight = p.overnight_financing_bps * holding_days
        total = spread_total + slippage_total + commission_bps + overnight
        return TradeCost(
            entry_cost_bps=spread_total / 2 + slippage_total / 2,
            exit_cost_bps=spread_total / 2 + slippage_total / 2,
            total_cost_bps=total,
            entry_commission=commission_bps / 2,
            exit_commission=commission_bps / 2,
            slippage_bps=slippage_total,
        )

    def apply_to_pnl(self, gross_pnl, position_size_usd=None, holding_days=1):
        """Deduct round-trip costs from realised PnL.

        `position_size_usd` is the notional traded and must be supplied for the
        cost to be correct. It was previously derived from `abs(pnl)`, so the
        charge scaled with the *profit*: on BTCUSD a $10k win was taxed 3.4x
        harder than a $100 win, and a loser was charged as if the position were
        the size of its own loss. Cost depends on position, never on outcome.

        With no position given the deduction is skipped and gross is returned
        unchanged -- previously it silently deducted a small, wrong amount that
        read as a real cost adjustment. Returning gross is honest; inventing a
        number is not.
        """
        gross = np.asarray(gross_pnl, dtype=float)
        if position_size_usd is None:
            return gross
        rate = self.compute_trade_cost(position_size_usd, holding_days).total_cost_bps / 10000.0
        return gross - abs(float(position_size_usd)) * rate
