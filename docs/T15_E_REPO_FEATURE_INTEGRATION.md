# T15 — E-Repo Feature Integration: Surface, Mapping, and Wire-Up Spec

> Regenerated 2026-11-25 after the D: volume loss. Sections 1 and 2 are **generated** by
> `scripts/t15_catalogue_gate.py` from the live FastAPI app object and from source anchors those
> anchors assert; do not hand-edit between the markers. `--check` fails on any drift or on a
> `file:line` that no longer contains the claimed token.
>
> **Reconstruction note (2026-11-30):** a `--write` run failed with `OSError: [Errno 28] No space
> left on device` after truncating the previous copy to 0 bytes, and the file was untracked, so the
> original prose of §3–§8 could not be restored byte-for-byte. §1 and §2 are regenerated from the
> live app and the generator's asserted anchors. §3–§8 restate only facts recorded in
> `plan/reports/T15_1_T15_2_CATALOGUE_GATE_2026-11-26.md`,
> `plan/reports/T15_3_T15_6_VERIFY_2026-11-26.md`, and
> `plan/reports/T15_6_E_INTEGRATION_EVIDENCE_2026-11-27.md`; nothing is newly asserted.

The earlier revision of this document was written by hand and its route table was wrong: every
`File:Line` cell had the module path duplicated and no line number, and handler names were guessed.
The generator exists so that failure mode cannot recur — see §7.

---

## 1. Live REST surface

