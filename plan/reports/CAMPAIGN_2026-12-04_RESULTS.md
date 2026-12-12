# Campaign per-strategy results — 2026-12-04 (corrected costs)

Full-series metrics use the selected parameters; `holdout` is the last 548 bars; `WF` is the 5-fold contiguous walk-forward aggregate. Costs are the declared 0.02%/side commission plus 1 bp/side slippage.

|Strategy|Verdict|Params|Full trades|Full PF|Full Sharpe|Holdout trades|Holdout PF|Holdout Sharpe|WF trades|WF Sharpe|WF profit folds|Notes|
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
|adaptive_moving_average|REJECT|`{}`|0|—|0.0000|0|—|0.0000|0|0.0000|—|Strategy generated no trades — may need parameter adjustment or different market data|
|adx|HOLD|`{"period": 14, "threshold": 20.0}`|270|1.0223|0.1241|59|0.7608|-0.5456|231|-0.0482|0.2000|Near-threshold PF=1.02 — marginal profitability, optimize for higher PF or lower trade count|
|algebra|HOLD|`{"entry_z": 1.6, "window": 14}`|19|1.5242|0.1420|9|0.4680|-0.1565|18|0.3785|0.8000|PF=1.52 > 1.0 but only 19 trades (need 200) — reduce signal threshold or adjust params for more trades|
|alternative_data|REJECT|`{}`|0|—|0.0000|0|—|0.0000|0|0.0000|—|Strategy generated no trades — may need parameter adjustment or different market data|
|amdx|HOLD|`{}`|341|1.0605|0.1936|89|1.1597|0.3718|293|0.2198|0.6000|Near-threshold PF=1.06 — marginal profitability, optimize for higher PF or lower trade count|
|amihud_reversal|HOLD|`{"lookback": 42, "spike_pct": 90}`|85|0.8848|-0.0888|33|0.4057|-0.8240|76|0.1680|0.6000|No specific tuning recommendations|
|animus|REJECT|`{}`|3|0.1813|-0.4557|2|0.0000|-1.0471|3|-0.2858|0.2500|Win rate 33.3% may be too low — consider tightening entry criteria or adjusting risk/reward|
|aroon|HOLD|`{"period": 18, "threshold": 87.5}`|174|0.9787|0.0262|64|0.7109|-0.5839|163|0.0475|0.6000|No specific tuning recommendations|
|atr_breakout|HOLD|`{"atr_period": 10, "lookback": 20}`|134|1.1296|0.2190|31|0.7361|-0.3737|112|-0.0517|0.4000|PF=1.13 > 1.0 but only 134 trades (need 200) — reduce signal threshold or adjust params for more trades; Near-threshold PF=1.13 — marginal profitability, optimize for higher PF or lower trade count|
|attention_factors_stat_arb|HOLD|`{}`|195|0.8576|-0.1860|72|0.7555|-0.5318|180|-0.2620|0.2000|No specific tuning recommendations|
|bayesian_ridge|HOLD|`{"period": 50, "std_mult": 1.875}`|60|1.0012|0.0415|24|0.4238|-0.6150|54|0.0048|0.4000|PF=1.00 > 1.0 but only 60 trades (need 200) — reduce signal threshold or adjust params for more trades; Near-threshold PF=1.00 — marginal profitability, optimize for higher PF or lower trade count|
|bollinger_mr|HOLD|`{"num_std": 1.6, "period": 14}`|103|0.8577|-0.0885|41|0.5767|-0.4795|94|-0.0246|0.4000|No specific tuning recommendations|
|bollinger_squeeze|HOLD|`{"period": 14, "squeeze_threshold": 0.04}`|99|0.8524|-0.1905|26|0.4744|-0.8742|86|-0.4085|0.2000|No specific tuning recommendations|
|calendar_month_effect|HOLD|`{"momentum_bars": 4, "tom_days": 4}`|106|0.7225|-0.3759|27|1.4094|0.5074|91|-0.5335|0.2000|Win rate 35.9% may be too low — consider tightening entry criteria or adjusting risk/reward|
|camarilla_pivot|HOLD|`{}`|159|0.8539|-0.1558|42|0.3222|-1.1556|133|-0.3176|0.4000|No specific tuning recommendations|
|carry_trade|HOLD|`{"carry_threshold": 0.016, "lookback": 15}`|19|2.3709|0.6520|1|0.0000|0.7659|16|0.7829|0.7500|PF=2.37 > 1.0 but only 19 trades (need 200) — reduce signal threshold or adjust params for more trades|
|cci|HOLD|`{}`|143|0.8938|-0.0820|54|0.7879|-0.3425|131|-0.1397|0.4000|Win rate 39.9% may be too low — consider tightening entry criteria or adjusting risk/reward|
|choppiness_index|HOLD|`{"period": 20, "trend_threshold": 30.4}`|21|2.2296|0.5257|2|1.4283|0.1843|15|-0.0837|0.7500|PF=2.23 > 1.0 but only 21 trades (need 200) — reduce signal threshold or adjust params for more trades|
|commodity_trend|REJECT|`{}`|0|—|0.0000|0|—|0.0000|0|0.0000|—|Strategy generated no trades — may need parameter adjustment or different market data|
|cot|REJECT|—|—|—|—|—|—|—|—|—|—|`timeout after 900s`|
|cross_sectional_momentum|REJECT|`{}`|0|—|0.0000|0|—|0.0000|0|0.0000|—|Strategy generated no trades — may need parameter adjustment or different market data|
|crypto_funding|HOLD|`{"fast": 8, "slow": 17}`|211|0.9735|0.0090|42|0.4300|-1.4114|174|-0.2852|0.4000|PF=0.97 below 1.3 pass threshold but sufficient volume — tighten SL/TP params or increase confidence filter|
|crypto_specific|REJECT|`{}`|0|—|0.0000|0|—|0.0000|0|0.0000|—|Strategy generated no trades — may need parameter adjustment or different market data|
|dark_cloud_cover|REJECT|`{}`|0|—|0.0000|0|—|0.0000|0|0.0000|0.0000|Strategy generated no trades — may need parameter adjustment or different market data|
|dark_pool_flow|REJECT|`{"lookback": 14, "vol_mult": 2.4}`|4|2.3741|0.1039|0|—|0.0000|4|-0.0639|0.6667|PF=2.37 > 1.0 but only 4 trades (need 200) — reduce signal threshold or adjust params for more trades|
|deep_unified_mom|HOLD|`{}`|377|0.9497|-0.0326|87|0.9388|-0.0798|312|-0.1006|0.4000|PF=0.95 below 1.3 pass threshold but sufficient volume — tighten SL/TP params or increase confidence filter|
|dema|REJECT|`{}`|0|—|0.0000|0|—|0.0000|0|0.0000|—|Strategy generated no trades — may need parameter adjustment or different market data|
|dhaher_system|HOLD|`{}`|330|0.8227|-0.3332|87|0.6581|-0.9791|312|-0.2534|0.4000|PF=0.82 below 1.3 pass threshold but sufficient volume — tighten SL/TP params or increase confidence filter; Win rate 38.5% may be too low — consider tightening entry criteria or adjusting risk/reward|
|dmi|HOLD|`{"period": 10}`|313|1.0176|0.1196|72|0.8399|-0.3723|267|0.0119|0.4000|Near-threshold PF=1.02 — marginal profitability, optimize for higher PF or lower trade count|
|doji_pattern|HOLD|`{"threshold": 0.0375}`|29|1.7209|0.4561|12|0.9942|0.0014|26|0.5506|0.8000|PF=1.72 > 1.0 but only 29 trades (need 200) — reduce signal threshold or adjust params for more trades|
|donchian_trend|HOLD|`{}`|83|1.0539|0.0957|15|0.4403|-0.7610|69|0.3072|0.6000|PF=1.05 > 1.0 but only 83 trades (need 200) — reduce signal threshold or adjust params for more trades; Near-threshold PF=1.05 — marginal profitability, optimize for higher PF or lower trade count|
|dxy_momentum|HOLD|`{"lookback": 14}`|272|1.1037|0.2714|54|0.9181|-0.1145|229|0.1545|0.6000|Near-threshold PF=1.10 — marginal profitability, optimize for higher PF or lower trade count|
|elder_ray|HOLD|`{}`|261|0.9741|-0.0074|74|0.7081|-0.7466|220|-0.0750|0.6000|PF=0.97 below 1.3 pass threshold but sufficient volume — tighten SL/TP params or increase confidence filter|
|elder_triple_screen|HOLD|`{"osc": 9, "trend": 18}`|26|2.6590|0.6229|5|6.6610|0.8044|24|0.5778|0.8000|PF=2.66 > 1.0 but only 26 trades (need 200) — reduce signal threshold or adjust params for more trades|
|em_carry|REJECT|`{}`|0|—|0.0000|0|—|0.0000|0|0.0000|—|Strategy generated no trades — may need parameter adjustment or different market data|
|ema_adx|HOLD|`{"fast": 17, "slow": 18}`|202|1.1150|0.2837|44|0.7525|-0.4599|176|0.1293|0.6000|Near-threshold PF=1.11 — marginal profitability, optimize for higher PF or lower trade count|
|engulfing_pattern|HOLD|`{}`|124|0.9198|-0.0960|36|0.8131|-0.2546|111|-0.3632|0.4000|No specific tuning recommendations|
|entropy|REJECT|`{"bins": 7, "period": 20}`|1|0.0000|-0.1496|0|—|0.0000|1|-0.3342|0.0000|Win rate 0.0% may be too low — consider tightening entry criteria or adjusting risk/reward|
|evening_star|REJECT|`{}`|0|—|0.0000|0|—|0.0000|0|0.0000|0.0000|Strategy generated no trades — may need parameter adjustment or different market data|
|ewma_vol|REJECT|`{}`|0|—|0.0000|0|—|0.0000|0|0.0000|—|Strategy generated no trades — may need parameter adjustment or different market data|
|factor_model_sdf|REJECT|`{}`|0|—|0.0000|0|—|0.0000|0|0.0000|—|Strategy generated no trades — may need parameter adjustment or different market data|
|fibo|REJECT|`{}`|0|—|0.0000|0|—|0.0000|0|0.0000|—|Strategy generated no trades — may need parameter adjustment or different market data|
|fibonacci|HOLD|`{"proximity_pct": 0.01, "trend_lookback": 50}`|165|1.0260|0.1035|47|0.8256|-0.2479|133|0.0449|0.6000|PF=1.03 > 1.0 but only 165 trades (need 200) — reduce signal threshold or adjust params for more trades; Near-threshold PF=1.03 — marginal profitability, optimize for higher PF or lower trade count|
|fibonacci_arc|HOLD|`{}`|71|0.9890|0.0098|21|0.5799|-0.7483|61|-0.3449|0.2000|No specific tuning recommendations|
|fibonacci_extension|REJECT|`{"lookback": 35}`|1|0.0000|-0.1492|0|—|0.0000|1|-0.3333|0.0000|Win rate 0.0% may be too low — consider tightening entry criteria or adjusting risk/reward|
|fibonacci_fan|HOLD|`{}`|71|0.8222|-0.1789|16|0.5743|-0.6555|59|-0.1444|0.2000|No specific tuning recommendations|
|fibonacci_retracement|HOLD|`{}`|147|1.0505|0.1150|35|0.8622|-0.2143|124|0.0871|0.6000|PF=1.05 > 1.0 but only 147 trades (need 200) — reduce signal threshold or adjust params for more trades; Near-threshold PF=1.05 — marginal profitability, optimize for higher PF or lower trade count|
|fibonacci_time|REJECT|`{}`|0|—|0.0000|0|—|0.0000|0|0.0000|—|Strategy generated no trades — may need parameter adjustment or different market data|
|fundamental|REJECT|`{}`|0|—|0.0000|0|—|0.0000|0|0.0000|—|Strategy generated no trades — may need parameter adjustment or different market data|
|gap_trading|REJECT|`{"lookback": 14, "min_gap_pct": 0.4}`|2|0.0000|0.3693|0|—|0.0000|1|1.3922|1.0000|No specific tuning recommendations|
|garch_vol|REJECT|`{}`|0|—|0.0000|0|—|0.0000|0|0.0000|—|Strategy generated no trades — may need parameter adjustment or different market data|
|gold_inflation|HOLD|`{"lookback": 14}`|193|1.0828|0.2004|34|0.7267|-0.4332|161|0.1110|0.4000|PF=1.08 > 1.0 but only 193 trades (need 200) — reduce signal threshold or adjust params for more trades; Near-threshold PF=1.08 — marginal profitability, optimize for higher PF or lower trade count|
|half_life_mean_reversion|HOLD|`{"lookback": 35, "z_entry": 1.875}`|32|0.9444|-0.0208|13|0.2902|-0.7719|31|0.2751|0.6000|No specific tuning recommendations|
|hammer_pattern|HOLD|`{}`|42|0.7161|-0.1969|8|0.4252|-0.8420|37|-0.3045|0.2000|Win rate 33.3% may be too low — consider tightening entry criteria or adjusting risk/reward|
|harami_pattern|HOLD|`{}`|148|1.0175|0.0691|47|0.7924|-0.2733|131|-0.0013|0.4000|PF=1.02 > 1.0 but only 148 trades (need 200) — reduce signal threshold or adjust params for more trades; Near-threshold PF=1.02 — marginal profitability, optimize for higher PF or lower trade count|
|hawkes_momentum|REJECT|`{}`|0|—|0.0000|0|—|0.0000|0|0.0000|—|Strategy generated no trades — may need parameter adjustment or different market data|
|hedge_fund_stat_arb|REJECT|`{}`|0|—|0.0000|0|—|0.0000|0|0.0000|—|Strategy requires multi-symbol or special data columns not available in single BTC-USD OHLCV|
|hull_ma|REJECT|`{}`|0|—|0.0000|0|—|0.0000|0|0.0000|—|Strategy generated no trades — may need parameter adjustment or different market data|
|hurst_exponent|REJECT|`{}`|0|—|0.0000|0|—|0.0000|0|0.0000|—|Strategy generated no trades — may need parameter adjustment or different market data|
|ichimoku_cloud|REJECT|`{}`|0|—|0.0000|0|—|0.0000|0|0.0000|—|Strategy generated no trades — may need parameter adjustment or different market data|
|ict_ote|HOLD|`{"ote_lower": 0.7725, "ote_upper": 0.786}`|29|1.4742|0.3615|12|1.2788|0.3447|27|0.4713|0.6000|PF=1.47 > 1.0 but only 29 trades (need 200) — reduce signal threshold or adjust params for more trades|
|ict_strategy|REJECT|`{}`|0|—|0.0000|0|—|0.0000|0|0.0000|—|Strategy generated no trades — may need parameter adjustment or different market data|
|inverted_hammer|HOLD|`{}`|19|1.7747|0.3296|5|3.3385|0.4351|17|0.2601|0.8000|PF=1.77 > 1.0 but only 19 trades (need 200) — reduce signal threshold or adjust params for more trades|
|kalman_filter|HOLD|`{}`|358|1.0458|0.1885|86|0.8529|-0.3168|308|0.0678|0.6000|Near-threshold PF=1.05 — marginal profitability, optimize for higher PF or lower trade count|
|kaufman_ama|HOLD|`{"fast": 1, "period": 10}`|337|1.0887|0.2765|82|0.8074|-0.4135|293|0.2411|0.6000|Near-threshold PF=1.09 — marginal profitability, optimize for higher PF or lower trade count|
|kelly_optimal|HOLD|`{}`|228|1.1266|0.3161|48|0.9142|-0.1202|193|0.2613|0.6000|Near-threshold PF=1.13 — marginal profitability, optimize for higher PF or lower trade count|
|keltner_squeeze|HOLD|`{"mult": 1.875, "period": 28}`|122|1.0163|0.0730|21|0.4621|-0.8697|103|-0.1123|0.2000|PF=1.02 > 1.0 but only 122 trades (need 200) — reduce signal threshold or adjust params for more trades; Near-threshold PF=1.02 — marginal profitability, optimize for higher PF or lower trade count|
|kmeans_regime|HOLD|`{"n_clusters": 2, "period": 42}`|460|1.1244|0.4004|119|0.8706|-0.2897|392|-0.1113|0.4000|Near-threshold PF=1.12 — marginal profitability, optimize for higher PF or lower trade count|
|kronos|REJECT|`{}`|0|—|0.0000|0|—|0.0000|0|0.0000|—|Strategy generated no trades — may need parameter adjustment or different market data|
|kronos_ensemble|REJECT|`{}`|0|—|0.0000|0|—|0.0000|0|0.0000|—|Strategy generated no trades — may need parameter adjustment or different market data|
|linear_regression_channel|HOLD|`{}`|60|1.0234|0.0565|24|0.4644|-0.5713|54|0.0192|0.4000|PF=1.02 > 1.0 but only 60 trades (need 200) — reduce signal threshold or adjust params for more trades; Near-threshold PF=1.02 — marginal profitability, optimize for higher PF or lower trade count|
|liquidity_filter|HOLD|`{}`|150|0.9583|-0.0233|34|0.9304|-0.0947|125|0.0969|0.6000|No specific tuning recommendations|
|low_vol_anomaly|HOLD|`{"lookback": 44, "percentile": 42}`|271|1.0363|0.1637|68|0.8063|-0.4820|229|-0.0054|0.6000|Near-threshold PF=1.04 — marginal profitability, optimize for higher PF or lower trade count|
|macd_trend|HOLD|`{"fast": 17, "slow": 36}`|44|1.2678|0.2120|14|1.2463|0.1940|38|0.1645|0.4000|PF=1.27 > 1.0 but only 44 trades (need 200) — reduce signal threshold or adjust params for more trades; Near-threshold PF=1.27 — marginal profitability, optimize for higher PF or lower trade count|
|macro_fx|HOLD|`{}`|257|1.0537|0.1857|49|0.7266|-0.5325|211|0.0141|0.4000|Near-threshold PF=1.05 — marginal profitability, optimize for higher PF or lower trade count|
|market_anomalies|HOLD|`{"lookback": 42, "tom_window": 2}`|268|0.9037|-0.1301|61|1.5886|1.0160|230|-0.0762|0.4000|PF=0.90 below 1.3 pass threshold but sufficient volume — tighten SL/TP params or increase confidence filter|
|market_maker|REJECT|`{}`|0|—|0.0000|0|—|0.0000|0|0.0000|—|Strategy requires multi-symbol or special data columns not available in single BTC-USD OHLCV|
|market_profile|REJECT|`{}`|0|—|0.0000|0|—|0.0000|0|0.0000|—|Strategy generated no trades — may need parameter adjustment or different market data|
|mean_reversion|HOLD|`{}`|29|0.8658|-0.0319|10|0.2218|-0.5307|29|0.0662|0.4000|No specific tuning recommendations|
|microstructure_alpha|REJECT|`{}`|0|—|0.0000|0|—|0.0000|0|0.0000|—|Strategy generated no trades — may need parameter adjustment or different market data|
|momentum_breakout_strategy|HOLD|`{}`|166|0.9555|-0.0132|33|0.8155|-0.2419|146|-0.1534|0.2000|No specific tuning recommendations|
|momentum_crash_protected|REJECT|`{}`|0|—|0.0000|0|—|0.0000|0|0.0000|—|Strategy generated no trades — may need parameter adjustment or different market data|
|msnr|HOLD|`{}`|83|1.0539|0.0957|15|0.4403|-0.7610|69|0.3072|0.6000|PF=1.05 > 1.0 but only 83 trades (need 200) — reduce signal threshold or adjust params for more trades; Near-threshold PF=1.05 — marginal profitability, optimize for higher PF or lower trade count|
|msnr_alchemist_pro|REJECT|`{}`|0|—|0.0000|0|—|0.0000|0|0.0000|—|Strategy generated no trades — may need parameter adjustment or different market data|
|multi_timeframe|HOLD|`{"htf_bars": 50, "slope_threshold": 0.01}`|170|0.9114|-0.0678|26|1.2022|0.2973|136|-0.0147|0.4000|Win rate 39.4% may be too low — consider tightening entry criteria or adjusting risk/reward|
|native_smc|HOLD|`{}`|12|2.5830|0.4215|1|0.0000|-0.4127|10|-0.0401|0.4000|PF=2.58 > 1.0 but only 12 trades (need 200) — reduce signal threshold or adjust params for more trades|
|opening_range_breakout|HOLD|`{"range_bars": 6, "vol_mult": 1.3}`|157|1.3059|0.4638|25|1.4920|0.5112|128|0.3680|0.8000|PF=1.31 > 1.0 but only 157 trades (need 200) — reduce signal threshold or adjust params for more trades|
|overnight_effect|REJECT|`{"lookback": 14, "min_gap_pct": 0.16}`|7|1.9786|0.2129|0|—|0.0000|3|0.8023|0.7500|PF=1.98 > 1.0 but only 7 trades (need 200) — reduce signal threshold or adjust params for more trades|
|pairs_trade|REJECT|`{}`|0|—|0.0000|0|—|0.0000|0|0.0000|—|Strategy generated no trades — may need parameter adjustment or different market data|
|partial_moment_momentum|HOLD|`{"lookback": 44}`|296|0.9013|-0.1269|66|1.0805|0.2379|256|-0.1894|0.2000|PF=0.90 below 1.3 pass threshold but sufficient volume — tighten SL/TP params or increase confidence filter|
|probability_distribution|HOLD|`{}`|371|0.9178|-0.0962|112|0.8338|-0.4016|365|-0.1212|0.4000|PF=0.92 below 1.3 pass threshold but sufficient volume — tighten SL/TP params or increase confidence filter|
|qlib_adapter|REJECT|`{}`|0|—|0.0000|0|—|0.0000|0|0.0000|—|Strategy generated no trades — may need parameter adjustment or different market data|
|quality_factor|REJECT|`{}`|0|—|0.0000|0|—|0.0000|0|0.0000|—|Strategy generated no trades — may need parameter adjustment or different market data|
|quantdinger_adapter|REJECT|`{}`|0|—|0.0000|0|—|0.0000|0|0.0000|—|Strategy generated no trades — may need parameter adjustment or different market data|
|quantmuse_adapter|REJECT|`{}`|0|—|0.0000|0|—|0.0000|0|0.0000|—|Strategy generated no trades — may need parameter adjustment or different market data|
|quarterly|REJECT|`{"lookback": 14}`|5|0.5342|-0.2511|0|—|0.0000|5|-0.0468|0.5000|No specific tuning recommendations|
|residual_momentum|REJECT|`{}`|0|—|0.0000|0|—|0.0000|0|0.0000|—|Strategy generated no trades — may need parameter adjustment or different market data|
|rsi_reversal|HOLD|`{"oversold": 30, "period": 10}`|67|0.7677|-0.1662|31|0.3483|-0.8681|66|-0.1106|0.4000|Win rate 35.8% may be too low — consider tightening entry criteria or adjusting risk/reward|
|scalping|HOLD|`{}`|300|1.0049|0.0852|68|0.8668|-0.3228|281|0.1390|0.6000|Near-threshold PF=1.00 — marginal profitability, optimize for higher PF or lower trade count|
|smc|HOLD|`{"sl_mult": 1.2, "tp_mult": 3.0}`|220|1.0392|0.1445|47|0.7846|-0.3330|185|0.0968|0.6000|Near-threshold PF=1.04 — marginal profitability, optimize for higher PF or lower trade count|
|stat_arb|REJECT|`{}`|0|—|0.0000|0|—|0.0000|0|0.0000|—|Strategy requires multi-symbol or special data columns not available in single BTC-USD OHLCV|
|stat_arb_residual|HOLD|`{"lookback": 42, "z_threshold": 1.5}`|108|0.7208|-0.3156|42|0.4085|-1.0833|104|-0.2383|0.4000|Win rate 37.0% may be too low — consider tightening entry criteria or adjusting risk/reward|
|statistical_arbitrage|REJECT|`{}`|0|—|0.0000|0|—|0.0000|0|0.0000|—|Strategy generated no trades — may need parameter adjustment or different market data|
|tradebobby_smc|HOLD|`{}`|11|0.0182|-0.9387|5|0.0611|-0.8877|11|-1.0144|0.0000|Win rate 9.1% may be too low — consider tightening entry criteria or adjusting risk/reward; Negative Sharpe=-0.94 — strategy loses on risk-adjusted basis, params need review|
|trend_follow|HOLD|`{}`|164|0.7573|-0.3557|19|0.6738|-0.3754|67|-0.1713|0.4000|Win rate 35.4% may be too low — consider tightening entry criteria or adjusting risk/reward|
|tsmom|REJECT|`{}`|0|—|0.0000|0|—|0.0000|0|0.0000|—|Strategy generated no trades — may need parameter adjustment or different market data|
|unified_retail|REJECT|`{}`|0|—|0.0000|0|—|0.0000|0|0.0000|—|Strategy generated no trades — may need parameter adjustment or different market data|
|value_factor|REJECT|`{}`|0|—|0.0000|0|—|0.0000|0|0.0000|—|Strategy generated no trades — may need parameter adjustment or different market data|
|vol_managed_momentum|REJECT|`{}`|0|—|0.0000|0|—|0.0000|0|0.0000|—|Strategy generated no trades — may need parameter adjustment or different market data|
|vol_risk_premium|REJECT|`{}`|0|—|0.0000|0|—|0.0000|0|0.0000|—|Strategy generated no trades — may need parameter adjustment or different market data|
|volatility_breakout|HOLD|`{}`|16|2.0837|0.2011|3|18.2349|0.3011|15|0.3974|1.0000|PF=2.08 > 1.0 but only 16 trades (need 200) — reduce signal threshold or adjust params for more trades|
|volume_delta|REJECT|`{}`|0|—|0.0000|0|—|0.0000|0|0.0000|—|Strategy generated no trades — may need parameter adjustment or different market data|
|wyckoff|HOLD|`{"lookback": 28, "volume_threshold": 1.2}`|17|0.9133|-0.0360|7|0.4415|-0.4457|15|-0.2403|0.5000|No specific tuning recommendations|
|x_trend_few_shot|HOLD|`{"context_window": 7, "trend_lookback": 28}`|286|0.9538|-0.0210|62|0.6954|-0.6868|237|-0.1131|0.4000|PF=0.95 below 1.3 pass threshold but sufficient volume — tighten SL/TP params or increase confidence filter|
|xgboost_alpha|REJECT|`{}`|0|—|0.0000|0|—|0.0000|0|0.0000|—|Strategy generated no trades — may need parameter adjustment or different market data|
