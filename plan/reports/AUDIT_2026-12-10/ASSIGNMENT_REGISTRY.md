# Assignment Registry — 2026-12-10

Coordinator: OMP. All agents below were engaged as real delegated subagent
sessions; `agent://<id>` is the retained transcript artifact. Status is the
coordinator's, not the agent's self-report. `DONE` means the audit was
delivered and its high-severity claims were re-checked against the current
tree by the coordinator. Remediation completion is tracked separately in
`FINDINGS_REGISTER.md`; an audit being `DONE` does not mean its findings are
fixed.

| ID | Role | Scope | Authority | Status | Artifact |
|---|---|---|---|---|---|
| A01 | PyRustMigrationAudit | 142 Python units vs 19-crate Rust workspace; per-unit port criteria | read-only | DONE | `agent://PyRustMigrationAudit` |
| A02 | SecurityAudit | API auth, secrets, injection, deploy exposure, false-positive test | read-only | DONE | `agent://SecurityAudit` |
| A03 | DependencyAudit | `pyproject.toml`, `uv.lock`, `dashboard/package.json`, Dockerfiles | read-only | DONE | `agent://DependencyAudit` |
| A04 | TechDebtAudit | Dead code, duplicated modules, unreachable paths | read-only | DONE | `agent://TechDebtAudit` |
| A05 | ContinuousOpsAudit | Daemons, schedulers, heartbeat, guardian, restart posture | read-only | DONE | `agent://ContinuousOpsAudit` |
| A06 | QuantResearchAudit | Experiment contracts, walk-forward, DSR/PBO, selection bias | read-only | DONE | `agent://QuantResearchAudit` |
| A07 | RustWorkspaceAudit | 20 members, PyO3 bridges, axum proxy, execution crates | read-only | DONE | `agent://RustWorkspaceAudit` |
| A08 | RepoInventoryAudit | File inventory, tracked vs untracked, generated artifacts | read-only | DONE | `agent://RepoInventoryAudit` |
| A09 | ObservabilityAudit-2 | Metrics, logs, health payloads, PID files, state writer | read-only | DONE | `agent://ObservabilityAudit-2` |
| A10 | DocsPlansAudit | `TRUTH`/`CANONICAL`/`AGENTS`/plans/ADR consistency | read-only | DONE | `agent://DocsPlansAudit` |
| A11 | DashboardUXAudit | 45 routes, error/loading states, a11y, API truthfulness | read-only | DONE | `agent://DashboardUXAudit` |
| A12 | PerformanceAudit | Hot loops, polling, bundle size, per-request MT5 init | read-only | DONE | `agent://PerformanceAudit` |
| A13 | ArchitectureAudit | Scheduler locks, risk state ownership, proxy shadowing | read-only | DONE | `agent://ArchitectureAudit` |
| A14 | ReleaseReadinessAudit | CI, Docker, health probes, backups, versioning | read-only | DONE | `agent://ReleaseReadinessAudit` |
| A15 | AgenticAutonomyAudit | Self-evaluation, lifecycle, auto-evolve reachability | read-only | DONE | `agent://AgenticAutonomyAudit` |
| A16 | BacktestIntegrityAudit | CPCV, leakage, fills, stop/TP threading, annualization | read-only | DONE | `agent://BacktestIntegrityAudit` |
| A17 | ApiContractAudit | Roles, handlers without routes, mount failures, OpenAPI | read-only | DONE | `agent://ApiContractAudit` |
| A18 | StrategyRegistryAudit-2 | 96 CANDIDATE, zero admitted, lifecycle evidence | read-only | DONE | `agent://StrategyRegistryAudit-2` |
| A19 | MarketDataAudit | Provenance, zero volume, missing bars, authenticity gate | read-only | DONE | `agent://MarketDataAudit` |
| A20 | RiskAuthorityAudit | Ceilings, config source, weekly override, kill-switch reset | read-only | DONE | `agent://RiskAuthorityAudit` |
| A21 | ExecutionBrokerAudit | Retcodes, partial fills, DEAL/ORDER keys, paper failover | read-only | DONE | `agent://ExecutionBrokerAudit` |
| A22 | TestingQaAudit | Host-coupled tests, uncollected modules, gate coverage | read-only | DONE | `agent://TestingQaAudit` |
| A23 | PortfolioRiskMathAudit | Leverage/sector checks, VaR sizing, concentration | read-only | DONE | `agent://PortfolioRiskMathAudit` |
| A24 | AdversarialReview | Merge blockers, provenance unsatisfiability, CI gaps | read-only | DONE | `agent://AdversarialReview` |
| A25 | SecurityAudit | Independent re-review of A02's high findings | read-only | DONE | `agent://SecurityAudit` |

## Coverage notes

- 25 distinct assignments, all real subagent sessions. One ID (`SecurityAudit`)
  was reused for the independent re-review; it is a second engagement, not a
  duplicate row.
- No write authority was granted to any specialist. The coordinator applied
  every edit and reran every acceptance command.
- Full audits require this coverage. Routine fixes in this session did not
  re-spawn the full set; findings already in the register were used as input.
- Read-only specialists did not build, run the suite, or regenerate graphs.
