# Plan status — 2026-12-04

Source of truth: `plan/qna_plan.json` (validated by `plan/plan_lint.py`).

## Snapshot

| Status | Tasks |
|---|---:|
| done | 190 |
| blocked | 13 |
| deferred | 3 |
| **total** | **206** |

Waves: 31 done, 7 blocked, 1 deferred.

## Done

190 tasks across W0–W26 and Q0–Q10. The latest completed work in this session:

- `d02a0d96` — portable repository paths (`README.md`, cleanup script, strategy adapter docstring).
- `d5bc648a` — LLM credential hardening (blank key preservation, base-URL redirect refusal, invalid-config handling).
- `AGENTS.md` — new "Repository Guidelines" section added above the preserved authoritative operating rules.
- Gates at the previous tree: `quality_gate.py` PASS, `phantom_gate.py` PASS, `check_imports.py` clean, `plan_lint.py` 0 errors, `verify_truth.py --check` up to date.

## Blocked (13)

| Task | Wave | Blocker |
|---|---|---|
| T7.3 | W4 | CI/runbook/security gate needs owner action A1 (`TRUTH.md` regeneration in the CI order) |
| T10.4 | W10 | Weekly self-eval review + six-agent council not scheduled |
| T10.5 | W10 | Monthly 50-agent council not scheduled |
| T13.4 | W13 | Strategy promotion still gated on `promote_strategy.py` and GateEvidence |
| R1 | W2A | Rust port of `engine/risk` has no contract/parity baseline |
| R2 | W2A | Rust port of `engine/execution` + `exchange/mt5_broker` has no contract/parity baseline |
| R3 | W2A | Rust port of `engine/agentic` + journal/scheduler has no contract/parity baseline |
| R4 | W2A | FastAPI→axum parity contract not specified |
| R5 | W2A | Strategies/backtest/walk-forward port not specified |
| Q4.5 | Q4 | Independent validation/admission dossier; reviewer O10 unassigned |
| Q6.3 | Q6 | Rust toolchain installed, but port/keep matrix is a stub; needs O9 authorization plus CI/SBOM/license policy |
| Q7.1 | Q7 | Core Rust parity/replay/benchmark depends on Q6.3 |
| Q7.2 | Q7 | Risk/execution parity/staged rollout depends on Q6.3 |

## Deferred (3)

| Task | Wave | Reason |
|---|---|---|
| Q9.1 | Q9 | Product/customer validation is out of scope for the personal-use deployment (AGENTS §8.2) |
| Q9.2 | Q9 | Entity/tax/IP/investment-law counsel not applicable without external capital |
| Q9.3 | Q9 | Governance/capital-separation materials not applicable without external capital |

## Walk-forward integrity: do not re-run to chase a GO

- The existing OOS result already exists and is a **MEASURED FAIL**; it is not replaced by re-running the same window.
- `plan/reports/T13_WALK_FORWARD_V2_MEASURED.md` and `plan/reports/WF_T12_2.md` use BTC-USD 730 daily bars (2024-11-25..2026-11-24, 7 folds). The binding constraint is data, not parameter tuning.
- A rerun of that window is not fresh OOS. Any new campaign must be a newly pre-registered hypothesis on genuinely unseen data, explicitly labelled exploratory; do not relabel a retune as new evidence.

## Rust: not 100%, and not approvable by this session
- The toolchain exists (rustc/cargo 1.100.0) but Q6.2 is a stub and Q6.3 is blocked.
- `AGENTS.md` §5 forbids a blind Python→Rust rewrite. Each component needs a captured Python baseline, a written contract, deterministic replay fixtures, parity tests, benchmarks, security review, and rollback criteria before porting.
- The correct next action is to complete Q6.2 (port/keep matrix) and Q6.3 (O9 authorization, CI, SBOM, license policy). R1–R5 and Q7.1–Q7.2 follow from those; they cannot be marked done in advance.

## Live trading: NO-GO

- `CANONICAL.md` and `AGENTS.md` §3 keep capital at **NO-GO**.
- PF and trade-count thresholds are necessary gates, not proof of durable alpha. Admission also needs broker deal reconciliation, DSR/PBO, walk-forward stability, costs/capacity/tail risk, independent validation, human admission, and explicit founder authorization of account and amount.
- This session cannot grant live trading, change permissions, alter risk policy, or clear a kill switch. Those are founder-reserved decisions.

## Worker notes

- Hermes path review ran and found real README defects: a missing `requirements.txt` in Quick start and a malformed top-level listing. Both were corrected.
- Four read-only scout research jobs (core source, tests, config/build, scripts/docs) failed with provider `503 no provider is available`; their research was performed directly instead.
- One Orca worker dispatch (`ctx_482df07a1814`) failed with `Terminal closed by operator request` and remains released.