"Live" means *registered on the app this checkout builds*, not "a decorator exists somewhere".
This matters here: `create_app()` wraps several mounts in `try/except` and loads
`e_feature_surface.py` through `importlib`, so a file can hold `@router.get` decorators that the
running app never serves. The table below is read off `app.routes` (flattening this FastAPI
build's `_IncludedRouter` wrappers, applying each `include_router()` prefix).

<!-- BEGIN GENERATED: live-rest-surface -->

208 routes served by `quant_nanggroe.api.app.app` (openapi/docs/redoc excluded). Reproduce: `QNAI_JWT_SECRET=<any strong value> PYTHONPATH= .venv/Scripts/python.exe scripts/t15_catalogue_gate.py`.

| Method | Path | Handler | File:Line |
|---|---|---|---|
| GET | `/` | `_root_redirect` | `quant_nanggroe/api/app.py:685` |
| GET | `/api/accounts` | `list_accounts` | `quant_nanggroe/api/routes/trading.py:693` |
| POST | `/api/accounts/discover` | `discover_accounts_endpoint` | `quant_nanggroe/api/routes/accounts.py:113` |
| GET | `/api/accounts/ledger` | `get_account_ledger` | `quant_nanggroe/api/routes/accounts.py:102` |
| POST | `/api/accounts/{login}/toggle` | `toggle_account` | `quant_nanggroe/api/routes/accounts.py:135` |
| POST | `/api/agents/kill-switch/activate` | `activate_kill_switch` | `quant_nanggroe/api/routes/agents.py:179` |
| POST | `/api/agents/kill-switch/reset` | `reset_kill_switch` | `quant_nanggroe/api/routes/agents.py:247` |
| GET | `/api/agents/kill-switch/status` | `get_kill_switch_status` | `quant_nanggroe/api/routes/agents.py:322` |
| POST | `/api/agents/run` | `run_agent` | `quant_nanggroe/api/routes/agents.py:42` |
| GET | `/api/agents/status` | `get_agent_status` | `quant_nanggroe/api/routes/agents.py:116` |
| POST | `/api/assistant/chat` | `chat` | `quant_nanggroe/api/routes/assistant.py:406` |
| POST | `/api/assistant/chat_llm` | `chat_llm` | `quant_nanggroe/api/routes/assistant.py:500` |
| POST | `/api/assistant/chat_stream` | `chat_stream` | `quant_nanggroe/api/routes/assistant.py:533` |
| POST | `/api/auth/token` | `issue_token` | `quant_nanggroe/api/routes/auth.py:24` |
| POST | `/api/autonomous/evaluate` | `trigger_evaluation` | `quant_nanggroe/api/routes/autonomous.py:355` |
| POST | `/api/autonomous/evolve` | `trigger_evolution` | `quant_nanggroe/api/routes/autonomous.py:379` |
| POST | `/api/autonomous/reallocate` | `trigger_reallocation` | `quant_nanggroe/api/routes/autonomous.py:427` |
| GET | `/api/autonomous/self-awareness` | `get_self_awareness` | `quant_nanggroe/api/routes/autonomous.py:259` |
| GET | `/api/autonomous/self-improvement` | `get_self_improvement` | `quant_nanggroe/api/routes/autonomous.py:301` |
| POST | `/api/autonomous/self-improvement/review` | `run_self_improvement_review` | `quant_nanggroe/api/routes/autonomous.py:331` |
| POST | `/api/autonomous/start` | `start_autonomous_loop` | `quant_nanggroe/api/routes/autonomous.py:93` |
| GET | `/api/autonomous/status` | `get_status` | `quant_nanggroe/api/routes/autonomous.py:166` |
| POST | `/api/autonomous/stop` | `stop_autonomous_loop` | `quant_nanggroe/api/routes/autonomous.py:142` |
| POST | `/api/autonomous/validate` | `trigger_validation` | `quant_nanggroe/api/routes/autonomous.py:403` |
| GET | `/api/backtest/engines` | `list_engines` | `quant_nanggroe/api/routes/backtest.py:387` |
| GET | `/api/backtest/evolution/status` | `evolution_status` | `quant_nanggroe/api/routes/backtest.py:920` |
| GET | `/api/backtest/factors` | `list_factors` | `quant_nanggroe/api/routes/backtest.py:423` |
| GET | `/api/backtest/list` | `list_backtests` | `quant_nanggroe/api/routes/backtest.py:300` |
| GET | `/api/backtest/result/{backtest_id}` | `get_backtest_result` | `quant_nanggroe/api/routes/backtest.py:261` |
| POST | `/api/backtest/run` | `submit_backtest` | `quant_nanggroe/api/routes/backtest.py:222` |
| GET | `/api/backtest/strategies` | `list_strategies` | `quant_nanggroe/api/routes/backtest.py:320` |
| POST | `/api/backtest/tune` | `tune_strategy` | `quant_nanggroe/api/routes/backtest.py:596` |
| POST | `/api/backtest/walk-forward` | `run_walk_forward` | `quant_nanggroe/api/routes/backtest.py:471` |
| POST | `/api/backtest/walk-forward/batch` | `batch_walk_forward` | `quant_nanggroe/api/routes/backtest.py:674` |
| GET | `/api/backtest/walk-forward/status` | `walk_forward_status` | `quant_nanggroe/api/routes/backtest.py:829` |
| GET | `/api/brokers/` | `list_brokers` | `quant_nanggroe/api/routes/brokers.py:116` |
| POST | `/api/brokers/register` | `register_account` | `quant_nanggroe/api/routes/brokers.py:368` |
| GET | `/api/brokers/{name}/account` | `get_account` | `quant_nanggroe/api/routes/brokers.py:135` |
| POST | `/api/brokers/{name}/close/{ticket}` | `close_position` | `quant_nanggroe/api/routes/brokers.py:343` |
| POST | `/api/brokers/{name}/modify` | `modify_position` | `quant_nanggroe/api/routes/brokers.py:250` |
| POST | `/api/brokers/{name}/order` | `place_order` | `quant_nanggroe/api/routes/brokers.py:176` |
| GET | `/api/brokers/{name}/portfolio` | `get_portfolio` | `quant_nanggroe/api/routes/brokers.py:162` |
| GET | `/api/brokers/{name}/positions` | `get_positions` | `quant_nanggroe/api/routes/brokers.py:150` |
| GET | `/api/causal/biases` | `get_causal_biases` | `quant_nanggroe/api/routes/causal_engine.py:149` |
| GET | `/api/causal/cme/prices` | `get_cme_prices` | `quant_nanggroe/api/routes/causal_engine.py:259` |
| GET | `/api/causal/cme/returns` | `get_cme_returns` | `quant_nanggroe/api/routes/causal_engine.py:271` |
| GET | `/api/causal/cot` | `get_cot_status` | `quant_nanggroe/api/routes/causal_engine.py:287` |
| GET | `/api/causal/dcc/correlation` | `get_dcc_correlation_matrix` | `quant_nanggroe/api/routes/causal_engine.py:206` |
| GET | `/api/causal/dcc/pair` | `get_pair_correlation` | `quant_nanggroe/api/routes/causal_engine.py:217` |
| POST | `/api/causal/dcc/refresh` | `refresh_dcc` | `quant_nanggroe/api/routes/causal_engine.py:233` |
| GET | `/api/causal/dcc/status` | `get_dcc_status` | `quant_nanggroe/api/routes/causal_engine.py:185` |
| GET | `/api/causal/msi` | `get_macro_surprises` | `quant_nanggroe/api/routes/causal_engine.py:331` |
| GET | `/api/causal/pipeline` | `evaluate_pipeline` | `quant_nanggroe/api/routes/causal_engine.py:420` |
| GET | `/api/causal/smt` | `get_smt_divergence` | `quant_nanggroe/api/routes/causal_engine.py:350` |
| GET | `/api/causal/smt/pairs` | `get_smt_pairs` | `quant_nanggroe/api/routes/causal_engine.py:383` |
| GET | `/api/causal/status` | `get_full_status` | `quant_nanggroe/api/routes/causal_engine.py:436` |
| GET | `/api/causal/thesis` | `get_thesis_status` | `quant_nanggroe/api/routes/causal_engine.py:396` |
| GET | `/api/causal/weather` | `get_macro_weather` | `quant_nanggroe/api/routes/causal_engine.py:168` |
| GET | `/api/channels/list` | `list_channels` | `quant_nanggroe/api/routes/channels.py:69` |
| PUT | `/api/channels/{channel_id}/config` | `update_channel_config` | `quant_nanggroe/api/routes/channels.py:114` |
| POST | `/api/channels/{channel_id}/send` | `send_channel_message` | `quant_nanggroe/api/routes/channels.py:75` |
| POST | `/api/colony/create` | `colony_create` | `quant_nanggroe/api/routes/colony.py:196` |
| GET | `/api/colony/list` | `colony_list` | `quant_nanggroe/api/routes/colony.py:171` |
| GET | `/api/colony/status` | `colony_status` | `quant_nanggroe/api/routes/colony.py:130` |
| GET | `/api/colony/{colony_id}` | `colony_detail` | `quant_nanggroe/api/routes/colony.py:225` |
| POST | `/api/colony/{colony_id}/run` | `colony_run_task` | `quant_nanggroe/api/routes/colony.py:251` |
| GET | `/api/config` | `get_config` | `quant_nanggroe/api/routes/config.py:188` |
| PATCH | `/api/config` | `update_config` | `quant_nanggroe/api/routes/config.py:200` |
| GET | `/api/config/files` | `list_files` | `quant_nanggroe/api/routes/config_files.py:41` |
| GET | `/api/config/files/{name}` | `read_file` | `quant_nanggroe/api/routes/config_files.py:47` |
| PUT | `/api/config/files/{name}` | `write_file` | `quant_nanggroe/api/routes/config_files.py:61` |
| GET | `/api/config/schema` | `get_config_schema` | `quant_nanggroe/api/routes/config.py:194` |
| GET | `/api/config/validate` | `validate_config` | `quant_nanggroe/api/routes/config.py:215` |
| GET | `/api/council/list` | `list_decisions` | `quant_nanggroe/api/routes/council.py:25` |
| GET | `/api/council/members` | `council_members` | `quant_nanggroe/api/routes/council.py:75` |
| GET | `/api/council/query` | `query_decisions` | `quant_nanggroe/api/routes/council.py:55` |
| GET | `/api/council/stats` | `council_stats` | `quant_nanggroe/api/routes/council.py:46` |
| GET | `/api/council/vote-history` | `vote_history` | `quant_nanggroe/api/routes/council.py:106` |
| GET | `/api/credentials` | `get_credentials` | `quant_nanggroe/api/routes/credentials.py:150` |
| PUT | `/api/credentials` | `update_credentials` | `quant_nanggroe/api/routes/credentials.py:157` |
| POST | `/api/credentials/apply` | `apply_credentials` | `quant_nanggroe/api/routes/credentials.py:191` |
| POST | `/api/credentials/test/{kind}/{cred_id}` | `test_connection` | `quant_nanggroe/api/routes/credentials.py:169` |
| GET | `/api/debate/list` | `list_debates` | `quant_nanggroe/api/routes/debate.py:37` |
| POST | `/api/debate/new` | `create_debate` | `quant_nanggroe/api/routes/debate.py:115` |
| POST | `/api/debate/weighted` | `weighted_debate` | `quant_nanggroe/api/routes/debate.py:153` |
| GET | `/api/debate/{debate_id}` | `get_debate` | `quant_nanggroe/api/routes/debate.py:71` |
| GET | `/api/e-feature-surface` | `list_e_feature_surface` | `quant_nanggroe/api/routes/e_feature_surface.py:110` |
| GET | `/api/evolution/config` | `get_config` | `quant_nanggroe/api/routes/evolution.py:31` |
| POST | `/api/evolution/config` | `update_config` | `quant_nanggroe/api/routes/evolution.py:37` |
| GET | `/api/evolution/status` | `get_evolution_status` | `quant_nanggroe/api/routes/evolution.py:10` |
| GET | `/api/evolution/strategies` | `get_strategy_performance` | `quant_nanggroe/api/routes/evolution.py:17` |
| GET | `/api/evolution/trades` | `get_recent_trades` | `quant_nanggroe/api/routes/evolution.py:24` |
| GET | `/api/export/allocation` | `strategy_allocation_view` | `quant_nanggroe/api/routes/export.py:338` |
| GET | `/api/export/awareness` | `export_awareness` | `quant_nanggroe/api/routes/export.py:317` |
| GET | `/api/export/scorecard` | `strategy_scorecard` | `quant_nanggroe/api/routes/export.py:357` |
| GET | `/api/export/summary` | `export_summary` | `quant_nanggroe/api/routes/export.py:290` |
| GET | `/api/export/trades` | `export_trades` | `quant_nanggroe/api/routes/export.py:230` |
| GET | `/api/macro/fedwatch` | `get_fedwatch` | `quant_nanggroe/api/routes/macro.py:14` |
| GET | `/api/macro/fomc/events` | `get_fomc_events` | `quant_nanggroe/api/routes/macro.py:48` |
| GET | `/api/market/candles/{symbol}` | `get_candles` | `quant_nanggroe/api/routes/market.py:296` |
| GET | `/api/market/correlation` | `get_correlation` | `quant_nanggroe/api/routes/market.py:421` |
| GET | `/api/market/mt5/{symbol}` | `mt5_market_data` | `quant_nanggroe/api/routes/market.py:389` |
| POST | `/api/market/ohlcv` | `get_ohlcv` | `quant_nanggroe/api/routes/market.py:100` |
| GET | `/api/market/orderbook/{symbol}` | `get_orderbook` | `quant_nanggroe/api/routes/orderbook.py:74` |
| GET | `/api/market/pressure/{symbol}` | `get_pressure` | `quant_nanggroe/api/routes/market.py:201` |
| GET | `/api/market/price/{symbol}` | `get_price` | `quant_nanggroe/api/routes/market.py:56` |
| POST | `/api/market/regime` | `detect_regime` | `quant_nanggroe/api/routes/market.py:161` |
| GET | `/api/market/sentiment` | `get_market_sentiment` | `quant_nanggroe/api/routes/market.py:24` |
| GET | `/api/market/signals` | `get_signals` | `quant_nanggroe/api/routes/market.py:267` |
| GET | `/api/market/ticks/{symbol}` | `get_ticks` | `quant_nanggroe/api/routes/market.py:366` |
| DELETE | `/api/memory/entry/{entry_id:path}` | `memory_delete` | `quant_nanggroe/api/routes/memory.py:358` |
| GET | `/api/memory/entry/{entry_id:path}` | `memory_get_entry` | `quant_nanggroe/api/routes/memory.py:253` |
| GET | `/api/memory/graph` | `memory_graph_stats` | `quant_nanggroe/api/routes/memory.py:399` |
| POST | `/api/memory/graph/entity` | `memory_graph_add_entity` | `quant_nanggroe/api/routes/memory.py:450` |
| POST | `/api/memory/graph/relationship` | `memory_graph_add_relationship` | `quant_nanggroe/api/routes/memory.py:495` |
| GET | `/api/memory/knowledge/categories` | `memory_knowledge_categories` | `quant_nanggroe/api/routes/memory.py:573` |
| GET | `/api/memory/list` | `memory_list` | `quant_nanggroe/api/routes/memory.py:285` |
| GET | `/api/memory/search` | `memory_search` | `quant_nanggroe/api/routes/memory.py:112` |
| POST | `/api/memory/store` | `memory_store` | `quant_nanggroe/api/routes/memory.py:190` |
| GET | `/api/memory/vector/{collection}/search` | `memory_vector_search` | `quant_nanggroe/api/routes/memory.py:542` |
| GET | `/api/monitor/audit` | `audit` | `quant_nanggroe/api/routes/monitor.py:224` |
| GET | `/api/monitor/health` | `health` | `quant_nanggroe/api/routes/monitor.py:102` |
| GET | `/api/monitor/metrics` | `metrics` | `quant_nanggroe/api/routes/monitor.py:133` |
| GET | `/api/monitor/pnl` | `pnl` | `quant_nanggroe/api/routes/monitor.py:142` |
| GET | `/api/monitor/pnl/attribution` | `pnl_attribution` | `quant_nanggroe/api/routes/monitor.py:176` |
| GET | `/api/monitor/regime` | `regime` | `quant_nanggroe/api/routes/monitor.py:185` |
| GET | `/api/monitor/risk` | `risk` | `quant_nanggroe/api/routes/monitor.py:194` |
| GET | `/api/monitor/summary` | `summary` | `quant_nanggroe/api/routes/monitor.py:233` |
| GET | `/api/monitor/trade-monitor` | `trade_monitor_snapshot` | `quant_nanggroe/api/routes/monitor.py:401` |
| POST | `/api/options/analyze` | `analyze_option_strategy` | `quant_nanggroe/api/routes/options.py:88` |
| GET | `/api/options/chain/{symbol}` | `get_options_chain` | `quant_nanggroe/api/routes/options.py:59` |
| GET | `/api/options/positions` | `get_options_positions` | `quant_nanggroe/api/routes/options.py:74` |
| POST | `/api/options/strategy` | `analyze_multi_leg_strategy` | `quant_nanggroe/api/routes/options.py:193` |
| POST | `/api/options/strategy/named` | `named_strategy` | `quant_nanggroe/api/routes/options.py:253` |
| POST | `/api/options/vol-surface` | `sabr_vol_surface` | `quant_nanggroe/api/routes/options.py:160` |
| GET | `/api/portfolio/broker-account` | `get_broker_account` | `quant_nanggroe/api/routes/portfolio.py:96` |
| GET | `/api/portfolio/equity-curve` | `equity_curve` | `quant_nanggroe/api/routes/portfolio.py:539` |
| GET | `/api/portfolio/performance` | `get_portfolio_performance` | `quant_nanggroe/api/routes/portfolio.py:225` |
| GET | `/api/portfolio/risk` | `get_portfolio_risk` | `quant_nanggroe/api/routes/portfolio.py:307` |
| GET | `/api/portfolio/stress-test` | `run_stress_test` | `quant_nanggroe/api/routes/portfolio.py:399` |
| GET | `/api/portfolio/summary` | `get_portfolio_summary` | `quant_nanggroe/api/routes/portfolio.py:159` |
| GET | `/api/qna-status` | `qna_status` | `quant_nanggroe/api/routes/qna_status.py:14` |
| GET | `/api/readiness` | `get_readiness` | `quant_nanggroe/api/routes/readiness.py:35` |
| GET | `/api/risk-config` | `get_risk_config` | `quant_nanggroe/api/routes/risk_config.py:308` |
| PUT | `/api/risk-config` | `update_risk_config` | `quant_nanggroe/api/routes/risk_config.py:313` |
| GET | `/api/risk-config/effective` | `get_effective_risk_config` | `quant_nanggroe/api/routes/risk_config.py:376` |
| POST | `/api/risk-config/reset` | `reset_risk_config` | `quant_nanggroe/api/routes/risk_config.py:381` |
| GET | `/api/rl/agents` | `list_agent_types` | `quant_nanggroe/api/routes/rl.py:125` |
| POST | `/api/rl/inference` | `get_inference` | `quant_nanggroe/api/routes/rl.py:92` |
| POST | `/api/rl/train` | `train_agent` | `quant_nanggroe/api/routes/rl.py:30` |
| POST | `/api/scheduler/cycle` | `trigger_cycle` | `quant_nanggroe/api/routes/scheduler.py:125` |
| POST | `/api/scheduler/retry-flatten` | `retry_flatten` | `quant_nanggroe/api/routes/scheduler.py:69` |
| GET | `/api/scheduler/session-flatten` | `session_flatten_status` | `quant_nanggroe/api/routes/scheduler.py:107` |
| POST | `/api/scheduler/start` | `start_scheduler` | `quant_nanggroe/api/routes/scheduler.py:31` |
| GET | `/api/scheduler/status` | `scheduler_status` | `quant_nanggroe/api/routes/scheduler.py:15` |
| POST | `/api/scheduler/stop` | `stop_scheduler` | `quant_nanggroe/api/routes/scheduler.py:53` |
| GET | `/api/security/events` | `security_events` | `quant_nanggroe/api/routes/security.py:33` |
| GET | `/api/security/status` | `security_status` | `quant_nanggroe/api/routes/security.py:57` |
| GET | `/api/self-eval` | `get_self_eval` | `quant_nanggroe/api/routes/self_eval.py:50` |
| GET | `/api/signals/active` | `active_signals` | `quant_nanggroe/api/routes/signal_generator.py:142` |
| POST | `/api/signals/batch-generate` | `batch_generate_signals` | `quant_nanggroe/api/routes/signal_generator.py:225` |
| POST | `/api/signals/generate` | `generate_signal` | `quant_nanggroe/api/routes/signal_generator.py:155` |
| GET | `/api/signals/list` | `list_signals` | `quant_nanggroe/api/routes/signal_generator.py:125` |
| GET | `/api/strategies/backtest-results` | `get_backtest_results` | `quant_nanggroe/api/routes/strategies.py:383` |
| POST | `/api/strategies/compare` | `compare_strategies` | `quant_nanggroe/api/routes/strategies.py:345` |
| GET | `/api/strategies/list` | `list_all_strategies` | `quant_nanggroe/api/routes/strategies.py:161` |
| GET | `/api/strategies/performance` | `get_all_performance` | `quant_nanggroe/api/routes/strategies.py:291` |
| GET | `/api/strategies/selector/strategies` | `get_selected_strategies` | `quant_nanggroe/api/routes/strategies.py:447` |
| GET | `/api/strategies/toggles` | `get_all_toggles` | `quant_nanggroe/api/routes/strategies.py:476` |
| GET | `/api/strategies/{name}` | `get_strategy_detail` | `quant_nanggroe/api/routes/strategies.py:425` |
| PUT | `/api/strategies/{name}/params` | `update_strategy_params` | `quant_nanggroe/api/routes/strategies.py:271` |
| GET | `/api/strategies/{name}/performance` | `get_strategy_performance` | `quant_nanggroe/api/routes/strategies.py:320` |
| POST | `/api/strategies/{name}/toggle` | `toggle_strategy` | `quant_nanggroe/api/routes/strategies.py:215` |
| GET | `/api/strategy/registry` | `strategy_registry` | `quant_nanggroe/api/routes/strategy.py:20` |
| GET | `/api/strategy/registry/{name}` | `strategy_detail` | `quant_nanggroe/api/routes/strategy.py:44` |
| GET | `/api/system/doctor` | `doctor_endpoint` | `quant_nanggroe/engine/api/health.py:577` |
| POST | `/api/system/doctor/fix` | `doctor_fix_endpoint` | `quant_nanggroe/engine/api/health.py:596` |
| GET | `/api/system/guardian` | `guardian_endpoint` | `quant_nanggroe/engine/api/health.py:633` |
| POST | `/api/system/guardian/dispatch` | `guardian_dispatch_endpoint` | `quant_nanggroe/engine/api/health.py:693` |
| GET | `/api/system/health` | `health_endpoint` | `quant_nanggroe/engine/api/health.py:393` |
| GET | `/api/system/live` | `liveness_endpoint` | `quant_nanggroe/engine/api/health.py:896` |
| GET | `/api/system/metrics` | `metrics_endpoint` | `quant_nanggroe/engine/api/health.py:852` |
| GET | `/api/system/ready` | `readiness_endpoint` | `quant_nanggroe/engine/api/health.py:858` |
| GET | `/api/system/symbols` | `broker_symbols_endpoint` | `quant_nanggroe/engine/api/health.py:775` |
| GET | `/api/tools/list` | `tools_list` | `quant_nanggroe/api/routes/tools.py:104` |
| POST | `/api/tools/{tool_id}/execute` | `tools_execute` | `quant_nanggroe/api/routes/tools.py:125` |
| GET | `/api/trading/accounts` | `list_accounts` | `quant_nanggroe/api/routes/trading.py:693` |
| POST | `/api/trading/cycle` | `trading_cycle` | `quant_nanggroe/api/routes/trading.py:639` |
| GET | `/api/trading/exchanges` | `get_exchanges` | `quant_nanggroe/api/routes/trading.py:551` |
| GET | `/api/trading/history` | `get_trade_history` | `quant_nanggroe/api/routes/trade_history.py:241` |
| GET | `/api/trading/history/{trade_id}` | `get_trade_detail` | `quant_nanggroe/api/routes/trade_history.py:270` |
| POST | `/api/trading/order` | `place_order` | `quant_nanggroe/api/routes/trading.py:234` |
| DELETE | `/api/trading/order/{order_id}` | `cancel_order` | `quant_nanggroe/api/routes/trading.py:537` |
| GET | `/api/trading/orders` | `get_orders` | `quant_nanggroe/api/routes/trading.py:531` |
| GET | `/api/trading/positions` | `get_positions` | `quant_nanggroe/api/routes/trading.py:348` |
| POST | `/api/trading/risk-check` | `risk_check` | `quant_nanggroe/api/routes/trading.py:468` |
| POST | `/api/trading/slice-order` | `slice_order` | `quant_nanggroe/api/routes/trading.py:573` |
| GET | `/api/trading/trades` | `get_trade_history` | `quant_nanggroe/api/routes/trading.py:392` |
| GET | `/api/vector/status` | `vector_status` | `quant_nanggroe/api/routes/vector.py:28` |
| GET | `/api/version` | `version` | `quant_nanggroe/api/app.py:639` |
| - | `/api/ws/stream` | `websocket_stream` | `quant_nanggroe/api/routes/ws.py:436` |
| GET | `/config` | `config_redirect` | `quant_nanggroe/api/app.py:630` |
| GET | `/docs` | `swagger_ui_html` | `.venv/Lib/site-packages/fastapi/applications.py:1168` |
| GET | `/docs/oauth2-redirect` | `swagger_ui_redirect` | `.venv/Lib/site-packages/fastapi/applications.py:1186` |
| GET | `/health` | `health_check` | `quant_nanggroe/api/app.py:507` |
| GET | `/metrics` | `metrics` | `quant_nanggroe/api/app.py:654` |
| GET | `/openapi.json` | `openapi` | `.venv/Lib/site-packages/fastapi/applications.py:1153` |
| GET | `/redoc` | `redoc_html` | `.venv/Lib/site-packages/fastapi/applications.py:1196` |

<!-- END GENERATED: live-rest-surface -->

## 2. Feature-E → QNA mapping

Generated from `MAPPING` in `scripts/t15_catalogue_gate.py`. Every anchor is asserted: the gate
fails when the claimed token is not on the claimed line. Status vocabulary is `PRESENT`,
`PARTIAL`, `NOT WIRED`, `MEASURED`, `E-UNAWARE`.

<!-- BEGIN GENERATED: feature-e-mapping -->

| Subsystem | Anchor | Status | Evidence |
|---|---|---|---|
| **System — settings** | `quant_nanggroe/config/settings.py:17` (`class Settings`) | **NOT WIRED** | No `e_feature` / `E-repo` key exists; the E surface is hard-coded in the route module. |
| **System — permission gate** | `quant_nanggroe/engine/risk/trading_permission.py:30` (`MIN_OOS_PROFIT_FACTOR`) | **PRESENT, E-UNAWARE** | Gate reads `data/trading_permission.json` (`strategies: {}`); no call path admits an E candidate. |
| **System — permission gate (basis)** | `quant_nanggroe/engine/risk/trading_permission.py:47` (`REQUIRED_OOS_BASIS`) | **PRESENT, E-UNAWARE** | Net-basis requirement is already fail-closed; E candidates have no evidence record to evaluate. |
| **Strategy — registry** | `quant_nanggroe/engine/strategies/registry.py:430` (`class StrategyRegistry`) | **NOT WIRED** | Registry admits class names; E candidates are external repos with no registered class. |
| **Strategy — walk-forward** | `quant_nanggroe/engine/backtest/walk_forward.py:83` (`class WalkForwardAnalyzer`) | **NOT WIRED** | Runs on registered QNA strategies; no pipeline for E candidates. Its default registry path (`data/walk_forward_registry.json`) does not exist in this checkout — only `data/walk_forward_registry_prefix_fix.json` does. |
| **Core — engine** | `quant_nanggroe/live_engine.py:197` (`class Strategy`) | **NOT WIRED** | Engine executes admitted `Strategy` objects only. |
| **Core — risk** | `quant_nanggroe/engine/risk/manager.py:105` (`class RiskManager`) | **NOT WIRED** | Limits apply to admitted strategies; E candidates carry no risk profile. |
| **Core — E adapter** | `quant_nanggroe/engine/strategies/e_feature_adapter.py:25` (`def e_feature_candidates`) | **PARTIAL** | Read-only: returns the hard-coded list and per-name admission flags. No `admit_candidate`. |
| **Core — E adapter (admission check)** | `quant_nanggroe/engine/strategies/e_feature_adapter.py:43` (`def is_admitted`) | **PARTIAL** | Fail-closed lookup in `trading_permission.json`; unknown → False. |
| **API — E surface route** | `quant_nanggroe/api/routes/e_feature_surface.py:110` (`@router.get`) | **PRESENT** | Mounted by path via `importlib` at `quant_nanggroe/api/app.py:437-444`; read-only, every row `live_trade: False`. |
| **API — E surface handler** | `quant_nanggroe/api/routes/e_feature_surface.py:111` (`async def list_e_feature_surface`) | **PRESENT** | Returns 13 P0/P1 candidates. |
| **Strategy — measured stats** | `data/strategy_stats_prefix_fix/` (94 files) | **MEASURED** | Per-strategy JSON from the prefix-fix walk-forward run. `data/strategy_stats/` holds only a `trades/` subdirectory, so the populated tree is the `_prefix_fix` one. |
| **UI — dashboard** | `dashboard/src/` (`grep -rn "e-feature-surface"` → 0 hits) | **NOT WIRED** | No page or client consumes the E surface. |

<!-- END GENERATED: feature-e-mapping -->

## 3. Wiring design (T15.3 — design only, NOT IMPLEMENTED)

The surface is read-only. `GET /api/e-feature-surface` returns 13 P0/P1 candidates, every row
`live_trade: False`. There is no admission path: `e_feature_adapter.is_admitted()` is a fail-closed
lookup in `data/trading_permission.json`, and no call path admits an E candidate. Any future wiring
must keep the same fail-closed rule — unknown, stale, or absent admission evidence means deny — and
must never place a broker order from the catalogue route.

Designed (not built) endpoints:

- `POST /api/e-feature-surface/admit`
- `GET /api/e-feature-surface/admitted`

Designed fail-closed guard: error codes `EVIDENCE_MALFORMED`, `OOS_BASIS_NOT_NET`,
`DUPLICATE_EVIDENCE`, and 404 for an unknown repo. Designed strategy adapter:
`admit_candidate(repo, evidence) -> bool`, default `False`. Risk thresholds are reused verbatim
from `trading_permission.py` constants; no new threshold is invented. Ordering invariant: write to
`trading_permission.json` only after the gate returns `permitted=True`.

Honesty constraint, as recorded in the pre-reconstruction document: nothing downstream — settings,
permission gate, registry, walk-forward, risk, engine, execution, dashboard — consumes the surface.
Admission requires evidence that does not exist yet; 0 of 94 strategies clear that bar. Wiring E in
cannot manufacture evidence, so T15.3–T15.6 stay blocked on measurement, not on code shape.

## 4. Candidate surface (T15.1)

The catalogue is the hard-coded `E_FEATURE_SURFACE` list in
`quant_nanggroe/api/routes/e_feature_surface.py`, produced from the earlier audit of the 17 `E:\`
repositories. The originating matrix
(`Obsidian/DhaherLabs/_reports/QNA_E_REPO_FEATURE_MATRIX.md`, 68 entries) was on the lost volume,
so every `key_files` cell is an assumption (`ASUMSI`), not semantic proof. The E: repositories are
not a working or backup target (`AGENTS.md` §9).

## 5. Implementation status (T15.4 / T15.5)

- T15.4 (REST surface): `e_feature_surface.py` is mounted read-only via `importlib`; no broker
  order is reachable from it. Dashboard UI is deliberately not built.
- T15.5 (strategy/core adapters): `e_feature_adapter.py` provides `e_feature_candidates()` and
  `is_admitted()` (fail-closed). No `admit_candidate()` exists.

## 6. Verification (T15.6)

```
QNAI_JWT_SECRET=<strong value> PYTHONPATH= .venv/Scripts/python.exe scripts/t15_catalogue_gate.py --check
PYTHONPATH= .venv/Scripts/python.exe scripts/test_e_feature_integration.py
```

The integration script's success marker is `E_FEATURE_INTEGRATION_TEST_PASS`. Prior evidence:
`plan/reports/T15_6_E_INTEGRATION_EVIDENCE_2026-11-27.md`.

## 7. Why the doc is generated

A hand-written route table already shipped wrong `file:line` cells and guessed handler names. The
generator reads the app object, so a stale or invented row fails `--check` instead of shipping.

## 8. Ledger verdict

| Task | Status | Basis |
|---|---|---|
| T15.1 | done | catalogue + gate `--check` exit 0 |
| T15.2 | done | generated mapping table gate-checked |
| T15.3 | blocked | design only; no admission path |
| T15.4 | blocked | read-only surface; no UI, no order path |
| T15.5 | blocked | no `admit_candidate`; fail-closed lookup only |
| T15.6 | blocked | integration gate exists; depends on T15.3–T15.5 |
