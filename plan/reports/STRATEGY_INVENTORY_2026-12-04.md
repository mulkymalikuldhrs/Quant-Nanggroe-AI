# Strategy Inventory — 2026-12-04

Scope: every strategy class reachable in `C:/qna_main`, including `engine/strategies/archive/`. This is an inventory, not an admission verdict. Capital remains **NO-GO**.

## Count reconciliation

| Measure | Count | Source |
|---|---:|---|
| Registry names | 115 | `StrategyRegistry.list_strategies()` |
| Public/live names | 113 | `quant_nanggroe.engine.strategies.list_strategies()`; `_is_live` drops `kronos`, `kronos_ensemble`, and `archive_*` |
| Unique registered classes | 115 | 2 modules export 2 names: `fibonacci_family`, `kronos_wrapper` |
| Archive classes | 57 | 59 files in `engine/strategies/archive/`; `archive_wrappers.py` has no class |
| Unregistered active-ish classes | 10 | Freqtrade adapter, XGBoost ML, 8 QuantMuse builtins |
| `results/gate_status.json` | 99 | Stale gate snapshot; does not reflect the current 115-name registry |
| Lifecycle ledger entries | 96 | `paper_state/strategy_registry.json`; all 96 are `CANDIDATE` |
| Registered but no lifecycle record | 19 | `_gate_admission` returns `ADMISSION_NOT_RECORDED` for these |

`docs/STRATEGY_INVENTORY.md` was incomplete: its active table had a header and zero rows. This report is the complete replacement; the docs file is left as a pointer.

### Registered names missing from the lifecycle ledger (19)

`bollinger_mr`, `calendar_month_effect`, `cross_sectional_momentum`, `donchian_trend`, `gap_trading`, `liquidity_filter`, `low_vol_anomaly`, `macd_trend`, `market_anomalies`, `momentum_crash_protected`, `opening_range_breakout`, `overnight_effect`, `partial_moment_momentum`, `quality_factor`, `residual_momentum`, `rsi_reversal`, `stat_arb_residual`, `value_factor`, `vol_risk_premium`.

This is a second, independent gap from registration: a name can be in the registry and still be refused at `order_gateway._gate_admission` because `strategy_lifecycle_registry.stage(name)` is `None`. Registration is not admission.

## Registered strategies (115)

These are the names returned by `StrategyRegistry.list_strategies()`. Lifecycle stage is not asserted here; admission is a separate ledger (`GateEvidence`), and registration alone is not permission to trade.

