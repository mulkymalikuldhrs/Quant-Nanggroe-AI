# TODO / Stub / Placeholder Triage — 2026-12-07

A lexical scan found **263 marker hits across 104 files** in Python, TypeScript, Rust, Markdown, and TOML. This is not 263 unfinished features: many matches are HTML input placeholder props, abstract base methods, fail-closed compatibility shims, examples, or tests.

## Confirmed triage

| Area/file | Observed behavior | Runtime linkage found | Assessment |
|---|---|---|---|
| quant_nanggroe/engine/state_writer.py | Unknown regime with missing/insufficient closes is written as ranging; comment says breaker is unblocked | Used by autonomous paper cycle and monitor; module is explicitly PAPER-only | P2 data-truth issue in paper state. Do not port this fallback as a valid regime; preserve UNKNOWN/unavailable semantics. |
| quant_nanggroe/agents/risk/agent.py | update_pnl() only logs values | No callers found for this method | Unwired stub; not a production PnL source. |
| quant_nanggroe/engine/risk/orderflow_monitor.py | Fixed average range/volume defaults; dict adapter returns neutral zero values | No production callers found beyond package exports/imports | Dormant/legacy feature; do not treat zeros as real orderflow. Port only if a canonical data contract and callers are established. |
| quant_nanggroe/engine/risk/vix_gate.py | Provider fetch returns None | No production callers found beyond package exports | Dormant feature; currently no VIX feed is evidenced. Do not present as active risk protection. |
| quant_nanggroe/engine/live/adaptive_integration.py | News fetch returns empty list; absent calendar yields market risk score 0.0 | No external production callers found in source search | Dormant integration; if activated, missing data must be UNKNOWN, not zero risk. |
| quant_nanggroe/engine/model_registry.py | XGBoost falls back to a decision-stump approximation; Transformer is a 2-layer MLP explicitly marked not for production | No core trading callers found; only registry internals/docs/council target reference | Research/demo only until real model, validation, provenance, and admission are wired. |
| quant_nanggroe/engine/api/ws/market_stream.py | Minimal WebSocket router stub | Not registered in api/app.py | Dormant endpoint implementation; no live market-stream service evidenced. |
| quant_nanggroe/engine/strategies/kronos_wrapper.py | Missing Kronos model raises fail-closed | Startup diagnostics show Kronos directory absent; fallback raises | Safe refusal, but Kronos capability is unavailable. |
| quant_nanggroe/engine/colony/hands.py | Deprecated one-line stub | No callers found | Legacy dead code candidate; preserve until dependency graph and compatibility aliases are fully reconciled. |
| quant_nanggroe/agents/colony.py | Stub hand types for import compatibility | Current API uses engine.colony modules | Compatibility shim; verify all imports before removal or port. |
| quant_nanggroe/agents/execution/tools.py, agents/tools/execution.py | Removed execution-tool paths raise NotImplementedError / fail closed | Compatibility code; canonical place/cancel tools are separate | Intentional safety shims; do not replace with fake success or neutral placeholders. |
| quant_nanggroe/engine/data/processors/base.py | Abstract processor methods raise NotImplementedError | Base class | Expected abstract behavior, not a defect. |
| quant_nanggroe/engine/backtest/nautilus_adapter.py | Unsupported adapter operations raise NotImplementedError | Adapter fallback catches unsupported operations | Review supported-operation matrix before porting; fail closed is preferable to fabricated output. |
| quant_nanggroe/agents/coder.py | Generates TODO scaffolding | Code-generation feature | Expected generated output, not an implementation. |
| Dashboard placeholder props | Form input hints such as symbols, broker names, API keys | UI only | Not TODOs. UI remains TypeScript and is audited separately. |

## Porting implications

- Do not port dormant stubs as if they were working production features.
- For each module, establish callers, route exposure, runtime registration, source-of-truth data, and tests before assigning a Rust port unit.
- Preserve intentional fail-closed shims and abstract methods.
- Replace any missing-data-to-zero or unknown-to-neutral behavior with explicit UNKNOWN/UNAVAILABLE states where it influences trading decisions.
- The state_writer.py regime fallback is paper-state-only; it is not evidence that the live engine's market-regime gate is safe or unsafe. Live regime state is stored separately and needs its own audit.
