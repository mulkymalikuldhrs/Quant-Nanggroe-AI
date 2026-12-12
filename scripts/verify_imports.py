"""Verify all 50 migrated strategy files import correctly (env-isolated)."""
import os
import sys
from pathlib import Path

# Add project root + optional extra deps to path. The extra deps location is
# host-specific; callers that need it set QNA_EXTRA_DEPS rather than pinning a
# path that only exists on the author's machine.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
_extra_deps = os.environ.get("QNA_EXTRA_DEPS")
if _extra_deps:
    sys.path.insert(0, _extra_deps)

# Remove Hermes venv from path (broken native wheels)
sys.path = [p for p in sys.path if "hermes-agent" not in p and "hermes" not in p]

import importlib

strategy_names = [
    "adaptive_moving_average", "adx_strategy", "aroon_strategy", "atr_breakout",
    "bayesian_ridge", "bollinger_squeeze", "camarilla_pivot", "carry_trade",
    "cci_strategy", "choppiness_index", "commodity_trend", "cot_strategy",
    "crypto_funding", "crypto_specific", "dark_cloud", "dark_pool_flow",
    "dema_strategy", "dmi_strategy", "doji_pattern", "dxy_momentum",
    "elder_ray", "elder_triple_screen", "em_carry", "engulfing_pattern",
    "entropy_strategy", "evening_star", "ewma_vol", "fibonacci_arc",
    "fibonacci_extension", "fibonacci_fan", "fibonacci_retracement",
    "fibonacci_time", "fundamental_strategy", "garch_vol", "gold_inflation",
    "half_life_mean_reversion", "hammer_pattern", "harami_pattern",
    "hull_ma", "hurst_exponent", "ichimoku_cloud", "ict_strategy",
    "inverted_hammer", "kalman_filter", "kaufman_ama", "kelly_optimal",
    "keltner_squeeze", "kmeans_regime", "linear_regression_channel", "macro_fx",
]

ok, fail = [], []
for s in strategy_names:
    try:
        mod = importlib.import_module(f"quant_nanggroe.engine.strategies.{s}")
        classes = [n for n in dir(mod) if n.endswith("Strategy")]
        ok.append((s, classes))
        print(f"  OK  {s}: {classes}")
    except Exception as e:
        fail.append((s, str(e)))
        print(f"  FAIL {s}: {e}")

print("\n=== RESULTS ===")
print(f"Total: {len(strategy_names)}")
print(f"Success: {len(ok)}")
print(f"Failure: {len(fail)}")
if fail:
    for s, e in fail:
        print(f"  - {s}: {e}")
