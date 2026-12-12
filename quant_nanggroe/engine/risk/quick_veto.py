"""Quick Veto — 5 fast pre-checks before full risk evaluation.

Fail-closed: any veto returns True to block trade.
"""
from __future__ import annotations

from quant_nanggroe.engine.risk.constants import (
    MAX_DAILY_LOSS,
    MAX_DRAWDOWN_PCT,
    MAX_RISK_PER_TRADE,
    MAX_WEEKLY_LOSS,
)


def quick_veto(
    symbol: str,
    direction: str,
    volume: float,
    price: float,
    account_equity: float,
    daily_pnl_pct: float,
    weekly_pnl_pct: float,
    current_drawdown_pct: float,
    open_positions_count: int,
    max_open_positions: int = 5,
) -> tuple[bool, str]:
    """Run 5 fast veto checks.

    Returns:
        (vetoed, reason) — vetoed=True means BLOCK trade
    """
    # 1. Daily loss limit
    if daily_pnl_pct <= -MAX_DAILY_LOSS:
        return True, f"Daily loss limit hit: {daily_pnl_pct:.2%} <= -{MAX_DAILY_LOSS:.2%}"

    # 2. Weekly loss limit
    if weekly_pnl_pct <= -MAX_WEEKLY_LOSS:
        return True, f"Weekly loss limit hit: {weekly_pnl_pct:.2%} <= -{MAX_WEEKLY_LOSS:.2%}"

    # 3. Max drawdown
    if current_drawdown_pct >= MAX_DRAWDOWN_PCT:
        return True, f"Max drawdown hit: {current_drawdown_pct:.2%} >= {MAX_DRAWDOWN_PCT:.2%}"

    # 4. Max concurrent open positions. This check has no daily-trade count
    # input; naming it "daily trades" misstated the guard and the reason.
    if open_positions_count >= max_open_positions:
        return True, f"Max open positions: {open_positions_count} >= {max_open_positions}"

    # 5. Risk per trade (position sizing check)
    notional = volume * price
    risk_amount = notional * 0.01  # approximate 1% move
    risk_pct = risk_amount / account_equity if account_equity > 0 else 1.0
    if risk_pct > MAX_RISK_PER_TRADE:
        return True, f"Risk per trade exceeded: {risk_pct:.2%} > {MAX_RISK_PER_TRADE:.2%}"

    return False, "OK"


def quick_veto_dict(data: dict) -> tuple[bool, str]:
    """Dict-based interface for external callers."""
    return quick_veto(
        symbol=data.get("symbol", ""),
        direction=data.get("direction", ""),
        volume=data.get("volume", 0.0),
        price=data.get("price", 0.0),
        account_equity=data.get("account_equity", 0.0),
        daily_pnl_pct=data.get("daily_pnl_pct", 0.0),
        weekly_pnl_pct=data.get("weekly_pnl_pct", 0.0),
        current_drawdown_pct=data.get("current_drawdown_pct", 0.0),
        open_positions_count=data.get("open_positions_count", 0),
        max_open_positions=data.get("max_open_positions", 5),
    )