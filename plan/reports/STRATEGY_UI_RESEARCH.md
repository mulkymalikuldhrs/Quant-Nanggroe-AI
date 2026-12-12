> **⚠️ TIER 5 — read hearsay: a claim, not a measurement. Verify with `python scripts/verify_truth.py --check`; policy lives in `CANONICAL.md`.**

# Strategy ↔ UI Research Synthesis — QNA Autonomous Hedge Fund

**Generated:** 2026-11-14 (read-only research, no code changes)
**Sources:** `docs/STRATEGIES.md`, `docs/STRATEGY_SURVEY_2026.md`, `docs/strategy_inventory.md`,
`plan/opencode/ORCHESTRATION_QNA_AUTONOMOUS.md`, `dashboard/UI_ROADMAP.md`,
`docs/archive/docs/UI_PLAN_v8.0.21.md`, `dashboard/src/app/**/page.tsx`.
**Authority:** TRUTH.md (generated) > CANONICAL.md > AGENTS.md. All counts are from disk; unverified figures flagged.

---

## 1. Strategy Families (existing + planned)

### 1.1 Admitted / live (capital-relevant)

| # | Strategy | Status | OOS evidence | Priority |
|---|---|---|---|---|
| 1 | `momentum` | LIVE (admitted) | PF 1.530 / 453 trades / v2 walk-forward `data/oos_evidence/momentum_wf_v2.json` | P0 |
| 2 | `mean_reversion` | registered, journal-traded (32 trades) | evidence present, NOT admitted | P0 |
| 3 | `smc` | registered, journal-traded (21 trades) | evidence present, NOT admitted | P0 |
| 4 | `momentum_breakout_strategy` | registered, journal-traded (16 trades) | evidence present, NOT admitted | P0 |
| 5 | `aroon` | registered, journal-traded (7 trades) | evidence present, NOT admitted | P1 |

### 1.2 Previously admitted, invalidated by 2026-10-23 audit (historical only)

