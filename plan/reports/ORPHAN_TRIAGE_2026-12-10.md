# Python Orphan Candidate Triage — 2026-12-10

**Current result: 45 candidates.** Generated from `python scripts/find_orphans.py --orphans`. The analyzer accounts for relative imports, package re-exports, strategy/agent registries, string-keyed dispatch, lazy package loaders, and pytest discovery.

**Disposition:** all entries remain **UNREVIEWED — RETAIN**. A static orphan is not a deletion verdict. Each module must be checked against public API intent, CLI/operator use, config-driven loading, plugin/extension hooks, deployment manifests, tests, and external consumers. Wire with explicit registration/import and integration tests if intended to be live; otherwise archive with provenance and update consumers.

## `quant_nanggroe/agents/browser.py`

- Lines: 284
- Top-level definitions: BrowserPage, BrowserAgent
- Module docstring: Browser agent – web automation with stealth capabilities.  Provides stealth navigation, content extraction, form filling, and screenshot capture using anti-detection techniques.
- Disposition: **UNREVIEWED — retain.**

## `quant_nanggroe/agents/coder.py`

- Lines: 355
- Top-level definitions: CodeArtifact, CoderAgent
- Module docstring: Coder agent – code generation, review, and VCS integration.  Supports generating code from specifications, performing security-focused code reviews, automated test generation, and VCS operations (commit, PR).
- Disposition: **UNREVIEWED — retain.**

## `quant_nanggroe/agents/debate_engine.py`

- Lines: 97
- Top-level definitions: Signal, AgentOpinion, RiskMetrics, RiskManager, DebateResult, DebateEngine
- Module docstring: TradingAgents-inspired multi-agent debate engine with risk management.
- Disposition: **UNREVIEWED — retain.**

## `quant_nanggroe/agents/gold_trader.py`

- Lines: 66
- Top-level definitions: GoldSignal, GoldTrader
- Module docstring: AI-XAUUSD-Trading inspired gold trading agent.
- Disposition: **UNREVIEWED — retain.**

## `quant_nanggroe/agents/marketplace.py`

- Lines: 29
- Top-level definitions: AgentListing, AgentMarketplace
- Module docstring: AI-Trader inspired agent marketplace for signal trading.
- Disposition: **UNREVIEWED — retain.**

## `quant_nanggroe/agents/planner.py`

- Lines: 268
- Top-level definitions: PlannerAgent
- Module docstring: Planning agent – MetaGPT SOP-driven task decomposition.  Implements Standard Operating Procedure (SOP) driven planning: match a task to an SOP template, break it down into pipeline stages, construct a dependency graph, and estimate timelines.
- Disposition: **UNREVIEWED — retain.**

## `quant_nanggroe/agents/protocols.py`

- Lines: 49
- Top-level definitions: ProtocolMessage, ProtocolAdapter, MCPAdapter
- Module docstring: AgenticTrading-inspired protocol abstractions.
- Disposition: **UNREVIEWED — retain.**

## `quant_nanggroe/agents/telegram_bot.py`

- Lines: 198
- Top-level definitions: SignalResult, TelegramSignalBot, parse_command, validate_asset, analyze_and_signal
- Module docstring: Telegram Signal Bot — autonomous trading signal delivery.  Based on: - CuanbotSimflow.json: ParseCommand → AssetValidator → Analysis → Response - n8n trading pipeline: Telegram output node - RavenPack sentiment analysis for signal enhancement
- Disposition: **UNREVIEWED — retain.**

## `quant_nanggroe/agents/voice.py`

- Lines: 318
- Top-level definitions: VoiceSession, VoiceAgent
- Module docstring: Voice agent – speech-to-text, text-to-speech, and voice commands.  Provides transcription (STT), synthesis (TTS), language detection, and voice command interpretation for multi-modal agent interactions.
- Disposition: **UNREVIEWED — retain.**

## `quant_nanggroe/data/correlation_provider.py`

- Lines: 264
- Top-level definitions: _close_prices, correlation_matrix, currency_strength_meter, sector_heatmap, full_report, demo
- Module docstring: Correlation, currency strength, sector heatmap — all from yfinance.  Standalone provider (not a DataProvider subclass) that computes: - Rolling correlation matrix for all traded symbols - Currency strength meter from 8 major forex pairs - Sector performance heatmap from SPDR sector ETFs
- Disposition: **UNREVIEWED — retain.**

