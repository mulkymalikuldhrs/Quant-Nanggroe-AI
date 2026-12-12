> **⚠️ TIER 5 — read hearsay: a claim, not a measurement. Verify with `python scripts/verify_truth.py --check`; policy lives in `CANONICAL.md`.**

# Orphan Decisions — QNA

Read-only audit decisions for orphaned components. No code changes.

## Orphan inventory (from CONFLICT_REGISTER.md)
1. `agents/graph.py` — two agent architectures; not on default daemon path → RECONCILE: either wire into AutonomousPipeline or archive.
2. `live_engine.py` — separate legacy engine; status unknown → AUDIT: determine if operational or archive.
3. `engine/agentic` self-improvement components (AutoRegistry, StrategyEvolver, SelfFineTuner, TradeLifecycleManager, RegimeStrategyFilter, GeneLoader, AIHFBridge, HedgeFundBridge, SelfAware) — call graph unverified → TRACE before any change.
4. `quant_nanggroe/pipeline/` package — absent (G-03 resolved); `get_autonomous_pipeline()` at `autonomous.py:3736` is the only factory.
5. Scheduler duplication: CandleScheduler (default) + PipelineScheduler (fallback) + FastAPI scheduler flag → designate ONE authoritative scheduler with process-level lock.
6. DXY code in `market_context.py:344` — orphaned; either wire into regime voting or delete.
7. `exit_manager.evaluate_exit` — only called from agentic loop, not order path → wire or document as advisory-only (current status: advisory).
8. 89 (now 86 after tidy) superseded .md files → archive (71 moved this session).

## Decision rules
- Wire only if the component has a verified caller on the live path and a test.
- Archive only after confirming no import references (phantom_gate + grep).
- Never delete without a dated CORRECTION note.
- Orphan decisions must be recorded in CONFLICT_REGISTER.md with file:line.