# QNA Autonomous Execution Charter
Date: 2026-11-26
Status: Founder-authorized direct technical execution

## Mission

QNA is a personal, proprietary autonomous quantitative intelligence and investment system. Its purpose is to research markets, discover and validate strategies, manage the founder's own portfolio risk, execute only authorized decisions, monitor operations, and improve from reproducible evidence. SaaS, external clients, third-party AUM, fundraising, and commercialization are not current objectives.

## Roles and authority

- **Founder:** system owner and final authority over capital, broker/account access, risk policy, strategy admission, trading permissions, live deployment, and reserved decisions.
- **OMP:** sole technical planner and executor under the founder's 2026-11-30 reauthorization (`AGENTS.md` §15): repository inspection, architecture, implementation, tests, documentation, evidence, worklog, and production-readiness tracking. Must report limitations and failed verification honestly.
- **ChatGPT / Desktop Commander:** not authorized to plan or write QNA while §15 is in force. Do not start, restart, or send implementation work to it unless the founder explicitly reauthorizes that path.
- **Subagents/Orca workers:** authorized for independent, non-overlapping slices under `AGENTS.md` §16 (max three concurrent, exact write scope, coordinator reruns every acceptance command). They may not edit another worker's files or commit/push. Keep one technical writer per file.
- **Independent quantitative reviewer:** required to reproduce and challenge material strategy-performance claims before any strategy is admitted. OMP must not present its own implementation or research as independent validation.

This charter was superseded on 2026-11-30 by the founder's reauthorization of OMP as sole executor (`AGENTS.md` §15). The historical 2026-11-26 assignment is preserved above as provenance; it is not silently rewritten. Historical decisions and worklogs remain provenance.

## Operating mode

Proceed through concrete engineering work rather than planning-only cycles. Each audit must produce a code change, verified defect disposition, or a precisely evidenced blocker. Prioritize the shortest safe path toward a working production system. Keep the existing Unified Master Plan and task ledger authoritative; do not create competing master plans.

Preserve all pre-existing modified files, untracked files, local data, and user work. Before changing authoritative or generated artifacts, capture a recoverable backup. Use narrow edits, explicit tests, and evidence. Never run concurrent pytest processes against the same temporary directory.

## Non-negotiable safety boundaries

- No live orders, capital movement, funded-account access, or production deployment without explicit founder authorization.
- No secret disclosure, credential extraction, or credential fallback.
- No agent may grant itself permissions, relax risk limits, promote a strategy, reset the systemic kill switch, or override a founder policy.
- No destructive cleanup, mass deletion, force reset, force push, or commit/push without explicit founder approval.
- Missing, stale, contradictory, or irreproducible evidence means BLOCKED/DENY.
- An execution is successful only after a broker-confirmed fill. Rejected, missing, or partial results must never be represented as a completed trade.
- Risk-reducing exits must remain possible under the applicable kill-switch policy; they must be explicitly classified and tested.

## Production-readiness definition

Production-ready means the complete personal operating loop is implemented and verified: reliable market data and lineage; research and experiment tracking; unbiased backtesting and out-of-sample validation; independent strategy review; portfolio construction and position sizing; pre-trade risk and permission enforcement; broker execution and fill reconciliation; durable journal and audit trail; monitoring, alerting, backup and recovery; and bounded self-improvement.

Autonomy does not mean self-authorization. Strategy promotion, permission changes, risk-policy changes, and capital deployment remain founder-controlled. No profitability guarantee is implied.