| # | Registry name | Class | Module | Required inputs | Description |
|---:|---|---|---|---|---|
| 1 | `adaptive_moving_average` | `AdaptiveMovingAverageStrategy` | `adaptive_moving_average.py` | close | Adaptive MA — adjusts to market volatility. |
| 2 | `adx` | `ADXStrategy` | `adx_strategy.py` | close, high, low | ADX trend strength — trade direction when ADX > threshold. |
| 3 | `algebra` | `AlgebraStrategy` | `algebra.py` | close | Statistical arbitrage via linear algebra — z-score mean reversion. |
| 4 | `alternative_data` | `AlternativeDataStrategy` | `alternative_data_signals.py` | close | Alternative data signals — card spend, satellite, NLP, web scraping. |
| 5 | `amdx` | `AMDXStrategy` | `amdx.py` | close, high, low, open | AMDX/XAMD — Market Profile open/close relationship. |
| 6 | `amihud_reversal` | `AmihudReversalStrategy` | `amihud_reversal.py` | close, volume | Reversal conditioned on Amihud illiquidity spikes. |
| 7 | `animus` | `Animus` | `animus.py` | close, high, low, open, volume | Animus/HAD — Anomaly Detection + Asymmetric Risk + Feedback Sizing. |
| 8 | `aroon` | `AroonStrategy` | `aroon_strategy.py` | close, high, low | Aroon — trend strength and direction. |
| 9 | `atr_breakout` | `ATRBreakoutStrategy` | `atr_breakout.py` | close, high, low | ATR breakout — volatility-adjusted breakout detection. |
| 10 | `attention_factors_stat_arb` | `AttentionFactorsStatArbStrategy` | `attention_factors_stat_arb.py` | close, volume | — |
| 11 | `bayesian_ridge` | `BayesianRidgeStrategy` | `bayesian_ridge.py` | close | Bayesian ridge regression with uncertainty-aware signals. |
| 12 | `bollinger_mr` | `BollingerMrStrategy` | `bollinger_mr.py` | close | — |
| 13 | `bollinger_squeeze` | `BollingerSqueezeStrategy` | `bollinger_squeeze.py` | close | Bollinger Band squeeze — low vol precedes breakout. |
| 14 | `calendar_month_effect` | `CalendarMonthEffectStrategy` | `calendar_month_effect.py` | close | — |
| 15 | `camarilla_pivot` | `CamarillaPivotStrategy` | `camarilla_pivot.py` | close, high, low | Camarilla pivot levels for reversal signals. |
| 16 | `carry_trade` | `CarryTradeStrategy` | `carry_trade.py` | close | Carry trade via short-term vs long-term momentum. |
| 17 | `cci` | `CCIStrategy` | `cci_strategy.py` | close, high, low | Commodity Channel Index — overbought/oversold with trend. |
| 18 | `choppiness_index` | `ChoppinessIndexStrategy` | `choppiness_index.py` | close, high, low | Choppiness Index — trending vs choppy regime detection. |
| 19 | `commodity_trend` | `CommodityTrendStrategy` | `commodity_trend.py` | close | Commodity trend via MA crossover. |
| 20 | `cot` | `COTStrategy` | `cot_strategy.py` | close, high, low | Trades based on Commitment of Traders positioning analysis. |
| 21 | `cross_sectional_momentum` | `CrossSectionalMomentumStrategy` | `cross_sectional_momentum.py` | close | — |
| 22 | `crypto_funding` | `CryptoFundingStrategy` | `crypto_funding.py` | close | Crypto funding momentum strategy. |
| 23 | `crypto_specific` | `CryptoSpecificStrategy` | `crypto_specific.py` | — | Crypto microstructure modes behind one routed interface. |
| 24 | `dark_cloud_cover` | `DarkCloudCoverStrategy` | `dark_cloud.py` | close, open | Dark Cloud Cover — bearish candlestick reversal pattern. |
| 25 | `dark_pool_flow` | `DarkPoolFlowStrategy` | `dark_pool_flow.py` | close, volume | Dark pool flow proxy via block trade detection (large prints). |
| 26 | `deep_unified_mom` | `DeepUnifiedMomStrategy` | `deep_unified_mom.py` | close | — |
| 27 | `dema` | `DEMAStrategy` | `dema_strategy.py` | close | Double EMA — double-smooth trend filtering. |
| 28 | `dhaher_system` | `DhaherSystem` | `dhaher_system.py` | close, high, low, open | Dhaher System v1.1 — Smart Money Concepts + Price Action |
| 29 | `dmi` | `DMIStrategy` | `dmi_strategy.py` | close, high, low | Directional Movement Index — +DI/-DI crossover. |
| 30 | `doji_pattern` | `DojiPatternStrategy` | `doji_pattern.py` | close, high, low, open | Doji candle pattern — indecision / potential reversal. |
| 31 | `donchian_trend` | `DonchianTrendStrategy` | `donchian_trend.py` | high, low, close | — |
| 32 | `dxy_momentum` | `DXYMomentumStrategy` | `dxy_momentum.py` | close | DXY momentum — trades based on dollar index correlation. |
| 33 | `elder_ray` | `ElderRayStrategy` | `elder_ray.py` | close, high, low | Elder Ray Index — bull/bear power with trend filter. |
| 34 | `elder_triple_screen` | `ElderTripleScreenStrategy` | `elder_triple_screen.py` | close, high, low | Elder Triple Screen — multi-timeframe trend + oscillator. |
| 35 | `em_carry` | `EMCarryStrategy` | `em_carry.py` | close | EM Carry — momentum for emerging market currencies. |
| 36 | `ema_adx` | `EMAADXStrategy` | `ema_adx.py` | close, high, low | EMA crossover dengan ADX trend filter. |
| 37 | `engulfing_pattern` | `EngulfingPatternStrategy` | `engulfing_pattern.py` | close, open | Engulfing pattern — strong reversal candlestick pattern. |
| 38 | `entropy` | `EntropyStrategy` | `entropy_strategy.py` | close | Entropy — randomness / predictability detection. |
| 39 | `evening_star` | `EveningStarStrategy` | `evening_star.py` | close, open | Evening Star — bearish reversal candle pattern. |
| 40 | `ewma_vol` | `EWMAVolStrategy` | `ewma_vol.py` | close | EWMA vol — exponentially weighted volatility tracking. |
| 41 | `factor_model_sdf` | `FactorModelStrategy` | `factor_model_strategy.py` | close | Large Factor Model (SDF) — Kelly et al. 2025-2026 approach. |
| 42 | `fibo` | `FiboStrategy` | `fibo_strategy.py` | close, high, low | Fibonacci Retracement + Extension. |
| 43 | `fibonacci` | `FibonacciStrategy` | `fibonacci.py` | close, high, low | Fibonacci Retracement/Extension Strategy. |
| 44 | `fibonacci_arc` | `FibonacciArcStrategy` | `fibonacci_arc.py` | close, high, low | Fibonacci Arc — trend reversal at support/resistance arcs. |
| 45 | `fibonacci_extension` | `FibonacciExtensionStrategy` | `fibonacci_extension.py` | close, high, low | Fibonacci Extension — target levels beyond swing completions. |
| 46 | `fibonacci_fan` | `FibonacciFanStrategy` | `fibonacci_family.py` | close, high, low | Fibonacci Fan — trend support/resistance via fan lines. |
| 47 | `fibonacci_retracement` | `FibonacciRetracementStrategy` | `fibonacci_family.py` | close, high, low | Fibonacci Retracement — support/resistance at retracement levels. |
| 48 | `fibonacci_time` | `FibonacciTimeStrategy` | `fibonacci_time.py` | close, high, low | Fibonacci Time — time-based cycle projection. |
| 49 | `fundamental` | `FundamentalStrategy` | `fundamental_strategy.py` | close | Fundamental macro — rate/CPI/PPI/employment/GDP based signals. |
| 50 | `gap_trading` | `GapTradingStrategy` | `gap_trading.py` | open, high, low, close, volume | Overnight gap trading with volume confirmation. |
| 51 | `garch_vol` | `GARCHVolStrategy` | `garch_vol.py` | close | GARCH vol — volatility regime from simplified GARCH(1,1). |
| 52 | `gold_inflation` | `GoldInflationStrategy` | `gold_inflation.py` | close | Gold Inflation — gold vs inflation dynamics. |
| 53 | `half_life_mean_reversion` | `HalfLifeMeanReversionStrategy` | `half_life_mean_reversion.py` | close | Half-Life Mean Reversion — mean reversion at half-life decay. |
| 54 | `hammer_pattern` | `HammerPatternStrategy` | `hammer_pattern.py` | close, high, low, open | Hammer Pattern — bullish reversal candlestick pattern. |
| 55 | `harami_pattern` | `HaramiPatternStrategy` | `harami_pattern.py` | close, open | Harami Pattern — reversal candlestick inside bar pattern. |
| 56 | `hawkes_momentum` | `HawkesMomentumStrategy` | `hawkes_momentum.py` | close | Momentum gated by Hawkes self-excitation intensity. |
| 57 | `hedge_fund_stat_arb` | `HedgeFundStatArbStrategy` | `hedge_fund_stat_arb.py` | — | Multi-Timeframe Statistical Arbitrage — pairs z-score mean reversion. |
| 58 | `hull_ma` | `HullMAStrategy` | `hull_ma.py` | close | Hull Moving Average — smoother and faster MA. |
| 59 | `hurst_exponent` | `HurstExponentStrategy` | `hurst_exponent.py` | close | Hurst Exponent — mean-reverting vs trending via rescaled range. |
| 60 | `ichimoku_cloud` | `IchimokuCloudStrategy` | `ichimoku_cloud.py` | close, high, low | Ichimoku Cloud — cloud trend / TK cross / lagging span. |
| 61 | `ict_ote` | `ICTOTEStrategy` | `ict.py` | close, high, low | ICT (Inner Circle Trader) Strategy. |
| 62 | `ict_strategy` | `ICTStructureStrategy` | `ict_strategy.py` | close, high, low, open, volume | ICT — Inner Circle Trader: FVG, order block, displacement. |
| 63 | `inverted_hammer` | `InvertedHammerStrategy` | `inverted_hammer.py` | close, high, low, open | Inverted Hammer — potential bullish reversal after downtrend. |
| 64 | `kalman_filter` | `KalmanFilterStrategy` | `kalman_filter.py` | close | Kalman Filter — adaptive trend estimation. |
| 65 | `kaufman_ama` | `KaufmanAMAStrategy` | `kaufman_ama.py` | close | Kaufman AMA — responds to noise level. |
| 66 | `kelly_optimal` | `KellyOptimalStrategy` | `kelly_optimal.py` | close | Kelly Optimal — position sizing via Kelly criterion. |
| 67 | `keltner_squeeze` | `KeltnerSqueezeStrategy` | `keltner_squeeze.py` | close, high, low | Keltner Squeeze — volatility squeeze breakout. |
| 68 | `kmeans_regime` | `KMeansRegimeStrategy` | `kmeans_regime.py` | close | K-Means Regime — clustering regimes from returns + vol. |
| 69 | `kronos` | `KronosSignalProvider` | `kronos_wrapper.py` | close, volume | Kronos Signal Provider — Provider #10 dalam Hedge Fund. |
| 70 | `kronos_ensemble` | `KronosEnsembleStrategy` | `kronos_wrapper.py` | close, high, low | Kronos Ensemble — Multi-timeframe Kronos signals + momentum confirmation. |
| 71 | `linear_regression_channel` | `LinearRegressionChannelStrategy` | `linear_regression_channel.py` | close | Linear Regression Channel — price vs regression line. |
| 72 | `liquidity_filter` | `LiquidityFilterStrategy` | `liquidity_filter.py` | close, volume | Liquidity-conditioned directional signal. |
| 73 | `low_vol_anomaly` | `LowVolAnomalyStrategy` | `low_vol_anomaly.py` | close | — |
| 74 | `macd_trend` | `MacdTrendStrategy` | `macd_trend.py` | close | — |
| 75 | `macro_fx` | `MacroFXStrategy` | `macro_fx.py` | close | Macro FX — momentum-based FX cross signals. |
| 76 | `market_anomalies` | `MarketAnomaliesStrategy` | `market_anomalies.py` | close | Calendar/structural anomaly windows (turn-of-month, day-of-week). |
| 77 | `market_maker` | `MarketMakingStrategy` | `market_maker.py` | — | — |
| 78 | `market_profile` | `MarketProfileStrategy` | `market_profile.py` | close, high, low, volume | Market Profile / Volume Profile Strategy. |
| 79 | `mean_reversion` | `MeanReversionStrategy` | `mean_reversion.py` | — | — |
| 80 | `microstructure_alpha` | `MicrostructureAlphaStrategy` | `microstructure_alpha.py` | close, volume | Microstructure alpha from order flow analysis. |
| 81 | `momentum_breakout_strategy` | `MomentumBreakoutStrategy` | `momentum_breakout.py` | — | — |
| 82 | `momentum_crash_protected` | `MomentumCrashProtectedStrategy` | `momentum_crash_protected.py` | close | — |
| 83 | `msnr` | `MSNRStrategy` | `msnr.py` | close, high, low | Malaysian Support & Resistance — hybrid SMC + price action. |
| 84 | `msnr_alchemist_pro` | `MSNRAlchemistPro` | `msnr_alchemist_pro.py` | close, high, low | MSNR Alchemist Pro — Multi-TF Storyline + Pattern Detection. |
| 85 | `multi_timeframe` | `MultiTimeframeStrategy` | `multi_timeframe_strategy.py` | close | Multi-timeframe trend alignment strategy using window-length proxies. |
| 86 | `native_smc` | `NativeSMCStrategy` | `native_smc_strategy.py` | — | Institutional SMC strategy powered by QNA's native engine. |
| 87 | `opening_range_breakout` | `OpeningRangeBreakoutStrategy` | `opening_range_breakout.py` | open, high, low, close, volume | — |
| 88 | `overnight_effect` | `OvernightEffectStrategy` | `overnight_effect.py` | open, close, volume | — |
| 89 | `pairs_trade` | `PairsTradeStrategy` | `pairs_trade_strategy.py` | close | Pairs Trading via Cointegration (Gatev, Goetzmann, Rouwenhorst 2006). |
| 90 | `partial_moment_momentum` | `PartialMomentMomentumStrategy` | `partial_moment_momentum.py` | close | — |
| 91 | `probability_distribution` | `ProbabilityDistributionStrategy` | `probability_distribution_strategy.py` | — | Probability-distribution-driven trading strategy. |
| 92 | `qlib_adapter` | `QlibStrategyAdapter` | `qlib_strategy_adapter.py` | — | Wraps a Qlib-style strategy with QNA's Strategy interface. |
| 93 | `quality_factor` | `QualityFactorStrategy` | `quality_factor.py` | close | — |
| 94 | `quantdinger_adapter` | `QuantDingerStrategyAdapter` | `quantdinger_adapter.py` | — | Wraps a QuantDinger Strategy API V2 decision source in QNA's ``Strategy``. |
| 95 | `quantmuse_adapter` | `QuantMuseStrategyAdapter` | `quantmuse_adapter.py` | — | Wraps a QuantMuse ``StrategyBase`` with QNA's ``Strategy`` interface. |
| 96 | `quarterly` | `QuarterlyTheoryStrategy` | `quarterly_theory.py` | close, high, low | ICT Quarterly Theory — session liquidity grabs. |
| 97 | `residual_momentum` | `ResidualMomentumStrategy` | `residual_momentum.py` | close | — |
| 98 | `rsi_reversal` | `RsiReversalStrategy` | `rsi_reversal.py` | close | — |
| 99 | `scalping` | `ScalpingStrategy` | `scalping.py` | — | — |
| 100 | `smc` | `SMCStrategy` | `smc_strategy.py` | close, high, low, volume | Smart Money Concepts Strategy. |
| 101 | `stat_arb` | `StatArbitrageStrategy` | `stat_arb.py` | — | — |
| 102 | `stat_arb_residual` | `StatArbResidualStrategy` | `stat_arb_residual.py` | close | — |
| 103 | `statistical_arbitrage` | `StatisticalArbitrageStrategy` | `statistical_arbitrage.py` | — | PCA residual mean-reversion over a symbol universe. |
| 104 | `tradebobby_smc` | `TradeBobbySMCStrategy` | `tradebobby_smc_scanner.py` | — | TradeBobby SMC Strategy — Smart Money Concepts Scanner terintegrasi. |
| 105 | `trend_follow` | `TrendFollowStrategy` | `trend_follow_strategy.py` | — | Fast/slow MA crossover + ADX filter (Kakushadze #31). |
| 106 | `tsmom` | `TSMOMStrategy` | `tsmom_strategy.py` | close | Time-Series Momentum (Moskowitz, Ooi, Pedersen 2012). |
| 107 | `unified_retail` | `UnifiedRetailStrategy` | `unified_retail.py` | close, high, low | Unified Retail Strategy. |
| 108 | `value_factor` | `ValueFactorStrategy` | `value_factor.py` | close | — |
| 109 | `vol_managed_momentum` | `VolManagedMomentumStrategy` | `vol_managed_momentum.py` | close | Volatility-managed time-series momentum. |
| 110 | `vol_risk_premium` | `VolRiskPremiumStrategy` | `vol_risk_premium.py` | close | — |
| 111 | `volatility_breakout` | `VolatilityBreakoutStrategy` | `volatility_breakout.py` | — | — |
| 112 | `volume_delta` | `VolumeDeltaStrategy` | `volume_delta.py` | close, high, low, volume | Volume Delta / CVD Analysis Strategy. |
| 113 | `wyckoff` | `WyckoffStrategy` | `wyckoff.py` | close, high, low, volume | Wyckoff Method Strategy. |
| 114 | `x_trend_few_shot` | `XTrendFewShotStrategy` | `x_trend_few_shot.py` | close | — |
| 115 | `xgboost_alpha` | `XGBoostAlphaStrategy` | `xgboost_alpha_strategy.py` | close, high, low, volume | XGBoost Alpha Strategy — ML-driven return prediction. |

## Archive strategies (57)

Not auto-imported. Reachable only when `QNA_ALLOW_ARCHIVE=1`; `create_strategy` rejects `archive_` names and classes whose module path contains an `archive` segment. Research only, not live candidates.

| # | Class | File | Description |
|---:|---|---|---|
| 1 | `ArchiveMacroRatesStrategy` | `quant_nanggroe/engine/strategies/archive/archive_macro_rates.py` | Archive wrapper for macro_rates strategy (pre-consolidation). |
| 2 | `ArchiveMarketMakingStrategy` | `quant_nanggroe/engine/strategies/archive/archive_market_making.py` | Archive wrapper for market_making strategy (pre-consolidation). |
| 3 | `ArchiveMeanReversionStatStrategy` | `quant_nanggroe/engine/strategies/archive/archive_mean_reversion_stat.py` | Archive wrapper for mean_reversion_stat strategy (pre-consolidation). |
| 4 | `ArchiveMfiStrategy` | `quant_nanggroe/engine/strategies/archive/archive_mfi_strategy.py` | Archive wrapper for mfi_strategy strategy (pre-consolidation). |
| 5 | `ArchiveMomentumCrashFilterStrategy` | `quant_nanggroe/engine/strategies/archive/archive_momentum_crash_filter.py` | Archive wrapper for momentum_crash_filter strategy (pre-consolidation). |
| 6 | `ArchiveMomentumFactorStrategy` | `quant_nanggroe/engine/strategies/archive/archive_momentum_factor.py` | Archive wrapper for momentum_factor strategy (pre-consolidation). |
| 7 | `ArchiveMomentumStrategy` | `quant_nanggroe/engine/strategies/archive/archive_momentum.py` | Archive wrapper for momentum strategy (pre-consolidation). |
| 8 | `ArchiveMonteCarloBarrierStrategy` | `quant_nanggroe/engine/strategies/archive/archive_monte_carlo_barrier.py` | Archive wrapper for monte_carlo_barrier strategy (pre-consolidation). |
| 9 | `ArchiveMorningStarStrategy` | `quant_nanggroe/engine/strategies/archive/archive_morning_star.py` | Archive wrapper for morning_star strategy (pre-consolidation). |
| 10 | `ArchiveMultiIndicatorVotingStrategy` | `quant_nanggroe/engine/strategies/archive/archive_multi_indicator_voting.py` | Archive wrapper for multi_indicator_voting strategy (pre-consolidation). |
| 11 | `ArchiveNewProposalsStrategy` | `quant_nanggroe/engine/strategies/archive/archive_new_proposals.py` | Archive wrapper for new_proposals strategy (pre-consolidation). |
| 12 | `ArchiveObvStrategy` | `quant_nanggroe/engine/strategies/archive/archive_obv_strategy.py` | Archive wrapper for obv_strategy strategy (pre-consolidation). |
| 13 | `ArchiveOnChainMomentumStrategy` | `quant_nanggroe/engine/strategies/archive/archive_on_chain_momentum.py` | Archive wrapper for on_chain_momentum strategy (pre-consolidation). |
| 14 | `ArchiveOptionsPutCallStrategy` | `quant_nanggroe/engine/strategies/archive/archive_options_put_call.py` | Archive wrapper for options_put_call strategy (pre-consolidation). |
| 15 | `ArchiveOptionsStraddleStrategy` | `quant_nanggroe/engine/strategies/archive/archive_options_straddle.py` | Archive wrapper for options_straddle strategy (pre-consolidation). |
| 16 | `ArchivePairsCointegrationStrategy` | `quant_nanggroe/engine/strategies/archive/archive_pairs_cointegration.py` | Archive wrapper for pairs_cointegration strategy (pre-consolidation). |
| 17 | `ArchivePairsTradingStrategy` | `quant_nanggroe/engine/strategies/archive/archive_pairs_trading.py` | Archive wrapper for pairs_trading strategy (pre-consolidation). |
| 18 | `ArchiveParabolicSarStrategy` | `quant_nanggroe/engine/strategies/archive/archive_parabolic_sar.py` | Archive wrapper for parabolic_sar strategy (pre-consolidation). |
| 19 | `ArchiveParticleFilterStrategy` | `quant_nanggroe/engine/strategies/archive/archive_particle_filter.py` | Archive wrapper for particle_filter strategy (pre-consolidation). |
| 20 | `ArchivePcaStrategy` | `quant_nanggroe/engine/strategies/archive/archive_pca_strategy.py` | Archive wrapper for pca_strategy strategy (pre-consolidation). |
| 21 | `ArchivePiercingLineStrategy` | `quant_nanggroe/engine/strategies/archive/archive_piercing_line.py` | Archive wrapper for piercing_line strategy (pre-consolidation). |
| 22 | `ArchivePivotPointsStrategy` | `quant_nanggroe/engine/strategies/archive/archive_pivot_points.py` | Archive wrapper for pivot_points strategy (pre-consolidation). |
| 23 | `ArchivePolynomialRegressionStrategy` | `quant_nanggroe/engine/strategies/archive/archive_polynomial_regression.py` | Archive wrapper for polynomial_regression strategy (pre-consolidation). |
| 24 | `ArchiveQualityFactorStrategy` | `quant_nanggroe/engine/strategies/archive/archive_quality_factor.py` | Archive wrapper for quality_factor strategy (pre-consolidation). |
| 25 | `ArchiveRegimeBasedStrategy` | `quant_nanggroe/engine/strategies/archive/archive_regime_based.py` | Archive wrapper for regime_based strategy (pre-consolidation). |
| 26 | `ArchiveRegimeHmmStrategy` | `quant_nanggroe/engine/strategies/archive/archive_regime_hmm.py` | Archive wrapper for regime_hmm strategy (pre-consolidation). |
| 27 | `ArchiveRelativeVigorStrategy` | `quant_nanggroe/engine/strategies/archive/archive_relative_vigor.py` | Archive wrapper for relative_vigor strategy (pre-consolidation). |
| 28 | `ArchiveRiskParityStrategy` | `quant_nanggroe/engine/strategies/archive/archive_risk_parity.py` | Archive wrapper for risk_parity strategy (pre-consolidation). |
| 29 | `ArchiveRsiDivergenceMacdStrategy` | `quant_nanggroe/engine/strategies/archive/archive_rsi_divergence_macd.py` | Archive wrapper for rsi_divergence_macd strategy (pre-consolidation). |
| 30 | `ArchiveShootingStarStrategy` | `quant_nanggroe/engine/strategies/archive/archive_shooting_star.py` | Archive wrapper for shooting_star strategy (pre-consolidation). |
| 31 | `ArchiveSizeFactorStrategy` | `quant_nanggroe/engine/strategies/archive/archive_size_factor.py` | Archive wrapper for size_factor strategy (pre-consolidation). |
| 32 | `ArchiveSocialSentimentStrategy` | `quant_nanggroe/engine/strategies/archive/archive_social_sentiment.py` | Archive wrapper for social_sentiment strategy (pre-consolidation). |
| 33 | `ArchiveStatArbZscoreStrategy` | `quant_nanggroe/engine/strategies/archive/archive_stat_arb_zscore.py` | Archive wrapper for stat_arb_zscore strategy (pre-consolidation). |
| 34 | `ArchiveStochasticOscillatorStrategy` | `quant_nanggroe/engine/strategies/archive/archive_stochastic_oscillator.py` | Archive wrapper for stochastic_oscillator strategy (pre-consolidation). |
| 35 | `ArchiveSupplyDemandStrategy` | `quant_nanggroe/engine/strategies/archive/archive_supply_demand_strategy.py` | Archive wrapper for supply_demand_strategy strategy (pre-consolidation). |
| 36 | `ArchiveSupportResistanceStrategy` | `quant_nanggroe/engine/strategies/archive/archive_support_resistance_strategy.py` | Archive wrapper for support_resistance_strategy strategy (pre-consolidation). |
| 37 | `ArchiveT3Strategy` | `quant_nanggroe/engine/strategies/archive/archive_t3_strategy.py` | Archive wrapper for t3_strategy strategy (pre-consolidation). |
| 38 | `ArchiveTemaStrategy` | `quant_nanggroe/engine/strategies/archive/archive_tema_strategy.py` | Archive wrapper for tema_strategy strategy (pre-consolidation). |
| 39 | `ArchiveThreeBlackCrowsStrategy` | `quant_nanggroe/engine/strategies/archive/archive_three_black_crows.py` | Archive wrapper for three_black_crows strategy (pre-consolidation). |
| 40 | `ArchiveThreeWhiteSoldiersStrategy` | `quant_nanggroe/engine/strategies/archive/archive_three_white_soldiers.py` | Archive wrapper for three_white_soldiers strategy (pre-consolidation). |
| 41 | `ArchiveTrendFollowStrategy` | `quant_nanggroe/engine/strategies/archive/archive_trend_follow.py` | Archive wrapper for trend_follow strategy (pre-consolidation). |
| 42 | `ArchiveTrendFollowingCtaStrategy` | `quant_nanggroe/engine/strategies/archive/archive_trend_following_cta.py` | Archive wrapper for trend_following_cta strategy (pre-consolidation). |
| 43 | `ArchiveTrixStrategy` | `quant_nanggroe/engine/strategies/archive/archive_trix_strategy.py` | Archive wrapper for trix_strategy strategy (pre-consolidation). |
| 44 | `ArchiveValueFactorStrategy` | `quant_nanggroe/engine/strategies/archive/archive_value_factor.py` | Archive wrapper for value_factor strategy (pre-consolidation). |
| 45 | `ArchiveVixTermStructureStrategy` | `quant_nanggroe/engine/strategies/archive/archive_vix_term_structure.py` | Archive wrapper for vix_term_structure strategy (pre-consolidation). |
| 46 | `ArchiveVolSurfaceArbStrategy` | `quant_nanggroe/engine/strategies/archive/archive_vol_surface_arb.py` | Archive wrapper for vol_surface_arb strategy (pre-consolidation). |
| 47 | `ArchiveVolatilityArbitrageStrategy` | `quant_nanggroe/engine/strategies/archive/archive_volatility_arbitrage.py` | Archive wrapper for volatility_arbitrage strategy (pre-consolidation). |
| 48 | `ArchiveVolatilityRegimeStrategy` | `quant_nanggroe/engine/strategies/archive/archive_volatility_regime.py` | Archive wrapper for volatility_regime strategy (pre-consolidation). |
| 49 | `ArchiveVolatilitySellingStrategy` | `quant_nanggroe/engine/strategies/archive/archive_volatility_selling.py` | Archive wrapper for volatility_selling strategy (pre-consolidation). |
| 50 | `ArchiveVortexStrategy` | `quant_nanggroe/engine/strategies/archive/archive_vortex_strategy.py` | Archive wrapper for vortex_strategy strategy (pre-consolidation). |
| 51 | `ArchiveWilliamsRStrategy` | `quant_nanggroe/engine/strategies/archive/archive_williams_r.py` | Archive wrapper for williams_r strategy (pre-consolidation). |
| 52 | `ArchiveWoodiePivotStrategy` | `quant_nanggroe/engine/strategies/archive/archive_woodie_pivot.py` | Archive wrapper for woodie_pivot strategy (pre-consolidation). |
| 53 | `ArchiveWyckoffStrategy` | `quant_nanggroe/engine/strategies/archive/archive_wyckoff_strategy.py` | Archive wrapper for wyckoff_strategy strategy (pre-consolidation). |
| 54 | `ArchiveYieldCurveStrategy` | `quant_nanggroe/engine/strategies/archive/archive_yield_curve.py` | Archive wrapper for yield_curve strategy (pre-consolidation). |
| 55 | `MSNRStrategyFixed` | `quant_nanggroe/engine/strategies/archive/msnr_fixed.py` | MSNR v3: Support & Resistance mean-reversion + breakout with RSI filter. Uses price reaction at key levels with candlestick confir… |
| 56 | `QuarterlyTheoryStrategyFixed` | `quant_nanggroe/engine/strategies/archive/quarterly_fixed.py` | Fixed Quarterly Theory strategy with proper Strategy base inheritance. |
| 57 | `SMCStrategyFixed` | `quant_nanggroe/engine/strategies/archive/smc_fixed.py` | Fixed SMC Strategy with proper Strategy base inheritance. Correction: Inherit from Strategy instead of plain class. |

## Unregistered active-ish classes (10)

| # | Name | Class | File | Base | Why it matters |
|---:|---|---|---|---|---|
| 1 | `freqtrade_adapter` | `FreqtradeStrategyAdapter` | `quant_nanggroe/engine/strategies/freqtrade_adapter.py` | `Strategy` | Adapter freqtrade-style ke kontrak QNA; tidak terdaftar di registry. |
| 2 | `xgboost_alpha_ml` | `XGBoostAlphaMLStrategy` | `quant_nanggroe/engine/strategies/ml/strategies.py` | `Strategy` | ML return-regression; tidak terdaftar, tidak punya lifecycle admission. |
| 3 | `quantmuse_momentum` | `QuantmuseMomentumStrategy` | `quant_nanggroe/engine/strategies/quantmuse/builtin.py` | `StrategyBase` | Registry QuantMuse terpisah; bukan registry QNA. |
| 4 | `quantmuse_value` | `QuantmuseValueStrategy` | `quant_nanggroe/engine/strategies/quantmuse/builtin.py` | `StrategyBase` | Registry QuantMuse terpisah; bukan registry QNA. |
| 5 | `quantmuse_quality_growth` | `QuantmuseQualityGrowthStrategy` | `quant_nanggroe/engine/strategies/quantmuse/builtin.py` | `StrategyBase` | Registry QuantMuse terpisah; bukan registry QNA. |
| 6 | `quantmuse_multi_factor` | `QuantmuseMultiFactorStrategy` | `quant_nanggroe/engine/strategies/quantmuse/builtin.py` | `StrategyBase` | Registry QuantMuse terpisah; bukan registry QNA. |
| 7 | `quantmuse_mean_reversion` | `QuantmuseMeanReversionStrategy` | `quant_nanggroe/engine/strategies/quantmuse/builtin.py` | `StrategyBase` | Registry QuantMuse terpisah; bukan registry QNA. |
| 8 | `quantmuse_low_volatility` | `QuantmuseLowVolatilityStrategy` | `quant_nanggroe/engine/strategies/quantmuse/builtin.py` | `StrategyBase` | Registry QuantMuse terpisah; bukan registry QNA. |
| 9 | `quantmuse_sector_rotation` | `QuantmuseSectorRotationStrategy` | `quant_nanggroe/engine/strategies/quantmuse/builtin.py` | `StrategyBase` | Registry QuantMuse terpisah; bukan registry QNA. |
| 10 | `quantmuse_risk_parity` | `QuantmuseRiskParityStrategy` | `quant_nanggroe/engine/strategies/quantmuse/builtin.py` | `StrategyBase` | Registry QuantMuse terpisah; bukan registry QNA. |

Additional helper: `quant_nanggroe/engine/strategies/tradebobby_smc_scanner.py:TradeBobbySMCPatterns` is a scanner/helper, not a `Strategy` subclass. It is listed here only so it is not mistaken for a registered strategy.

## Parallel hierarchies / duplication signal

| # | Hierarchy | Location | Contract | Runtime status |
|---:|---|---|---|---|
| 1 | Canonical registry | `engine/strategies/` | `Strategy.generate_signal() -> StrategySignal`; `required_indicators` guard | 115 names; main admission surface |
| 2 | LiveEngine local strategies | `quant_nanggroe/live_engine.py:197-299` | local `Strategy.analyze() -> str` | 5 classes wired into `LiveEngine`; bypasses `StrategySignal` and indicator guard |
| 3 | NumPy-native implementations | `quant_nanggroe/strategies/_*_impl.py` | `.analyze() -> dict` | 4 classes used by `live_engine.py`; not registry-registered |
| 4 | Archive | `engine/strategies/archive/` | `Strategy.generate_signal()` | 57 classes; opt-in only |
| 5 | QuantMuse | `engine/strategies/quantmuse/` | `StrategyBase` + separate registry | 8 classes; not QNA registry |
| 6 | ML | `engine/strategies/ml/strategies.py` | `Strategy` subclass | 1 class; unregistered |

## Legacy shims (no new strategy)

- `quant_nanggroe/engine/strategy/strategies/`: pure re-export/alias shims; no new classes (`BaseStrategy = Strategy`).
- `quant_nanggroe/strategies/`: 4 shims plus the 4 NumPy-native implementations above.
- `quant_nanggroe/engine/strategies/_df_signal_adapter.py:DFStrategyAdapter`: mixin bridging `generate_signals(df)`; not a standalone strategy.
- `quant_nanggroe/engine/strategies/quantmuse/base.py:StrategyBase`: separate base class, not the canonical `Strategy`.

## Explicitly not trading strategies

`RetryStrategy` (`engine/correction.py:189`), `TWAPStrategy`/`VWAPStrategy`/`AdaptiveStrategy` (`engine/execution/almgren_chriss.py:145,157,170`), `OptionStrategy` (`engine/options/strategies.py:121`), `RegimeStrategyFilter` (`engine/regime/strategy_filter.py:33`), `RegimeStrategyMap`/`RegimeStrategySelector` (`engine/regime/strategy_selector.py:17,82`), shadow-codegen/extractor classes, `SignalAdapter` subclasses, `TradingAdapter` classes, and test doubles. They are execution/selection/adaptation machinery, not signal producers.

## Reproduction

```bash
cd C:/qna_main
env -u QNA_LIVE_TRADING PYTHONPATH=. .venv/Scripts/python.exe - <<'PY'
import logging; logging.disable(logging.CRITICAL)
from quant_nanggroe.engine.strategies.registry import StrategyRegistry
names = sorted(StrategyRegistry.list_strategies())
print(len(names)); print("\n".join(names))
PY
```

Archive count is `ls quant_nanggroe/engine/strategies/archive/*.py | wc -l` = 59 files, of which 57 define one `Strategy` subclass and `archive_wrappers.py` defines none.

## Risk statement

- Registration is not admission. No strategy here is promoted to PAPER or LIVE by this document.
- No performance claim is made. Existing walk-forward evidence is a measured fail: `plan/reports/T13_WALK_FORWARD_V2_MEASURED.md`, `plan/reports/WF_T12_2.md`.
- Capital remains **NO-GO** until `CANONICAL.md` admission gates pass on reproducible evidence and the founder authorizes the account and amount.
