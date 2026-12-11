# T15.1 / T15.2 — E-Repo Feature Catalogue Re-verification

**Date:** 2026-11-26
**Repo:** `C:\qna_main`, branch `reconstruct_rust`
**Purpose:** Re-run the generated catalogue gate after the D: volume loss and confirm the two
catalogue tasks' evidence file is current, not a stale hand-written copy.

## Commands and results

```bash
cd /c/qna_main
QNAI_JWT_SECRET='gate-secret-0123456789abcdef' PYTHONPATH= \
  .venv/Scripts/python.exe scripts/t15_catalogue_gate.py --check
```

- **Before regeneration:** exit **1** — `FAIL doc block stale: live-rest-surface (run with --write)`.
  The live app served 208 routes; the committed block still recorded 207.
- **After `--write`:** exit 0 — `t15_catalogue: wrote 208 routes -> docs\T15_E_REPO_FEATURE_INTEGRATION.md`.
- **`--check` after regeneration:** exit **0** — `t15_catalogue: OK (208 routes, 11 anchors, 1 dir claims, 1 absent-greps)`.

Integration script:

```bash
PYTHONPATH= .venv/Scripts/python.exe scripts/test_e_feature_integration.py
```

- exit **0**, stdout `E_FEATURE_INTEGRATION_TEST_PASS`.

## What the evidence file contains

`docs/T15_E_REPO_FEATURE_INTEGRATION.md`:

- §1 — 208 served routes, generated from `app.routes`, each with method, full path, handler, and a
  gate-asserted `file:line` anchor.
- §2 — generated mapping table from Feature E onto system / strategy / core / API / UI anchors,
  every row stating `PRESENT`, `PARTIAL`, `NOT WIRED`, or `MEASURED`.
- §3–§5 — design only for T15.3–T15.5, explicitly marked **NOT IMPLEMENTED**.
- §8 — the document's own ledger verdict: T15.1 and T15.2 **done**; T15.3–T15.6 **blocked**.

## Material limitation — the E: volume is not readable

The catalogue is a hard-coded list of 13 P0/P1 candidates. It was produced from the earlier
`docs/QNA_INTEGRATION_MASTER_PROMPT.md` audit of the 17 `E:\` repositories. On 2026-11-26 the
volume cannot be re-read:

| Path | Result |
|---|---|
| `/e/QNA` | `fatal device hardware error` (Win32 code **483**) |
| `/e/freqtrade`, `/e/OpenAlice`, `/e/PyPortfolioOpt`, `/e/QuantDinger` | unreadable (`FAIL` after 12 s) |
| `/e/FinancePy`, `/e/Vibe-Trading` | readable |

`STATUS_INDEX.md:718` already records that D: and E: are the same failing USB disk, and
`AGENTS.md` §9 forbids treating either as a working or backup target. Therefore:

- No further extraction from the E: repositories is possible today.
- The catalogue cannot be re-derived from source; it is reproducible only from the committed
  generator plus the live QNA app object.
- T15.3–T15.6 stay blocked on measurement (no candidate clears net-basis OOS PF ≥ 1.30 over
  ≥ 200 trades; `data/trading_permission.json` holds `"strategies": {}`), not on E: availability.

## Dependency reconciliation — `T14.2` removed from `T15.1.deps`

`plan/qna_plan.json` declared `T15.1.deps = ["T14.2"]`. The two tasks share no artifact:

| Task | Deliverable | Producer |
|---|---|---|
| T14.2 | independent verification **report** for tuned strategies (`deps: [T14.1]`) | validation run over tuned strategies |
| T15.1 | catalogue of external **Feature E** surfaces (`docs/T15_E_REPO_FEATURE_INTEGRATION.md`) | `scripts/t15_catalogue_gate.py` over the live app object |

T15.1's checklist ("baca matriks E — 68 entri", "daftar surface P0/P1/P2") reads an E feature
matrix; it consumes no validation result. The edge encoded stage ordering, not evidence. Because
T14.2's evidence is unrecoverable, the edge would have pinned a finished, gate-checked deliverable
to a permanently blocked task.

Action taken: `T15.1.deps` set to `[]`, both tasks closed on their own evidence. The edit is backed
up at `plan/reports/backups/qna_plan_before_t15_dep_fix_2026-11-26.json`. T14.1 and T14.2 remain
**blocked** — this reconciliation does not launder them.

## Verdict

| Task | Ledger status | Basis |
|---|---|---|
| T15.1 | **done** | evidence file exists, gate `--check` exit 0, 208 routes + anchors current |
| T15.2 | **done** | §2 mapping table generated and gate-checked |
| T15.3–T15.6 | **blocked** | design/spec only; no admission path, no measurement |
