ARCHIVED 2026-11-24 — superseded by STATUS_INDEX.md

# Backend re-audit — measured 2026-10-01

Continuation of the G-series. The static import graph was already mapped in
phase A; this phase asks the harder question: **what does the running program
actually load, and what fails when you ask for it?**

## Method

Three independent measures, because each corrects the one before it:

1. **Static** — AST import graph (`scripts/map_wiring.py`, 862 first-party modules).
2. **Runtime** — `sys.modules` after booting the app, the agentic pipeline, the
   registry, and hedge_fund portfolio.
3. **On-demand import** — every module *not* loaded at boot was then imported
   directly. This is the test that separates "dead" from "lazily wired".

## Results

```
modules importable on disk      : 863
in sys.modules after boot       : 396
NOT in sys.modules              : 467
  of which test modules         :  13
  of which non-test             : 454

on-demand import of those 454:
  import CLEANLY                : 445
  FAIL to import                :   9
```

**445 of 454 "dead" modules import perfectly when called.** They are lazily
wired, not dead. This is the same lesson as `council.py:54` → the personas,
where a graph-only verdict would have been wrong.

Biggest unloaded clusters: `engine.factors` (21), `data.providers` (20),
`agents.tools` (14), `exchange.clients` (11), `engine.screener` (11),
`engine.stress_testing` (9), `agents.personas` (8), `agents.debate` (7).

## The 9 import failures — only one is a defect

Classified by cause, not by count:

| Cause | n | Assessment |
|---|---:|---|
| `ModuleNotFoundError` on `database.alembic.*` | 6 | **Expected.** Alembic isn't installed on this host; `alembic` is not on PATH. Not a code defect. |
| `ImportError: PaperBroker is DISABLED (REAL-ONLY mode)` | 1 | **Intended.** `brokers/paper.py` raises unless `QNA_ALLOW_PAPER=1`. A deliberate interlock, not breakage. |
| `ModuleNotFoundError: No module named 'mtf_framework'` | 1 | **Expected.** External framework not vendored. |
| `ImportError: cannot import name 'AutonomousAgent'` | 1 | **Real defect** — see below. |
| `NameError` in `engine/strategies/archive/__init__` | 1 | Only when imported outside the `QNA_ALLOW_ARCHIVE=1` gate; the gate is off by default, so unreachable in production. Not live. |

### The one real defect: `engine/trading_loop.py`

```
ImportError: cannot import name 'AutonomousAgent' from
             'quant_nanggroe.engine.agentic.autonomous'
```

`AutonomousAgent` **no longer exists** — `engine/agentic/autonomous.py` defines
`PipelineStep`, `SlaMetrics`, `PipelineResult`, and `AutonomousPipeline`. The
class was renamed and `trading_loop.py` was never updated. It is a stale
module that cannot import at all.

**Crucially, this one is already handled honestly.** `api/routes/trading.py:626-641`
knows about it:

```python
# `run_cycle` has never existed: engine/trading_loop.py defines only
# `class TradingLoop`. This import therefore raised ImportError and the
# route answered HTTP 500, while CONTROL_PANEL.md advertises
# POST /api/trading/cycle as a working capability.
try:
    from quant_nanggroe.engine.trading_loop import run_cycle as _run_cycle
except ImportError as exc:
    raise HTTPException(status_code=501, detail=...)
```

Verified **by executing the guarded import in isolation**, not by reading the
comment:

```
CONFIRMED: guard import fails as the route expects
  -> cannot import name 'AutonomousAgent' ...
```

So the endpoint returns an honest **501 naming the real alternative**
(`POST /api/autonomous/evaluate`) instead of a 500. That is the repo's rule
applied correctly: a capability that does not exist says so.

**Note on how this was NOT verified:** running the full app lifespan in
`TestClient` blocks indefinitely attempting a live MT5 connect. That path was
deliberately aborted — this audit does not open a live session or send an order.
The guard is proven at the import boundary, which is where the branch is
decided.

## Auth is enforced, not decorative

`POST /api/trading/cycle` with a bogus key:

```
status: 401   {'detail': 'Invalid API key'}
```

With the bare app and no lifespan, the route also raises
`AttributeError: 'State' object has no attribute 'exchange_manager'` — because
`exchange_manager` is only populated by the lifespan. This is a **test-harness
artifact, not a production bug**: the real server always runs the lifespan. Worth
recording because it will bite anyone writing route tests without the context
manager.

## The number that matters for shipping

- 863 modules, 396 loaded at boot, 445 of the remaining 454 import cleanly on
  demand, **9 fail, and exactly 1 of those 9 is a real defect** — already
  guarded with an honest 501.
- **Zero silently-broken capabilities found.** Every failure is either an
  intended interlock, a missing optional dependency, or an already-handled
  stale import.

That is a materially better position than phase A's 262 static orphans
suggested, and it only became clear by importing rather than graphing.

## Not determined

Whether the 445 lazily-imported modules are *reachable from any user action*,
or merely importable. Importability is proven; reachability is a separate
question that this phase did not answer.

<!-- Updated 2026-10-30 02:11:54 -->

<!-- Updated 2026-10-30 02:36:48 -->

<!-- Updated 2026-10-30 03:02:30 -->

<!-- Updated 2026-10-30 03:14:58 -->

<!-- Updated 2026-10-30 03:29:03 -->
