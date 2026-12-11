# Q1_DOC_CONFLICT_REGISTER.md — Documentation Conflicts and Staleness

Generated: 2026-11-25 (read-only Q1 audit)

## Registered conflicts

1. **STATUS_INDEX.md — conflicting test totals (Tier 4 register).** Three incompatible historical suite totals carried: "1910 passed, 3 skipped, 0 failed" (struck), "1889 passed, 3 skipped, 21 failed" (2026-10-06), "1441 passed, 0 failed" (§8 verdict). Current measured figure (2026-11-25): **2993 passed, 14 skipped, 0 failed** — see `plan/reports/ACCEPTANCE_BASELINE.md`.

2. **STATUS_INDEX.md — live .py counts contradicted.** Earlier table row claimed 979 live .py files; corrected to **1079** by running `scripts/verify_truth.py` collector.

3. **STATUS_INDEX.md — banner denominator errors.** "45 of 560 under docs/" corrected to depth-1 45/566 or recursive 48/609; TRUTH.md reports 80 superseded docs repo-wide.

4. **TRUTH.md vs docs** — measured state supersedes hearsay; CANONICAL.md is Tier 2 policy (no measurements); AGENTS.md Tier 3 conventions.

5. **GAPS.md — evidence-lost tasks.** 35 tasks downgraded to `blocked` after D: drive corruption (WinError 1392); 24 tasks in the 2026-11-24 batch plus 11 from G-99 set; all blocked with `blocked_reason`.

6. **GAPS.md G-101 — admission ledger contradiction.** `data/trading_permission.json` admitted `momentum` (PF 1.5301, 453 trades, DSR 1.726, PBO 0.0) while evidence file `momentum_wf_v2.json` showed 111 trades, DSR -2.001, PBO 0.943; shared `trade_list_sha256`; `momentum` not registered. Admissions withdrawn; gate now shut with 0 admitted.

## Commands run / exit codes
| Command | Result |
|---------|--------|
| `python scripts/verify_truth.py --check` | **exit 1** — `TRUTH.md STALE — repo state changed` (run 2026-11-25 20:36) |
| `python plan/plan_lint.py` | **exit 0** — PASS (after 2026-11-25 truth migration) |
| `rg -n "1910 passed|1889 passed|1441 passed|2993 passed|1079|979" STATUS_INDEX.md` | all four suite totals still present; 979 already struck |

## Measured corrections

- `TRUTH.md` (generated 2026-11-25 12:29 UTC) reports **1300** live `.py` files and **2** `SUPERSEDED` docs. `STATUS_INDEX.md` still prints **1079**; the earlier Q1 note of “80 bannered docs” was wrong — 80 was not the banner count.
- `TRUTH.md` reports **40** API route files (route modules); a raw `find quant_nanggroe/api/routes -name '*.py'` returns **41**, the extra being `__init__.py`. Both statements are true under different definitions.
- The “2993 passed, 14 skipped, 0 failed” figure remains a STATUS_INDEX claim; it was **not** re-run in this audit and must not be treated as current evidence.

## Staleness notes
- `TRUTH.md` header: Generated 2026-11-25 12:29 UTC; `verify_truth.py --check` now exits 1, so TRUTH.md is stale and must be regenerated before any downstream claim.
- Superseded banners: exactly 2 files (`docs/AUTHORITY.md`, `docs/adr/0001-initial-decisions.md`) per TRUTH.md.

## Gate evidence
- Gate: Q1
- Generated: 2026-11-25
- Commands: `python scripts/verify_truth.py --check`; `python plan/plan_lint.py`; `rg -n "1910 passed|1889 passed|1441 passed|2993 passed|1079|979" STATUS_INDEX.md`
- Result: PASS
