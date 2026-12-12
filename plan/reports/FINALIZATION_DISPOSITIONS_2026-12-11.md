# Finalization dispositions — 2026-12-11

Evidence for decisions taken while closing the founder's finalization mandate.
Nothing here admits a strategy or changes capital status. Capital remains
**NO-GO**.

## 1. Dashboard raw `fetch()` — no change (finding was wrong)

The 2026-12-10 specialist report claimed raw `fetch(` calls bypass the proxy
auth header. Every cited call uses a **relative same-origin** URL (`/api/...`),
and `dashboard/src/proxy.ts` rewrites `/api/:path*` to `QNA_API_URL` while
injecting `Authorization: ApiKey <X-QNA-Api-Key>` for rewritten routes.
A relative fetch cannot skip that rewrite; it is the same path `api-client.ts`
uses. Nothing to migrate. Verified by reading `proxy.ts:46-59` and the call
sites in `OrderFlowMap.tsx:58`, `intel/CorrelationMatrix.tsx:31`,
`export/page.tsx:71`.

## 2. `totalPnl == null` branches — live, not dead

`dashboard/src/app/trading/page.tsx:359` sets `totalPnl` to `null` when
`positionsUnmeasured` (broker error or failed position load). The branches at
`:825-828` and `:1132-1136` are therefore reachable and render "unmeasured"
instead of a fabricated `$0.00`. Kept.

`npx tsc --noEmit` under `dashboard/`: exit 0.

## 3. OOS provenance — builder/validator contradiction is fail-closed by design

`scripts/build_oos_evidence_v2.py:91-125` stamps `venue_provenance:
"UNVERIFIED"` and `admission_eligible: False` for any locally measured cache;
`validate_evidence` (`:486-490`) refuses that payload. This is intentional:
a locally hashed CSV proves identity, not venue authenticity. There is no
verified-venue ingest, so the builder must never emit admissible evidence from
an unverified cache.

Disposition: keep the refusal. Admission requires a venue-verified ingest that
sets `admission_eligible` truthfully; flipping the flag by hand remains
forbidden. Consequence: OOS admission stays **0/3**.

## 4. `agentic` modules with no runtime importer

| Module | Importers | Disposition |
|---|---|---|
| `engine/agentic/rdagent_loop.py` | tests only (`tests/test_rdagent_loop.py`, `tests/test_rdagent_adapters.py`) | library under test; not wired into an autonomous launch path |
| `engine/agentic/loop_base.py` | tests only (`tests/test_loop_base.py`) | shared loop contract; consumed by `rdagent_loop` |
| `engine/agentic/dashboard.py` | none | read-only report formatter (`EnsembleDashboard`); no consumer, no test |

`dashboard.py` is the only unexercised module of the three. It is not wired
because it instantiates `MultiPairScanner` and live adapters; exposing it as a
CLI/API surface would add a market-data path outside the sanctioned runtime.
Recorded as a gap, not silently deleted.

## 5. Root tidy — 11 archive additions

See `archive/ARCHIVE_MANIFEST.md` addendum 2026-12-11. `temp_audit/` was moved
to `archive/temp_audit_2026-12-11/` rather than deleted because
`plan/reports/FLOWS_ORPHANS_RULES_AUDIT.md` and `rust/MAP.md` cite it.
`scripts/verify_archive_manifest.py`: exit 0, `PASS - every tracked archive
file has an entry`.

## 6. Full-suite failures closed — 3616 passed, 13 skipped

Full suite r1 (`logs/pytest_full_2026-12-11_r1.txt`) was 3599 passed, 14
failed, 13 skipped. All four failure groups were fixed and the suite was rerun
from scratch:

`logs/pytest_full_2026-12-11_r2.txt` — **3616 passed, 13 skipped, exit 0**
(1121.84 s, 2026-12-11T05:55Z).

| Failure group | Root cause | Fix |
|---|---|---|
| 10x `test_order_attribution` | Fake broker reports `retcode_name="DONE"`; `is_complete_fill` accepted only `TRADE_RETCODE_DONE`, so a successful 10009 fell through to `refusal_from_result` | `retcodes.py:87-97` `_COMPLETE_NAMES = {"TRADE_RETCODE_DONE","DONE"}`; numeric 10009 still required, and a conflicting name (`TRADE_RETCODE_REQUOTE`) vetoes. Negative control at `tests/test_mt5_retcode_classes.py:323-326` |
| `test_repo_root_allowlist` | Tracked `.env.template` is deleted in the worktree, so it is not a root file but still matched the allowlist scan | `tracked_root_files()` filters `(ROOT / line).exists()`; the allowlist describes the live root, not deleted-but-tracked paths |
| Registry 285-vs-116 | `engine.registry` module import runs `AutoRegistry.scan_all()`, registering 169 `archive_*` entries into the global dict. Import order decided the count | `tests/test_strategy_registry_contract.py:26-52` counts in a clean `sys.executable -c` subprocess (116/116). The in-process inflation is documented in `docs/GAPS.md`, not hidden |
| `test_trading_adapter_lifecycle` | The evaluator's `auto-disabled by evaluator` refusal fires before the lifecycle `not ACTIVE` check | Test asserts the refusal itself: `direction == "hold"`, `confidence == 0.0`, reason names the strategy, and the broker adapter is never called (`called["n"] == 0`) |

