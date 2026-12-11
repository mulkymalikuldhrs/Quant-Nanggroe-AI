"""QNA Risk Engine — Dynamic correlation, volatility, position sizing, and guardrails.

Margin failure suspension (E10):
    MarginRejection, SuspensionRegistry, get_suspension_registry, check_strategy_admission
"""

from quant_nanggroe.engine.risk.causal_engine import (
    CausalResult,
    GrangerResult,
    causal_engine_check,
    check_strategy_causality,
    estimate_ate_causal_forest,
    estimate_ate_iv,
    granger_causality,
)
from quant_nanggroe.engine.risk.dcc_garch import DCCGARCH, compute_dcc_corr, garch_vol_forecast
from quant_nanggroe.engine.risk.expected_returns import (
    capm_expected_return,
    ewma_return,
    ewma_weights,
    expected_returns_estimator,
    mean_historical_return,
)
from quant_nanggroe.engine.risk.experiment_feedback import (
    Decision,
    ExperimentFeedback,
    create_feedback,
)
from quant_nanggroe.engine.risk.live_mode_guard import LiveModeGuard, LiveModeStatus, get_live_mode_guard
from quant_nanggroe.engine.risk.manager import RiskManager
from quant_nanggroe.engine.risk.margin_suspend import (
    MarginRejection,
    SuspensionRegistry,
    check_strategy_admission,
    get_suspension_registry,
)
from quant_nanggroe.engine.risk.objective_functions import (
    ObjectiveResult,
    composite_objective,
    l2_regularization,
    make_l2_objective,
    make_sharpe_objective,
    make_tc_objective,
    make_variance_objective,
    negative_sharpe_ratio,
    portfolio_variance,
    transaction_cost_penalty,
)
from quant_nanggroe.engine.risk.orderflow_monitor import (
    OrderFlowMetrics,
    OrderFlowMonitor,
    OrderFlowSignal,
    monitor_order_flow,
)
from quant_nanggroe.engine.risk.profile_mapper import (
    PROFILE_CONFIGS,
    TradingProfileConfig,
    get_max_hold_hours,
    get_profile_config,
    get_profile_for_timeframe,
    get_risk_per_trade,
    get_sl_tp_from_profile,
    validate_profile_config,
)
from quant_nanggroe.engine.risk.quick_veto import quick_veto, quick_veto_dict
from quant_nanggroe.engine.risk.result_wrapper import (
    Result,
    aggregate_risk,
    aggregate_var_contributions,
    combine_results,
)
from quant_nanggroe.engine.risk.risk_models import (
    cov_estimator,
    ledoit_wolf_shrinkage,
    psd_repair_eigenclip,
    sample_covariance,
)
from quant_nanggroe.engine.risk.vix_gate import fetch_vix_from_provider, get_vix_regime, vix_gate, vix_gate_dict

__all__ = [
    "DCCGARCH", "compute_dcc_corr", "garch_vol_forecast",
    "RiskManager",
    "LiveModeGuard", "LiveModeStatus", "get_live_mode_guard",
    "quick_veto", "quick_veto_dict",
    "get_profile_config", "get_sl_tp_from_profile", "get_risk_per_trade",
    "get_max_hold_hours", "get_profile_for_timeframe", "validate_profile_config",
    "TradingProfileConfig", "PROFILE_CONFIGS",
    "get_vix_regime", "vix_gate", "vix_gate_dict", "fetch_vix_from_provider",
    "OrderFlowMonitor", "OrderFlowMetrics", "OrderFlowSignal", "monitor_order_flow",
    "granger_causality", "estimate_ate_iv", "estimate_ate_causal_forest",
    "check_strategy_causality", "causal_engine_check",
    "CausalResult", "GrangerResult",
    "FinancePyPricingError", "FinancePyGreeksError",
    # New Wave D modules
    "sample_covariance", "ledoit_wolf_shrinkage", "psd_repair_eigenclip", "cov_estimator",
    "mean_historical_return", "ewma_return", "ewma_weights", "capm_expected_return", "expected_returns_estimator",
    "portfolio_variance", "negative_sharpe_ratio", "l2_regularization", "transaction_cost_penalty",
    "composite_objective", "make_variance_objective", "make_sharpe_objective", "make_l2_objective", "make_tc_objective",
    "ObjectiveResult",
    "Result", "aggregate_risk", "aggregate_var_contributions", "combine_results",
    "Decision", "ExperimentFeedback", "create_feedback",
]


class FinancePyPricingError(Exception):
    """Raised when the FinancePy pricing adapter cannot proceed."""


class FinancePyGreeksError(Exception):
    """Raised when the FinancePy greeks adapter cannot proceed."""