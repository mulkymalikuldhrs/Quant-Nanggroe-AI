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

## 2026-12-12 founder directive — autonomous mode

The founder directed zxaq (this operator) to work autonomously on QNA without further instructions for this scope, and to treat the 22-point request as the working specification: project awareness, folder separation, documentation, Python wiring, a staged Rust migration, plan completion, pipeline completeness, QA documentation, changelog/README accuracy, strategy tuning only where sound, overall upgrade, UI/UX redesign, specialist delegation, multi-aspect review, executable packaging, future research planning, visualizations, a full-Rust UI path, and a truthful "autonomous, self-learning/self-evaluating" endpoint.

**Operating interpretation (recorded so it is not a silent scope cut):**

- "All `.py` become Rust" is executed as the plan's R1–R5 sequence with parity and replay gates, not as a 1:1 rewrite of 1,656 files. A mechanical rewrite would discard a 3,646-test Python runtime and its data provenance; the executable definition of "full Rust" is: every production route and money path served by Rust, parity/replay PASS with no fallback on the covered path, independent review where required, and owner authorization for anything capital-adjacent. The plan ledger and R1–R5 remain authoritative.
- "100% finished" is not a measurable state. The acceptance standard is: every wave's acceptance command exits 0 with an evidence file, every open plan item is DONE or has a precise BLOCKED reason and the exact owner input needed, and no claim exceeds measured evidence. Capital remains NO-GO until the founder authorizes it; an autonomous system must not self-authorize capital, promotion, permissions, or risk limits.
- The owner will not send further instructions. The operator selects the next safe wave, executes it, verifies it, and reports; only founder-owned decisions (data source O5, independent reviewer, R2–R5 authorization, secret rotation/history-scrub scope, soak/DR approval, commit/push approval) are escalated, each as a one-line decision with options.

**Execution rules for this mode:**

- Max three concurrent Orca **write** workers, one writer per file, disjoint scopes; read-only §17 specialists may run concurrently within host memory/disk limits. The coordinator reruns every acceptance command; a worker's self-report is not evidence.
- Before compiling or installing anything, check free disk: below 6.0 GB freezes compilation. Default execution is background/hidden for long jobs, with logs and process/task evidence; no foreground consoles that obscure the owner's work.
- Preserve all pre-existing modifications, untracked files, datasets, and generated artifacts. No commits, pushes, resets, cleans, mass deletes, or broad formatters without explicit founder approval.
- No live orders, capital movement, funded accounts, broker credentials, secret disclosure, permission changes, risk-limit changes, kill-switch resets, strategy promotions, or production deployment. Paper/simulated only unless the founder explicitly authorizes a specific action.
- Missing, stale, contradictory, or irreproducible evidence means BLOCKED/DENY, never optimism. Every report states what was executed and observed, what is partial, and what is blocked.

**Wave plan (each wave closes only with its acceptance command + evidence):**

- W0 — Truth audit: reconcile README/CHANGELOG/STATUS_INDEX/TRUTH/ACTIVE_DOCUMENTS with measured state; separate wrong vs stale vs unverifiable. (Running 2026-12-12.)
- W1 — R1 remaining Rust units (trading_permission, manager, constants, kill_switch, exit_manager) with parity/replay and an app route that uses them with no fallback; packaging verification (Linux target, native dependencies, single-file vs bundled); UI redesign brief + tokens + prototype. (Running 2026-12-12.)
- W2 — Engineer-safe plan items: T7.3 mypy baseline/exclusions and CI alignment (no history scrub), Q8.3 DR/deployment checks that do not need a soak window, documentation/registers cleanup, repository inventory/tidy that does not delete user work.
- W3 — Strategy evidence upgrades that do not tune blind: PBO/deflated Sharpe measurement, regime/window splits, Monte Carlo uncertainty, provenance-first data work after founder O5. No promotion without independent review + founder authorization.
- W4 — UI implementation only after API parity and a scoped brief; keep the working dashboard and the money path intact. Then Linux/standalone packaging decision and a clean-room smoke.
- W5 — Bounded proposal-only self-improvement loop: reproducible artifacts, risk of each proposal, named human decision, no auto-promote/auto-risk-change.

**Standing statement for every report:** QNA capital is NO-GO; no live order can be placed by this work; claims are limited to what was executed and observed; "autonomous" means the operator selects and runs safe waves without being asked, not that the system may spend capital or admit strategies on its own.