Also added `tests/test_agentic_continuous.py` (3 tests): `--continuous` refuses
below 10 s before importing the pipeline, loops with a 10 s sleep twice and
exits cleanly on interrupt, and one-shot mode does not loop. Live smoke:
`qna.py unified --mode agentic --continuous --interval 5` printed the refusal
and exited 2 in 11.63 s.

Gates after the fixes (re-run after F-19 added evaluator v5): `plan_lint.py`
PASS (242 tasks / 222 done, 0 errors, 14 warnings), `verify_truth.py --check`
PASS (`live_py=1573`, 116 strategies, 46 pages, ahead 81), `quality_gate.py`
exit 0, `check_imports.py` exit 0,
`phantom_gate.py` exit 0 (0 new phantoms), `order_send_gate.py` exit 0,
`verify_archive_manifest.py` PASS (79 tracked files, 23 entries),
`docs_drift_audit.py --check` exit 0 (regenerated `docs/MASTER_DOCUMENT_INDEX.md`
from 1,291 to 1,279 links; 7 gating rows reduced to 0 — two CHANGELOG paths
corrected, five historical moved/intentionally-absent paths allowlisted with
reasons).

Capital remains **NO-GO**; OOS admission remains **0/3**; the current screen is
**2/116 pass** under evaluator v5 on a `CORRUPT`/`UNVERIFIED` BTC cache
(`plan/reports/GATE_CANONICAL_V5_2026-12-11.md`; §6.3 below). None of the above
is admission evidence.

### 6.1 Dashboard suite — 509/509 after quote-mock repair

`npm test` initially reported 4 failures in
`src/components/control/__tests__/risk-check-honesty.test.tsx`. The panel had
since gained a quote-before-POST step (`marketApi.getPrice`) so the risk check
never sends `entry=0`; the test mocked only `apiRequest`, leaving
`marketApi.getPrice` undefined. The test now mocks the quote at 1.085.
`RiskBody` itself was already honest: `isMeasured(data.risk_pct)` accepts a
finite number (including 0) and renders `—` for `null`/`NaN`
(`OpsPanels.tsx:272-276`, `utils.ts:251-253`). Rerun:
`logs/dashboard_vitest_2026-12-11_r3.txt` — **55 files, 509 tests, exit 0**;
`npx tsc --noEmit` exit 0.

### 6.2 Graph chain after `retcodes.py`

`logs/graph_chain_2026-12-11_r3.txt`: `graph_build` exit 0 (999 modules, 2064
edges, 0 syntax errors), `graphify update` exit 0, `graph_filter` exit 0,
`graph_gate` 6/6 PASS, `check_graph_report` PASS (34,996 nodes / 71,729 edges,
report == artifact). Three new self-loops are within the gate's known baseline
handling; no archived path leaked.

### 6.3 Research triage refreshed to v5

**Superseded within this report by evaluator v5.** `scripts/backtest_gate_all.py`
now fills at the next bar's open (`EVALUATOR_VERSION = 5`). Canonical v5 run:
116 evaluated, **2 pass** (`msnr` 0.606 / 898 trades, `msnr_alchemist_pro`
2.448 / 1108), 59 fail, 24 `budget_limited`, 12 `insufficient_trades`, 19
`no_trades`; 46 `ok` rows carry ≥200 trades and 15 have thin 30–199 samples.
The prior v4 pass `probability_distribution` flips to **−2.224** (return
−91.48 %), which is the same-bar fill bias measured, not a strategy
degradation. Report: `plan/reports/GATE_CANONICAL_V5_2026-12-11.md`. Neither
v5 pass has OOS proof; `msnr_alchemist_pro`'s +252.74 % / −14.42 % DD profile
is a look-ahead suspect pending audit.

The paragraph below records the v4 triage as originally written.

`plan/UNIFIED_MASTER_PLAN.md` §55.4 still carried the pre-v4 triage (49
no-trade / 37 failing / 32 passes). It now states the v4 split: 20 `no_trades`,
28 `budget_limited`, 12 `insufficient_trades`, 55 evaluated failures (40 with
≥200 trades, 15 thin), 1 pass. The v4 report gained the same table plus the
explicit decision not to tune on the `CORRUPT` cache: a parameter grid run
there would manufacture an overfit result and present it as research. Walk-forward
coverage remains the 2026-12-10 batch (115 strategies, 4 windows, COMPLETE);
`xgboost_alpha_ml` is still absent and the batch is not re-run on the corrupt
cache.