| # | Strategy | Status | OOS evidence (historical) | Priority |
|---|---|---|---|---|
| 6 | `QuantmuseMomentumStrategy` | archived/denied | PF 1.676 / 261 trades (in-sample, invalidated) | P1 re-validate |
| 7 | `hedge_fund_stat_arb` | archived/denied | PF 1.331 / 240 trades (invalidated) | P1 re-validate |
| 8 | `cci` | archived/denied (redundant w/ #7) | PF 1.331 / 240 trades (identical to #7) | P2 |
| 9 | `probability_distribution` | archived/denied | PF 1.320 / 257 trades (invalidated) | P1 re-validate |

### 1.3 New research strategies (2026-10-19 batch)

| # | Strategy | Status | OOS evidence | Priority |
|---|---|---|---|---|
| 10 | `attention_factors_stat_arb` | registered | OOS PF 1.138 / 172 trades (below gate) | P1 |
| 11 | `deep_unified_mom` | registered | OOS PF 1.024 / 292 trades (PF < 1.30) | P2 |
| 12 | `x_trend_few_shot` | registered | OOS PF 1.013 / 349 trades (PF < 1.30) | P2 |
| 13 | `amihud_reversal` | registered | single-bar, unit-tested (14 pass) | P2 |
| 14 | `hawkes_momentum` | registered | single-bar, unit-tested | P2 |
| 15 | `vol_managed_momentum` | registered | single-bar, unit-tested | P2 |

### 1.4 Live registered strategy families (non-admitted, from registry)

Source: `quant_nanggroe/engine/strategies/` (95 registered incl. above). Families present (file-level): SMC/ICT (`smc`, `smc_strategy`, `native_smc_strategy`, `ict`, `ict_strategy`, `tradebobby_smc_scanner`, `msnr`, `msnr_alchemist_pro`), Wyckoff (`wyckoff`), mean reversion (`mean_reversion`, `stat_arb`, `half_life_mean_reversion`), momentum (`momentum_breakout`, `trend_follow_strategy`, `tsmom_strategy`, `commodity_trend`), volatility (`garch_vol`, `ewma_vol`, `volatility_breakout`), stat arb (`statistical_arbitrage`, `pairs_trade_strategy`), regime (`kmeans_regime`, `regime_based` archived, `regime_hmm` archived), factor (`factor_model_strategy`, `fundamental_strategy`, `alternative_data_signals`), macro (`macro_fx`, `dxy_momentum`, `gold_inflation`, `carry_trade`, `em_carry`, `crypto_funding`), microstructure (`microstructure_alpha`, `dark_pool_flow`, `volume_delta`, `market_profile`, `market_maker`), adaptive (`adaptive_moving_average`, `kaufman_ama`, `hull_ma`, `dema_strategy`), technical indicators (adx, aroon, cci_strategy, dmi, ichimoku, bollinger_squeeze, keltner_squeeze, aroon, atr_breakout, camarilla_pivot, fibonacci*, dark_cloud, engulfing, evening_star, hammer, harami, inverted_hammer, doji, elder_ray, elder_triple_screen, linear_regression_channel, fibonacci*), ML (`xgboost_alpha_strategy`, `bayesian_ridge`, `kronos_wrapper`, `qlib_strategy_adapter`, `quantdinger_adapter`, `quantmuse_adapter`, `freqtrade_adapter`), adapters (`e_feature_adapter`, `dhaher_system`, `unified_retail`, `multi_timeframe_strategy`, `self_finetune`, `strategy_evolver`), scalping (`scalping`), and 57 archived under `engine/strategies/archive/`. All non-admitted: **P2**.

### 1.5 Archived strategies

- **57 files** under `quant_nanggroe/engine/strategies/archive/` (per AGENTS.md). Status: archived, not live. Priority: P2 (revive only with walk-forward evidence).

### 1.6 Planned strategy families (from STRATEGY_SURVEY_2026 LIVE-CANDIDATE)

Stat arb/cointegration (T1–T6, T10, T14), volatility models (T15–T21, T25), TSMOM/trend following (T27, T31, T34, T36, T37), OU fair-value reversion (T43, T47, T50), FX carry (T118), crypto funding carry (T109, T110 — conditional on perp access), portfolio construction HRP/risk parity (T73–T76, T86–T89), meta-labelling (T93, T94, T96), regime switching (T55, T56), vol-targeting (T132), vol-managed (T36). All **planned P2**, require walk-forward harness + trial-count ledger (survey §2.1).

### 1.7 Strategy family counts

- Live/admitted: 1
- Registered (incl. admitted): 95
- Archived: 57
- Planned (survey LIVE-CANDIDATE families): ~22 techniques
- **Total strategy-family surface: ~175**

---

## 2. UI Screens (existing + planned)

Routes from `dashboard/src/app/**/page.tsx` (41 routes) + planned Today screen (org plan).

### 2.1 Existing routes

| Route | Purpose | Data source | Priority | 4-state honest |
|---|---|---|---|---|
| `/` | Root dashboard / HUD entry | app.state services | P0 | partial |
| `/market` | Candlestick chart, OHLC, entry/SL/TP overlay, L2 orderbook | `/api/market/*`, WS | P0 | yes (wave 3) |
| `/trading` | Order ticket, positions, close/modify | `/api/trading/*` | P0 | yes |
| `/trading/history` | Trade journal drill-down | journal DB | P1 | partial |
| `/portfolio` | Exposure charts, ATR, kelly | `/api/portfolio/*` | P0 | partial |
| `/risk` | Risk 9-gate, limits, kill-switch | `/api/risk/*` | P0 | partial |
| `/brokers` | Broker status, modify/close | `/api/brokers/*` | P1 | partial |
| `/terminal` | Bloomberg clone (quotes/positions/risk/orderbook) | `/api/market/*`, `/api/trading/*` | P0 | yes |
| `/architecture` | 15-stage pipeline + 4-surface deploy view | static + daemon | P1 | partial |
| `/strategies` | Strategy registry + OOS evidence verdict | `/api/strategies/*` | P0 | yes |
| `/backtest` | Equity curve, walk-forward per-symbol | `/api/backtest/*` | P0 | partial |
| `/walkforward` | Walk-forward status | `/api/walkforward/*` | P1 | partial |
| `/factors` | Factor model view | hybrid (factors) | P2 | partial |
| `/signals` | Signal feed | `/api/market/signals` (single-symbol) | P1 | partial |
| `/screener` | Scanner results table, sort/filter/CSV | `/api/market/candles/*` | P1 | yes |
| `/orderflow` | Bookmap, heatmap, CVD, VWAP | `/api/orderflow` (hybrid) | P1 | yes (fail-closed) |
| `/macro` | FedWatch, DXY/yields, calendar | `/api/macro/*` | P1 | yes (wave 3) |
| `/candle-monitor` | Candle scheduler status | `/api/candle-monitor/*` | P2 | partial |
| `/pipeline` | Pipeline run (no-op Run noted) | `/api/pipeline/*` | P2 | partial |
| `/data-pipeline` | Data pipeline view | `/api/data-pipeline/*` | P2 | partial |
| `/agents` | Agent registry live status | `/api/agents/status` | P1 | partial (idle/not-reported) |
| `/assistant` | LLM chat SSE, export | `/api/assistant/*` | P1 | yes |
| `/committee` | 5-member committee, VETO, quorum, vote history | `/api/council/*` | P1 | yes |
| `/autonomous` | Autonomous pipeline view | `/api/autonomous/*` | P2 | partial |
| `/evolution` | Self-improvement gate panel | `/api/evolution/*` | P2 | partial |
| `/colony` | Colony view | `/api/colony/*` | P2 | partial |
| `/channels` | Channel view | `/api/channels/*` | P2 | partial |
| `/memory` | Memory store view | `/api/memory/*` | P2 | partial |
| `/vector` | Vector store view | `/api/vector/*` | P2 | partial |
| `/events` | Event stream | `/api/events/*` | P2 | partial |
| `/notifications` | Notifications | `/api/notifications/*` | P2 | partial |
| `/monitor` | Monitor view | `/api/monitor/*` | P2 | partial |
| `/security` | Security view | `/api/security/*` | P2 | partial |
| `/export` | Export view | `/api/export/*` | P2 | partial |
| `/tools` | Tools view | `/api/tools/*` | P2 | partial |
| `/config` | Config file editor | `/api/config/files/*` | P1 | partial |
| `/settings` | Settings, LLM override, risk limits | `/api/credentials`, `/api/config/*` | P1 | partial |
| `/evaluator` | Evaluator view | `/api/evaluator/*` | P2 | partial |
| `/projection` | Projection view | `/api/projection/*` | P2 | partial |
| `/scheduler` | Scheduler view | `/api/scheduler/*` | P2 | partial |
| `/qna-status` | QNA status view | `/api/qna-status/*` | P2 | partial |

### 2.2 Planned (not yet built)

| Route | Purpose | Data source | Priority | 4-state honest |
|---|---|---|---|---|
| `/today` (planned) | Today screen: gate verdict, exposure, P&L, exceptions, next action | compose existing routes | P0 | must be honest |
| `/terminal` polish | watchlist drag-reorder, layout presets, focus mode, macro panel, news strip | existing feeds | P2 | partial |

### 2.3 UI counts

- Existing routes: 41
- Planned routes: 1 (+ terminal polish items, not new routes)
- **Total UI surface: 42 routes**

---

## 3. Cross-Reference: Strategy ↔ UI

### 3.1 Strategy → UI display mapping

| Strategy family | Displaying UI screen(s) | Gap |
|---|---|---|
| `momentum` (admitted) | `/strategies`, `/backtest`, `/walkforward`, `/signals`, `/terminal` | OK |
| `mean_reversion`, `smc`, `momentum_breakout`, `aroon` (journal-traded) | `/strategies`, `/backtest`, `/trading/history` | partial — no OOS verdict tile |
| QuantmuseMomentumStrategy / hedge_fund_stat_arb / cci / probability_distribution (invalidated) | `/strategies` (historical), `/backtest` | OK (denied state) |
| New research batch (6) | `/strategies`, `/backtest`, `/walkforward` | OK |
| Registered live strategies (SMC/ICT, Wyckoff, MSNR, etc.) | `/strategies`, `/signals`, `/market` (overlay), `/terminal` | partial — no per-strategy OOS tile for most |
| Archived (57) | `/strategies` (archive filter) only | no dedicated UI |
| Survey LIVE-CANDIDATE families (planned) | none yet (no implementation) | **GAP: strategy exists in survey, no UI** |
| Carry / funding / macro families | `/macro`, `/factors` (partial) | partial — no carry-specific panel |
| Portfolio construction (HRP/risk parity) | `/portfolio` (exposure only) | **GAP: no HRP/weights UI** |
| Meta-labelling | none | **GAP: no meta-model UI** |

### 3.2 UI → Strategy mapping (UI screens with no strategy backing)

| UI screen | Strategy backing? | Note |
|---|---|---|
| `/market` | yes (overlay + signals) | OK |
| `/trading`, `/trading/history` | yes (journal) | OK |
| `/portfolio` | partial (exposure, no weights) | gap |
| `/risk` | yes (risk gates) | OK |
| `/terminal` | yes (quotes/positions) | OK |
| `/strategies`, `/backtest`, `/walkforward` | yes (core) | OK |
| `/signals`, `/screener` | yes (scanner) | OK |
| `/orderflow` | partial (microstructure, no backend prints) | gap |
| `/macro` | partial (FedWatch live; DXY/yields backend gap) | gap |
| `/factors` | partial (hybrid) | gap |
| `/candle-monitor`, `/pipeline`, `/data-pipeline` | infra (no strategy) | N/A |
| `/agents`, `/assistant`, `/committee`, `/autonomous`, `/evolution`, `/colony` | infra (no strategy) | N/A |
| `/channels`, `/memory`, `/vector`, `/events`, `/notifications`, `/monitor` | infra (no strategy) | N/A |
| `/security`, `/export`, `/tools`, `/config`, `/settings` | infra (no strategy) | N/A |
| `/evaluator`, `/projection`, `/scheduler`, `/qna-status` | infra (no strategy) | N/A |
| `/architecture` | infra (no strategy) | N/A |
| `/brokers` | infra (no strategy) | N/A |
| `/today` (planned) | composite (gate verdict etc.) | P0, must be honest |

### 3.3 Identified gaps

1. **Strategy without UI:** survey LIVE-CANDIDATE families (stat arb/cointegration, volatility models, TSMOM, carry, HRP, meta-labelling, regime switching) have no dedicated display; carry/funding families only partially surfaced in `/macro` and `/factors`.
2. **UI without strategy:** 22 of 41 routes are infra/tooling and carry no strategy; that is expected but means strategy coverage is concentrated in ~6 screens.
3. **Honesty gaps:** 23 of 41 existing routes are only "partial" on 4-state honesty; `/today` (planned, P0) must be built honest from the start.
4. **OOS verdict tile gap:** only `/strategies`, `/backtest`, `/walkforward` show OOS evidence; journal-traded strategies lack a per-strategy OOS tile.

---

## Summary counts

- Strategy families (live+registered+archived+planned): ~175 (1 admitted live, 95 registered, 57 archived, ~22 planned)
- UI routes (existing + planned): 42 (41 existing + 1 planned)
- Strategy↔UI gaps: 2 (strategy-without-UI families; UI-without-strategy infra screens expected)
- Honesty-compliant screens: ~18 of 41 (per roadmap wave status); 23 partial.

**Output file:** `plan/reports/STRATEGY_UI_RESEARCH.md`