# Q5_PRODUCT_THESIS.md — Product Thesis, MVP Boundary, Success Metrics

Generated: 2026-11-25

## Thesis (evidence-bound)

QNA's defensible near-term product is **an auditable quantitative research and
decision-support system**, not an autonomous trading fund. The repository
already has the expensive parts of that product (strategy registry, walk-forward
harness, execution gateway, kill switch, API, dashboard). What it lacks is the
evidence chain that would make a trading claim credible: 0 admitted strategies,
1 positive Sharpe out of 96 registrations, no reconciled journal, no DSR/PBO on
the measured set, and no hypothesis registry.

Selling trading performance now would be selling an unmeasured claim. Selling
the **research-to-evidence pipeline** is supportable because the pipeline can be
inspected and its failures are visible.

This is a recommendation, not an approved business decision. Product scope,
pricing, and any external-facing claim remain human-owned (O6).

## Who it is for

| User | Job to be done | Current support |
|------|----------------|-----------------|
| Quant researcher | register a hypothesis, run purged WF, see honest verdict | partial (no hypothesis registry) |
| Risk reviewer | see admission evidence, halt, reconcile | partial (gate exists; journal unreconciled) |
| Operator | know if the system is halted, what is permitted | yes (health, kill switch) |
| Founder/investor | judge readiness without reading code | `TRUTH.md` stale; final report needed |

## MVP boundary

**In scope**

1. Single-operator, single-host deployment.
2. Strategy registry + walk-forward with purge/embargo and net costs.
3. Hypothesis → experiment → verdict records (minimum schema in
   `Q4_HYPOTHESIS_PROTOCOL.md`).
4. Immutable evidence artifacts with hashes.
5. Fail-closed execution gateway and kill switch, demo/paper only.
6. Reconciled journal, or explicit unresolved states.
7. Dashboard that shows measured vs unmeasured vs admitted.
8. Audit export (`Q_FINAL_REPORT.md`, evidence paths, exit codes).

**Out of scope**

- live capital, funded accounts, or any claim of profitability;
- multi-tenant SaaS, billing, SSO;
- autonomous strategy promotion;
- broker expansion beyond MT5;
- Rust port as a product feature;
- mobile client.

## Success metrics (measurable, not vanity)

| Metric | Baseline 2026-11-25 | MVP target |
|--------|---------------------|------------|
| Strategies with complete evidence (PF/DSR/PBO/trade hash) | 0 | every admitted strategy |
| Admitted strategies with human sign-off | 0 | ≥ 1 or explicit "none" decision |
| Journal rows reconciled or explicitly unresolved | 21/72 with exit evidence | 100% classified |
| Duplicate journal tickets | 0 | 0 |
| Hypothesis records | 0 | 1 per experiment |
| API contract security schemes documented | 0 | 1 |
| Reproducible gate with exit code | Q0–Q3 partial | all executable gates |
| Time to reproduce a verdict from artifacts | unknown | < 1 hour |
| Stale generated docs | `TRUTH.md` stale | 0 |

Metrics are deliberately about **evidence completeness**, not returns. A
capital-admission decision cannot be an MVP success metric while capital is
NO-GO.

## Kill criteria

Stop or re-scope the product if, after the MVP:

- no strategy clears a net-of-cost, multiple-testing-corrected gate;
- journal reconciliation cannot reach 100% classification;
- the evidence pipeline cannot be reproduced from a clean checkout;
- operation requires credentialed live access to demonstrate value.

## Gate evidence
- Gate: Q5
- Generated: 2026-11-25
- Commands: `test -s plan/reports/q_gates/Q5_PRODUCT_THESIS.md`; baselines cross-checked against Q3/Q4 artifacts
- Result: PASS
