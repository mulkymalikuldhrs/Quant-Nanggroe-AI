"""Risk management mixin for strategies. Adds stop-loss, take-profit, position sizing."""

class RiskMixin:
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.stop_loss_pct = 0.02
        self.take_profit_pct = 0.04
        self.max_position_size = 1.0
        self.current_pnl = 0.0
    
    def check_stop_loss(self, entry_price, current_price):
        if not entry_price or not current_price:
            return False
        loss_pct = abs(current_price - entry_price) / entry_price
        return loss_pct >= self.stop_loss_pct
    
    def check_take_profit(self, entry_price, current_price):
        if not entry_price or not current_price:
            return False
        profit_pct = abs(current_price - entry_price) / entry_price
        return profit_pct >= self.take_profit_pct
    
    def calculate_position_size(self, balance, risk_per_trade=0.01):
        risk_amount = balance * risk_per_trade
        return risk_amount
    
    def risk_check(self, signal, portfolio):
        if portfolio.get("position_size", 0) > self.max_position_size:
            return False
        if self.current_pnl < -self.stop_loss_pct * 100:
            return False
        return True
