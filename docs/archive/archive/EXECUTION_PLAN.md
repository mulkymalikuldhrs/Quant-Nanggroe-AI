# QNA Execution Plan — Mature, Verified

## Resource constraints
- Host: 4 cores/8 threads, 16 GB RAM. Max 2 concurrent workers; 1 heavy job at a time.
- Empty PYTHONPATH always. Targeted tests only. No full pytest without explicit lock.
- No git add -A / commit / push without human approval.

## Waves (O0–O6)
| Wave | Gate | Parallel lanes | Exit evidence |
|---|---|---|---|
| O0 | plan_lint + truth/permission read | coordinator only | eligible task list + closed briefs |
| O1 | journal/evidence inventory | audit strategy, wiring, docs (read-only) | measured vs unmeasured list |
| O2 | strategy candidate has real data | 1 walk-forward worker + 1 independent validation | net-basis reproducible report |
| O3 | permission stays deny-by-default | safety/wiring impl + behavioral tests | reason code, veto path, real acceptance |
| O4 | API contract stable | backend route + dashboard lane with shared contract | 4-state UI with real data or fail-closed |
| O5 | code/data change verified | documentation lane + vault-sync | authority docs aligned, vault mirror done |
| O6 | all evidence gathered | coordinator only | plan_lint, scoped tests, truth check, diff review, honest verdict |

## Concurrency rules
1. Check active processes and host capacity before dispatch.
2. Max 2 active workers; 3rd only after previous task is not running heavy tests/backtests/builds.
3. Only one heavy job at a time (pytest, walk-forward, dashboard build, truth gen, full-repo scan).
4. Never run two pytest sessions concurrently.
5. All workers get explicit root `D:\repositories\Quant-Nanggroe-AI-worktree`.

## Human-gated blockers
- MT5 account identity (resolved to demo 113901763; real capital NO-GO).
- Capital go/no-go (OOS evidence + kill-switch drill + reconciled journal).
- Grabify API surface/licensing.
- Risk limit changes / strategy admission sign-off.

## Success criteria
- DXY wired into regime voting (or dead code removed).
- No raw MT5 order_send outside ExecutionManager.
- Walk-forward uses real refit per fold.
- Evidence hash/approval in permission map.
- Today screen live; all tiles pass honesty contract.
- All gates green (quality, phantom, truth, targeted pytest).
- plan_lint PASS before and after each wave.

## Notes
- This is an execution plan; implementation requires a build agent.
- Subagent briefs in plan/reports/SUBAGENT_BRIEFS.md.