# Autonomous-fund readiness — completed gap assessment (2026-11-26)

Answer to: *what remains before QNA can operate as an autonomous quant
algorithmic system?* This is an evidence report, not a plan of record. The plan
of record remains `plan/UNIFIED_MASTER_PLAN.md`; the executable ledger remains
`plan/qna_plan.json`.

## Measured baseline

| Item | State |
|------|-------|
| Branch / HEAD | `reconstruct_rust` / `9ecd84bd` |
| Ledger | 159 tasks, 29 waves |
| Status | **89 done, 70 blocked** |
| Capital | **NO-GO** |
| W16 (multi-broker, multi-account, native GUI) | **done** — 71 tests pass |
| Q8.3 (soak) | **done** — 114 requests, 0 errors, 1.9 req/s below the 180/min limiter |

## Mapping of the 43-item list to the ledger

Items 1–40 are already first-class tasks. The earlier claim that W17+ items
"belum ada" is wrong; adding duplicates would violate the single-plan rule.

| List items | Ledger task | Status |
|---|---|---|
| 1–3 provenance, quality, replay | Q3.1, Q3.2, Q3.4 | done |
| 4 hypothesis registry | Q4.2 | done |
| 5–7 experiment, backtest, WF/OOS | Q4.3 | done |
| 8 independent validation | Q4.5 | **blocked — O10 reviewer absent** |
| 9 research report | Q4.4 | done |
| 10–11 single path, idempotency | Q2.1, Q2.2, Q2.5 | done |
| 12–14 reconciliation, partial fill, tagging | Q2.5, Q3.3 | done |
| 15 Python↔broker parity | Q2.2, Q2.6 | done |
| 16 per-account kill switch | T16.3 | done |
| 17 multi-account routing | T16.4 | done |
| 18 portfolio limits | Q2.2 + T2b.* | partially covered; see gap G1 |
| 19 kill-switch drill | Q2.4 | done |
| 20 negative controls | Q2.6 | done |
| 21 permission ledger immutable | Q2.2 + Q9.3 | Q2.2 done; Q9.3 **blocked O8** |
| 22–23 Exness + native GUI | T16.5–T16.9 | done |
| 24 broker matrix | T16.5/T16.6 | done (Exness + abstraction) |
| 25 failover/priority | T16.4 | done (explicit, no implicit fallback) |
| 26–28 API/UI truth | Q8.2, Q8.3 | done; UI visual proof absent |
| 29–33 observability, alerting, backup, deploy, CI | Q8.1, Q8.2, Q8.3 | done; Docker build unverified |
| 34 admission gate | Q4.5, Q9.1 | **blocked O10 / O6** |
| 35 generator vs risk authority | Q9.3 | **blocked O8** |
| 36 audit trail | Q2.6 + gap G4 | partial; see gap G4 |
| 37 defect register | Q1.4, Q_FINAL_REPORT | done |
| 38–40 autonomous loop | W2b.3–W2b.9 | **blocked on registry/data** |
| 41 evidence pack | Q_FINAL_REPORT.md | done at wave level |
| 42 capital decision | — | **NO-GO, founder only** |
| 43 live readiness review | gap G6 | not defined |

## Genuine engineering gaps (not yet tasks)

These are the only items that need new ledger entries. Each is proposed with a
test-first acceptance and a negative control; none is implemented.

| ID | Gap | Acceptance | Negative control |
|----|-----|------------|------------------|
| G1 | Capacity/liquidity model (max notional per symbol/regime) | `pytest tests/test_capacity_model.py -q` | order above measured capacity is rejected with reason code |
| G2 | Correlation/concentration runtime guard | `pytest tests/test_correlation_guard.py -q` | correlated cluster above threshold is vetoed pre-send |
| G3 | Independent validator service (separate from generator) | `pytest tests/test_validator_service.py -q` | generator identity cannot approve its own strategy |
| G4 | Tamper-evident audit trail (hash chain, append-only) | `pytest tests/test_audit_chain.py -q` | edited historical row fails verification |
| G5 | Secrets rotation schedule + vault client | `pytest tests/test_secret_rotation.py -q` | expired credential is refused, not retried |
| G6 | Live-readiness gate (separate from "task done") | `python scripts/verify_live_readiness.py` exit 0 | one missing item forces NO-GO |

G3 depends on Q4.5 (independent reviewer); G6 depends on Q9.3 (governance).
They cannot be closed by an agent alone.

## Founder-gated blockers (unchanged)

| Decision | Task | Consequence |
|---|---|---|
| O6 product/MVP approval | Q9.1 | no pilot, no customer evidence |
| O7 legal counsel | Q9.2 | entity/tax/IP/data licensing unresolved |
| O8 governance/capital | Q9.3, Q4.5 | no admission authority, no capital |
| O9 Rust toolchain | Q6.3, Q7.x | no Rust parity or benchmark |
| O10 independent reviewer | Q4.5 | no independent validation evidence |

## Honest completion definition

"100%" means all 159 ledger tasks are `done` with an existing evidence file and
a passing acceptance command — not that every possible feature is built. Today
89 are done and 70 are blocked; 5 of those blocks are founder decisions, and
the rest are destructive cleanup or implementation that has not started.

## Capital statement

Capital remains **NO-GO**. No order, live credential, funded account,
permission change, risk-limit change, or kill-switch reset is authorized by this
report.
