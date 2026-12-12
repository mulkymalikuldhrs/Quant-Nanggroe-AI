"""Regression: HTML backtest reports escape caller-controlled strings."""

from __future__ import annotations

import pandas as pd

from quant_nanggroe.engine.backtest.report import BacktestReport


def test_generate_html_escapes_strategy_name_and_sensitivity_fields() -> None:
    strategy = '<script>alert("strategy")</script>'
    param = '<img src=x onerror=alert("param")>'
    optimal_value = '<svg onload=alert("value")>'
    metric = '<b onmouseover=alert("metric")>x</b>'

    report = BacktestReport.generate_html(
        metrics={},
        equity_curve=pd.Series(dtype=float),
        trades=[],
        strategy_name=strategy,
        sensitivity_analysis={
            "param_name": param,
            "optimal": {
                "optimal_value": optimal_value,
                "metric_name": metric,
                "optimal_metric": 1.0,
            },
        },
    )

    for payload in (strategy, param, optimal_value, metric):
        assert payload not in report
    assert "&lt;script&gt;alert(&quot;strategy&quot;)&lt;/script&gt;" in report
    assert "&lt;img src=x onerror=alert(&quot;param&quot;)&gt;" in report
    assert "&lt;svg onload=alert(&quot;value&quot;)&gt;" in report
    assert "&lt;b onmouseover=alert(&quot;metric&quot;)&gt;x&lt;/b&gt;" in report