## `quant_nanggroe/database/alembic/versions/001_initial_schema.py`

- Lines: 204
- Top-level definitions: upgrade, downgrade
- Module docstring: initial_schema — all 7 tables  Revision ID: 001_initial Revises: None Create Date: 2025-06-11 00:00:00.000000
- Disposition: **UNREVIEWED — retain.**

## `quant_nanggroe/database/signal_repository.py`

- Lines: 249
- Top-level definitions: SignalRepository, get_signal_repo
- Module docstring: Trading Signal Repository — unified persistence layer for QNA signals.  Replaces ad-hoc JSON file persistence in autonomous.py and trade_lifecycle.py. Provides CRUD + migration helpers so existing JSON stores can be imported without data loss.  Usage:     from quant_nanggroe.database.signal_repository import SignalRepository     repo = SignalRepository()     repo.save(signal_id="...", symbol="EURU
- Disposition: **UNREVIEWED — retain.**

## `quant_nanggroe/engine/api/ws/market_stream.py`

- Lines: 179
- Top-level definitions: _validate_token, _validate_symbol, _error_payload, market_stream, risk_stream, portfolio_stream, _build_payload, _risk_payload, _portfolio_payload
- Module docstring: Minimal FastAPI WebSocket router stub for live streaming.  Fail-closed rules: - Reject unknown topics. - Reject invalid symbols. - Reject unauthenticated clients when a token secret is configured. - On any handler error, send a sentinel error payload and close.
- Disposition: **UNREVIEWED — retain.**

## `quant_nanggroe/engine/backtest/qlib_backtest_adapter.py`

- Lines: 130
- Top-level definitions: QlibBacktestError, run_qlib_backtest, _run_qna_backtest
- Module docstring: Qlib backtest adapter for QNA.  Converts QNA OHLCV/trade records into Qlib-compatible structures and back. Uses QNA BacktestEngine when Qlib is unavailable.
- Disposition: **UNREVIEWED — retain.**

## `quant_nanggroe/engine/backtest/quantmuse_backtest.py`

- Lines: 81
- Top-level definitions: QuantMuseBacktestError, run_quantmuse_backtest
- Module docstring: QuantMuse backtest adapter for QNA.  Converts QNA bar data to QuantMuse DataFrame contract, invokes QuantMuse backtest path, and converts results into QNA BacktestReport.
- Disposition: **UNREVIEWED — retain.**

## `quant_nanggroe/engine/causal/lead_lag.py`

- Lines: 107
- Top-level definitions: LeadLagType, AssetClass, FuturesSpotPair, FuturesLeadLagMatrix
- Module docstring: (none)
- Disposition: **UNREVIEWED — retain.**

## `quant_nanggroe/engine/causal/master_engine.py`

- Lines: 582
- Top-level definitions: MasterQuantNanggroeEngine
- Module docstring: MasterQuantNanggroeEngine — Causal Macro, Intermarket, SMT, COT & SMC Execution Engine.  Embedded from Riset_QNA.md — Master Blueprint & Master Document Riset Kuantitatif Komprehensif. Synthesizes the 4 phases into one integrated quantitative engine:    FASE 1 — Causal & Macro Engine (CKG + MSI)   FASE 2 — Dynamic Regime & Intermarket (Lead-Lag + SMT + Macro Weather + COT)   FASE 3 — Strategy Cont
- Disposition: **UNREVIEWED — retain.**

## `quant_nanggroe/engine/causal/smt_alert_system.py`

- Lines: 406
- Top-level definitions: _pair_key, SMTPairAlertState, SMTAlertSystem, get_smt_alert_system
- Module docstring: SMT Alert System — Real-Time Divergence Monitor with Telegram Alerts =====================================================================  Monitors all correlated pairs (GC1!/SI1!, ES1!/NQ1!, etc.) via SMTDivergenceDetector, fetches live price data via CMEPriceProvider, and sends Telegram alerts when |z-score| exceeds the divergence threshold.  Architecture:     - Runs in a background daemon thre
- Disposition: **UNREVIEWED — retain.**

## `quant_nanggroe/engine/causal/thesis_guard.py`

- Lines: 154
- Top-level definitions: ThesisStatus, InvalidatorType, ThesisState, MacroTrigger, ThesisDriftGuard
- Module docstring: (none)
- Disposition: **UNREVIEWED — retain.**

## `quant_nanggroe/engine/data/financepy_fetchers.py`

- Lines: 70
- Top-level definitions: normalize_ohlcv, to_financepy_market_data
- Module docstring: (none)
- Disposition: **UNREVIEWED — retain.**

## `quant_nanggroe/engine/data/qlib_dataset_adapter.py`

- Lines: 57
- Top-level definitions: QlibDatasetError, QlibDatasetAdapter
- Module docstring: Qlib dataset adapter for QNA.  Translates QNA bar/feature inputs into a schema Qlib-like handlers accept, without requiring Qlib binary formats or Cython kernels.
- Disposition: **UNREVIEWED — retain.**

## `quant_nanggroe/engine/data/quantmuse_fetchers.py`

- Lines: 64
- Top-level definitions: QuantMuseFetcherError, QuantMuseBinanceFetcher
- Module docstring: QuantMuse fetcher bridge for QNA.  Thin wrappers around QuantMuse data fetchers with optional dependency gates. Normalizes output to QNA OHLCV schema.
- Disposition: **UNREVIEWED — retain.**

## `quant_nanggroe/engine/execution/algo_execution.py`

- Lines: 110
- Top-level definitions: SliceOrder, TWAPExecutionEngine, VWAPExecutionEngine
- Module docstring: Algorithmic Execution Engine — TWAP & VWAP Order Slicing.  Provides institutional execution algorithms to slice large orders over time or volume profiles, minimizing market impact and slippage.
- Disposition: **UNREVIEWED — retain.**

## `quant_nanggroe/engine/execution/rl_execution.py`

- Lines: 187
- Top-level definitions: ExecutionMode, Slice, ExecutionPlan, AdaptiveExecutionEngine
- Module docstring: (none)
- Disposition: **UNREVIEWED — retain.**

## `quant_nanggroe/engine/ml/feature_engineer.py`

- Lines: 364
- Top-level definitions: validate_no_leakage, FeatureCategory, FeatureConfig, FeatureEngineer
- Module docstring: Feature Engineer — Feature engineering from factor library.  Creates technical, fundamental, sentiment, and macro features for ML models with feature selection and importance analysis.
- Disposition: **UNREVIEWED — retain.**

## `quant_nanggroe/engine/ml/model_manager.py`

- Lines: 307
- Top-level definitions: ModelStatus, ModelInfo, TrainingResult, InferenceResult, ModelManager
- Module docstring: Model Manager — Model registration, versioning, training, and inference.  Manages the lifecycle of ML models: - Model registration and versioning - Training pipeline - Inference pipeline - Model health monitoring
- Disposition: **UNREVIEWED — retain.**

## `quant_nanggroe/engine/online/qlib_online_adapter.py`

- Lines: 91
- Top-level definitions: QlibOnlineError, QlibOnlineAdapter
- Module docstring: Qlib online inference adapter for QNA.  Adapts Qlib `OnlineManager` concepts to QNA rolling inference workflow. Provides prepare/get-signals hooks compatible with QNA live engine.
- Disposition: **UNREVIEWED — retain.**

## `quant_nanggroe/engine/portfolio/covariance_risk.py`

- Lines: 105
- Top-level definitions: CovarianceRiskOptimizer
- Module docstring: Portfolio Covariance & Risk Parity Engine.  Computes multi-asset covariance matrices, portfolio volatility, Ledoit-Wolf shrinkage, and Risk Parity position weights to manage multi-asset portfolio risk.
- Disposition: **UNREVIEWED — retain.**

## `quant_nanggroe/engine/portfolio/risk_budget.py`

- Lines: 89
- Top-level definitions: _validate_covariance, risk_budget_weights
- Module docstring: Risk Budgeting Engine with Near-Singular Covariance Guard.  Allocates capital proportional to user-defined risk budgets while guarding against ill-conditioned covariance matrices.
- Disposition: **UNREVIEWED — retain.**

## `quant_nanggroe/engine/portfolio/risk_parity_native.py`

- Lines: 250
- Top-level definitions: hrp_weights, _get_quasi_diag, _recursive_bisection, inv_vol_weights, erc_weights
- Module docstring: Risk Parity Portfolio — native HRP + Equal Risk Contribution.  Allocates capital across strategies so each contributes EQUAL RISK, not equal capital. Prevents one high-vol strategy from dominating PnL.  Algorithms:     - HRP (Hierarchical Risk Parity): scipy clustering → quasi-diagonal →       bisection. Correlation-aware.     - ERC (Equal Risk Contribution): least-squares on wᵢ·(Σw)ᵢ against the 
- Disposition: **UNREVIEWED — retain.**

## `quant_nanggroe/engine/pricing/financepy_curves.py`

- Lines: 74
- Top-level definitions: FinancepyCurveError, FinancepyCurveAdapter, FinancepySurfaceAdapter
- Module docstring: FinancePy curve/surface adapters for QNA.  Thin wrappers around FinancePy market curves/surfaces with optional dependency gate.
- Disposition: **UNREVIEWED — retain.**

## `quant_nanggroe/engine/risk/optim/pyportfolioopt_adapter.py`

- Lines: 87
- Top-level definitions: PortfolioOptimizationError, _ensure_series, efficient_frontier, hierarchical_risk_parity, discrete_allocation
- Module docstring: PyPortfolioOpt adapter for QNA.  Wraps: - EfficientFrontier - HRPOpt - BlackLittermanModel - DiscreteAllocation  All public methods accept/return QNA-native shapes: - expected_returns: pd.Series indexed by symbol - cov_matrix: pd.DataFrame indexed by symbol - weights: dict[symbol, float] - prices: pd.DataFrame
- Disposition: **UNREVIEWED — retain.**

## `quant_nanggroe/engine/risk/quantmuse_risk.py`

- Lines: 117
- Top-level definitions: QuantMuseRiskError, QuantMuseRiskAdapter
- Module docstring: QuantMuse risk metrics adapter for QNA.  Computes VaR/CVaR/drawdown with optional QuantMuse delegation. If QuantMuse is unavailable, uses pure-Python implementations.
- Disposition: **UNREVIEWED — retain.**

## `quant_nanggroe/engine/shadow/account.py`

- Lines: 370
- Top-level definitions: PositionSide, Position, TradeRecord, PerformanceMetrics, ShadowAccount
- Module docstring: Shadow Account — Virtual trading account with P&L tracking.  Simulates a trading account for strategy validation before live deployment. Tracks positions, P&L, and computes performance metrics.  Ported from Vibe-Trading/agent/src/shadow_account/models.py
- Disposition: **UNREVIEWED — retain.**

## `quant_nanggroe/engine/shadow/codegen.py`

- Lines: 370
- Top-level definitions: GeneratedCode, StrategyCodeGen
- Module docstring: Strategy Code Generator — Generate strategy code from templates.  Generates executable Python strategy code from structured strategy definitions. Includes safe execution sandbox and strategy validation.  Ported from Vibe-Trading/agent/src/shadow_account/codegen.py
- Disposition: **UNREVIEWED — retain.**

## `quant_nanggroe/engine/strategies/quantmuse/loader.py`

- Lines: 26
- Top-level definitions: load_quantmuse_strategies
- Module docstring: QuantMuse strategy loader for QNA.  Original: ``QuantMuse/data_service/strategies/loader.py:1`` License: MIT  This loader wires QNA-native QuantMuse ports into the live registry without importing QuantMuse modules directly. It also preserves compatibility imports for code that expects ``quant_nanggroe.engine.strategies.quantmuse.loader`` to expose ``load_quantmuse_strategies``.
- Disposition: **UNREVIEWED — retain.**

## `quant_nanggroe/engine/visualization/charts.py`

- Lines: 54
- Top-level definitions: ChartFactory
- Module docstring: (none)
- Disposition: **UNREVIEWED — retain.**

## `quant_nanggroe/hedge_fund/multipair.py`

- Lines: 342
- Top-level definitions: compute_atr, calc_lot, log_trade, run_signal_on_pair, evaluate_all_pairs, execute_best, run_multipair_cycle
- Module docstring: Multi-Pair Hedge Fund Executor Scan ALL valid pairs → run Wyckoff + MeanReversion → rank → execute best signal Logs all activity to data/trades.csv  Packaged version of trading/hedge_fund_multipair.py for QNA integration. Imports support tools from the local ``tools`` subpackage.
- Disposition: **UNREVIEWED — retain.**

## `quant_nanggroe/hedge_fund/tools/multi_pair_scanner.py`

- Lines: 285
- Top-level definitions: _initialize_mt5, format_pair_table, live_scan, margin_for_lot, spread_in_pips, _is_forex, scan_all_pairs
- Module docstring: multi_pair_scanner.py — Live MT5 Pair Scanner for Valetax Scans all available pairs, checks spreads, trade mode, margin requirements. Uses live market data from MetaTrader 5.  Live scan executed: 2026-07-19 (Sunday — Forex open window) Server: ValetaxIntl-Live2 | Account: 372044706 (Demo QNA) | Leverage: 1:2000 Status: ALL 53 pairs fully ENABLED (both buy & sell) as of last live check
- Disposition: **UNREVIEWED — retain.**

## `quant_nanggroe/hedge_fund/utils/data_cache.py`

- Lines: 151
- Top-level definitions: _Bucket, DataCache
- Module docstring: Shared OHLCV data cache — single source of market data for all signal providers.  Prevents N redundant MT5/yfinance calls when 200+ providers all request the same symbol. Cache is per-session (in-memory dict) with configurable TTL.  Usage:     from quant_nanggroe.hedge_fund.utils.data_cache import DataCache     cache = DataCache()     df = cache.get("EURUSD", count=100, tf=15)
- Disposition: **UNREVIEWED — retain.**

## `quant_nanggroe/research/expansion_data.py`

- Lines: 33
- Top-level definitions: none detected
- Module docstring: (none)
- Disposition: **UNREVIEWED — retain.**

## `quant_nanggroe/research/lers_research.py`

- Lines: 529
- Top-level definitions: Bar, FeatureRow, Event, true_range, atr_series, swing_levels, pre_event_state, momentum_series, detect_events, datetime_hour, label_events, cond_prob, mean, welch_t, corr, bonferroni_alpha, evaluate, _fmt, _verdict, to_records, evaluate_walk_forward
- Module docstring: LERS research apparatus — build the thing that can FALSIFY the framework.  WHY THIS FILE EXISTS -------------------- `quant_nanggroe/engine/lers_engine.py` (95 lines) already claims to implement LERS. It does not. It returns `pr, pc = 0.3, 0.7` as hardcoded literals (lines 84 and 88) — no data influences those numbers. It takes `structure_shift: bool = False` as a caller-asserted input rather than
- Disposition: **UNREVIEWED — retain.**

## `quant_nanggroe/security/credential_inference.py`

- Lines: 468
- Top-level definitions: ExchangeType, CredentialCheck, CredentialInference
- Module docstring: Smart Credential Detection — Infer exchange/broker from API key format.  Provides utilities for detecting which exchange or broker an API key belongs to, validating credential completeness, and testing credential validity via read-only operations.  Features -------- * Detect exchange/broker from API key format * Validate credential completeness (key + secret + optional passphrase) * Test credentia
- Disposition: **UNREVIEWED — retain.**

## `quant_nanggroe/security/credential_manager.py`

- Lines: 320
- Top-level definitions: ServiceDef, ServiceStatus, CredentialManager
- Module docstring: Credential Manager — single source of truth for all external service credentials.  Loads secrets from environment variables (QNAI_* convention) and encrypted .env, maps them to the right config/connector locations, and reports which services are configured vs missing.  Existing security modules this builds on:   - KeyVault        (keyvault.py)    — env-only secret loader   - EncryptedStore  (encry
- Disposition: **UNREVIEWED — retain.**

## `quant_nanggroe/security/encryption.py`

- Lines: 158
- Top-level definitions: _is_test_env, _get_fernet, EncryptedStore
- Module docstring: Encryption at rest — Fernet-based symmetric encryption for sensitive data.  Provides EncryptedStore for encrypting/decrypting files and values using Fernet (AES-128-CBC with HMAC-SHA256).  Only encrypts when the QNAI_ENCRYPTION_KEY environment variable is set.  Without the key, encrypt/decrypt raise (fail-closed) except in test env (PYTEST_CURRENT_TEST / QNA_ENV=test) where they pass through with 
- Disposition: **UNREVIEWED — retain.**

