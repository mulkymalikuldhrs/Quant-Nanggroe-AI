# T8.2 — Diff review and commit (2026-12-02)

Scope reviewed: `7070102f38..HEAD` on `reconstruct_rust`, i.e. commits
`be8d8be229` (fix set) and `83c04d2d0b` (T8.1 evidence).

```text
git log --oneline -4
83c04d2d docs: T8.1 verification evidence and ledger closure
be8d8be2 fix: gitleaks allowlist, watchdog key removal, suite isolation
7070102f fix(hygiene): invariant-based gate, real graph artifacts, secret scan triage
faa0fd9c chore(truth): regenerate TRUTH.md after push (ahead=0)

git status --porcelain
 M quant_nanggroe/engine/risk/kill_switch.py
```

## Per-path review

| Path | Change | Disposition |
|---|---|---|
| `.gitleaks.toml` | new allowlist | Scoped to vendored/fixture/generated false positives only; `.env`, `.hermes/**`, `config/freqtrade.json`, `session.md`, `CANONICAL.md` deliberately stay reportable. Justified in T7.3 report. |
| `scripts/qna-watchdog.py` | hardcoded Alpha Vantage key removed | Now requires `QNAI_ALPHA_VANTAGE_API_KEY`; missing key logs an error and returns `False` instead of falling back. Tested by import/compile gate. |
| `docs/REPO_LAYOUT.md` | root allowlist 32 → 36 | Rows added for tracked root files; `tests/test_repo_root_allowlist.py` passes. |
| `tests/*` (7 files) + `quant_nanggroe/tests/*` (2 files) | isolation repairs | Settings cache clear, risk-stub `check_total_concentration`, time-relative self-eval, measured book count, integrity-meta assertion form. No test was skipped, xfailed, or weakened to force green. |
| `tests/test_entrypoint_kill_switch.py` | removed embedded `D:\` literal from its own guard | Guard still asserts the prefix is absent, built at runtime; quality PATH gate now passes without widening its allowlist. |
| `plan/reports/q_gates/T7_3_SECRET_SCAN_2026-12-02.md` | scan rows + CI mirror state | Evidence only; T7.3 remains **blocked** on credential rotation and the mypy decision. |
| `plan/reports/T8_1_VERIFICATION_2026-12-02.md` | new | Reproducible T8.1 evidence. |
| `plan/qna_plan.json` | T8.1 → done | Depends on commands above. |
| `TRUTH.md` | regenerated | Only via `scripts/verify_truth.py`; `--check` clean after regeneration. |

## Excluded on purpose

- `quant_nanggroe/engine/risk/kill_switch.py` remains **modified and
  uncommitted**. It is pre-existing founder work, not produced by this wave.
  Taking it would mix unrelated risk-path changes into a test-hygiene commit.

## Commit strategy

Two one-purpose commits, explicit path selection only; no `git add -A`, no
reset/clean, no history rewrite. `kill_switch.py` excluded from both.

## Push status

**Local-only.** `origin/reconstruct_rust` is 3 commits behind local HEAD
(`7070102f38` was already unpushed). Push requires founder approval per
AGENTS §15; no push was performed.

## Verdict

Diff contains only intended paths plus the known uncommitted founder file. No
stray artifacts, no generated-directory churn, no credential material added.
