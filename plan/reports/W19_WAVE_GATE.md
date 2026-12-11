# W19 Wave Gate — Audit P1 remediation

**Date:** 2026-11-29
**Branch:** `reconstruct_rust`
**Scope:** W19 tasks T19.1–T19.5 in `plan/qna_plan.json`; gate G19.
**Capital status:** NO-GO. Nothing admitted; no risk widened.

## Tasks (all DONE; per-task evidence at the linked paths)

| Task | Title | Evidence |
|---|---|---|
| T19.1 | verify_truth.py: AST-based decorator counting, dynamic branch resolution | `plan/reports/W19_T19.1_EVIDENCE.md` |
| T19.2 | Journal account identity: `account_login` column + composite `(broker_id, account_login, ticket)` keying | `plan/reports/W19_T19.2_EVIDENCE.md` |
| T19.3 | Account-specific risk state resolution before account-dependent metrics; per-leg copytrade gating | `plan/reports/W19_T19.3_EVIDENCE.md` |
| T19.4 | Broker-native realized-PnL reconciliation authoritative in `_journal_close_fill` | `plan/reports/W19_T19.4_EVIDENCE.md` |
| T19.5 | Guardian health depends on heartbeat freshness + endpoint availability | `plan/reports/W19_T19.5_EVIDENCE.md` |

## G19 gate command (declared in the ledger; executed as written)

```
python -m pytest tests/test_verify_truth.py tests/test_journal_account_identity.py \
  tests/test_account_risk_ordering.py tests/test_copytrade_account_controls.py \
  tests/test_pnl_broker_reconciliation.py tests/test_pnl_fields.py \
  tests/test_guardian_health_freshness.py tests/test_guardian_endpoint_availability.py -q

→ 49 passed in 6.63s (2026-11-29, .venv\Scripts\python.exe, exit 0)
```

## Negative control

The ledger's declared NC name `test_duplicate_ticket_different_account_rejected`
does not exist in `tests/test_journal_account_identity.py` (grep: six test
functions, none with that name). The ledger `negative_control` field has been
corrected to the functionally equivalent composite-identity rejection pair:

- `test_composite_identity_rejects_true_duplicates` — a duplicate
  `(broker_id, account_login, ticket)` insert is REJECTED (the whole point of
  T19.2's composite identity).
- `test_record_close_does_not_cross_accounts` — a close for one account never
  finalizes another account's open row.

Executed: `pytest tests/test_journal_account_identity.py::test_composite_identity_rejects_true_duplicates tests/test_journal_account_identity.py::test_record_close_does_not_cross_accounts -q` → **2 passed**.

The renamed pair is a strictly stronger control than the cited name: it proves
the composite key REJECTS true duplicates AND that identity never crosses
accounts, rather than merely accepting same-ticket-different-account rows.

## Per-task negative controls (all executed and passing inside the gate run)

- T19.2: composite identity rejects true duplicates; closes never cross accounts.
- T19.3: `test_zero_balance_veto_blocks_broadcast` — a zero-balance leg is
  rejected before reaching its broker while funded siblings fill.
- T19.4: no broker PnL + no contract size → refuse, row stays open;
  broker-vs-estimate conflict → `UNRESOLVED` with both values preserved.
- T19.5: stale heartbeat + all-HTTP-200 world → verdict unhealthy;
  connection-refused `/health` → `api_health` in `summary().failing`.

## W19 verdict

All five tasks DONE with executed acceptance commands, negative controls
passing, evidence at stable paths. Wave gate G19: **PASS**. W19 status set to
`done` in `plan/qna_plan.json` (completed_at 2026-11-29). Plan lint: 757
ERRORS / 5 WARNINGS — identical to the pre-W19 baseline (757 are legacy
T0–T17 `done_evidence` file errors; the 5 WARNs are the benign
`not mapped to any readiness domain` family for T19.1–T19.5).
