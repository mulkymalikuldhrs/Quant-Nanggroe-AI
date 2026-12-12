> **⚠️ TIER 5 — read hearsay: a claim, not a measurement. Verify with `python scripts/verify_truth.py --check`; policy lives in `CANONICAL.md`.**

# QNA QuantLib Risk Module

Pure quantitative risk functions imported from Vibe-Trading and wrapped for
Quant-Nanggroe-AI (QNA).

## Provenance

- **Original file:** `E:\Vibe-Trading\agent\src\quantlib\risk.py`
- **License:** MIT
- **Imported functions:** historical/parametric VaR, CVaR, drawdown metrics,
  Monte Carlo GBM simulation, EVT tail fitting
- **Excluded:** broker/connector/order_guard code from Vibe-Trading

## Files

| File | Source Lines | Purpose |
|------|--------------|---------|
| `var.py` | risk.py:76-251 | VaR and CVaR |
| `drawdown.py` | risk.py:254-518 | Drawdown metrics |
| `simulation.py` | risk.py:520-618 | Monte Carlo GBM |
| `evt.py` | risk.py:621-702 | EVT tail fitting |

## Usage

```python
from quant_nanggroe.engine.risk.quantlib import (
    historical_var,
    parametric_var,
    historical_cvar,
    drawdown_series,
    ulcer_index,
    pain_index,
    max_drawdown_analysis,
    drawdown_distribution_analysis,
    monte_carlo_gbm,
    analyze_mc_results,
    fit_gpd_tail,
)
```

<!-- Updated 2026-10-30 02:11:54 -->

<!-- Updated 2026-10-30 02:36:48 -->

<!-- Updated 2026-10-30 03:02:30 -->

<!-- Updated 2026-10-30 03:14:58 -->

<!-- Updated 2026-10-30 03:29:03 -->
