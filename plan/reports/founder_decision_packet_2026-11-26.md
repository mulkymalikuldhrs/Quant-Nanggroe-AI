# Founder decision packet — remaining QNA blockers

Generated: 2026-11-26
Repository: `C:\qna_main` · branch `reconstruct_rust`
HEAD: `9ecd84bd6d819b77ecbcf584f00d3c6269db093d`
Worktree: 114 pre-existing changed/untracked entries, preserved
Capital: **NO-GO** · admitted strategies: **0**
Readiness: **25.0/120** (`scripts/readiness_score.py --json`, exit 1)

This packet lists only decisions an agent cannot make. Granting a decision here
does not admit a strategy, authorize live trading, or move capital.

## Decisions requested

| ID | Decision | Blocks | Agent recommendation |
|---|---|---|---|
| O6 | Product/MVP scope; approve or reject pilot-user access and pricing research | Q9.1 | Approve a narrow research/decision-support scope. Do not claim fund or return capability. |
| O7 | Engage Indonesian legal/tax/IP and investment-law counsel | Q9.2 | Engage counsel before any external user, data redistribution, or performance claim. |
| O8 | Record governance: admission authority, halt authority, capital separation, audit retention | Q9.3 | Written separation-of-duties record; no agent holds capital authority. |
| O9 | Install Rust toolchain and authorize a port | Q6.3, Q7.1, Q7.2 | **Defer.** Q6 found no measured compute bottleneck (startup is import-bound). A toolchain alone does not justify a port. |
| O10 | Appoint an independent reviewer (not OMP) for strategy evidence | Q4.5, Q7.2 | Appoint one before any admission or money-path port. Dossier is ready at `plan/reports/q_gates/Q4_INDEPENDENT_VALIDATION.md`. |
| A1 | Authorize regeneration of `TRUTH.md` | T1.6, CI truth gate | Approve a backed-up regeneration via `scripts/verify_truth.py`. The file is generated and currently stale; do not hand-edit. |
| A2 | Authorize commit/push of the current worktree | T0.3, G3.3 | Approve an explicit file manifest first. 114 pre-existing entries must not be swept into an unreviewed commit. |
| A3 | Authorize recovery planning for the lost `D:`/`E:` volumes | 63 legacy tasks | Plan recovery read-only before any repair or write. Do not use the suspect disk as a working target. |

## Why these are not agent decisions

- **O6/O7/O8:** product, legal, and capital authority are reserved to the owner
  by `AGENTS.md` §3 and `CANONICAL.md`. Q9.1–Q9.3 drafts exist and explicitly
  state they are not evidence.
- **O9:** the ledger records "Rust toolchain installation and port go-ahead" as
  an owner decision. Q6.1 measured no bottleneck that justifies a port.
- **O10:** OMP may not self-certify its own evidence. Q4.5 requires an
  independent human verdict.
- **A1:** `TRUTH.md` is generated and currently modified in the worktree.
  Regeneration would overwrite local content; a backup and explicit approval
  are required.
- **A2:** `AGENTS.md` §9 forbids reset/clean and requires preservation of
  uncommitted work.
- **A3:** the lost volumes are evidence sources for 63 legacy tasks; repair
  before recovery planning risks further loss.

## Current measured state

| Gate | Exit | Remaining task |
|---|---:|---|
| Q0 | 0 | — |
| Q1 | 0 | — |
| Q2 | 0 | — |
| Q3 | 0 | — |
| Q4 | 1 | Q4.5 (O10) |
| Q5 | 0 | — |
| Q6 | 1 | Q6.3 (O9) |
| Q7 | 1 | Q7.1, Q7.2 (O9, O10) |
| Q8 | 1 | Q8.3 soak reopened (HTTP 429 under test) |
| Q9 | 1 | Q9.1, Q9.2, Q9.3 (O6/O7/O8) |

Ledger: 148 tasks, **77 done / 71 blocked**, `plan_lint.py` PASS.
No task is `ready`; every remaining task has a named blocker.

## Exact commands that will be run after approval

```
# A1 — TRUTH.md regeneration (only after backup)
cp TRUTH.md plan/reports/backups/truth_regen_2026-11-26/TRUTH.before.md
.venv/Scripts/python.exe scripts/verify_truth.py
.venv/Scripts/python.exe scripts/verify_truth.py --check

# A2 — commit only after a reviewed manifest
#   use the repository commit workflow; never git add -A
git status --short
git diff -- <reviewed paths>

# O9 — only if the owner grants installation and a measured port case
rustup toolchain install stable --profile minimal
rustc --version && cargo --version

# After O10 appointment
.venv/Scripts/python.exe scripts/verify_q_gate.py Q4 --task Q4.5
```

## Evidence

- `plan/reports/q_gates/Q_FINAL_REPORT.md` — full Q0–Q9 status.
- `plan/reports/goal_reaudit_2026-11-26.md` — independent re-audit and
  subagent corrections.
- `plan/reports/q_gates/Q4_INDEPENDENT_VALIDATION.md` — reviewer dossier.
- `plan/reports/q_gates/Q9_PRODUCT_VALIDATION.md` — O6 protocol (not executed).
- `plan/reports/q_gates/Q9_LEGAL.md` — O7 counsel intake (not legal advice).
- `plan/reports/q_gates/Q9_GOVERNANCE.md` — O8 governance packet (not authority).
- `plan/reports/legacy_reconciliation.md` — 63 legacy blockers by category.

## Explicit non-authorizations

This packet does not authorize: live trading, funded-account access, credential
use, permission-ledger edits, risk-limit changes, kill-switch reset, capital
movement, production deployment, destructive cleanup, or deletion of evidence.
