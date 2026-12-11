# W25 — API hardening evidence (2026-12-03)

Branch `reconstruct_rust`. Capital **NO-GO**; no permission, risk, broker, or
kill-switch state changed. No commit or push.

## Defects and fixes

| ID | File | Defect | Fix |
|---|---|---|---|
| T25.1 | `quant_nanggroe/api/routes/credentials.py` | `PUT /api/credentials` merged any body into the credential store, so a client could rewrite `brokers[]` (role, enabled, login, server) and bypass the connection surface | rejects a body containing `brokers` with HTTP 400 before load/save |
| T25.2 | `quant_nanggroe/api/routes/accounts.py` | `PATCH /connections/{id}` unregistered before validating the update; a rejected payload removed a working `conn_<id>` registration | persists first, then unregisters/re-registers; restores the prior registration if re-register fails |
| T25.3 | `quant_nanggroe/accounts/connections.py` | `_discover_mt5` reported `execution_eligible` from `may_trade` + `enabled` only, ignoring `role`/`type` | `_discover_mt5` (type=mt5) always reports `execution_eligible=False`; the existing `_public()` type/role gate is now covered by the test |
| T25.4 | `quant_nanggroe/connectors/mt5x_broker.py` | `connect()` overwrote configured login/server from the gateway snapshot without checking identity | refuses connect with `MT5XRefused(code="identity_mismatch")` on login/server mismatch |
| T25.5 | `tests/test_account_connections.py` | MT5 monitor read-only property was asserted only for direct API | new test proves the MT5 monitor path never calls the exchange manager and reports `connect_attempted: false` |

## Negative controls

`tests/test_account_connections.py`:

- `test_credentials_put_rejects_broker_body` — 400, store untouched; a normal body still saves.
- `test_patch_invalid_payload_keeps_registration` — failed update leaves the prior registration in the manager.
- `test_mt5_discovery_requires_role_above_data_only` — same account: `data_only` false, `failover` true.
- `test_mt5x_connect_refuses_identity_mismatch` — stored 111 ≠ snapshot 222 → refusal, `connected` false, login unchanged.
- `test_mt5_monitor_never_touches_exchange_manager` — manager that raises is never reached.

## Commands and results

```
env -u QNA_LIVE_TRADING PYTHONPATH=. .venv/Scripts/python.exe -m pytest \
  tests/test_account_connections.py tests/test_mt5x_broker.py tests/test_broker_accounts.py \
  -q -p no:cacheprovider --basetemp=.tmp_pytest_gate
→ 55 passed in 7.24s (exit 0)

env -u QNA_LIVE_TRADING .venv/Scripts/python.exe plan/plan_lint.py
→ 201 tasks, 185 done, 38 waves, 21 domains; 0 errors, 0 warnings (exit 0)
```

## Independent review

`plan/reports/HERMES_INDEPENDENT_REVIEW_2026-12-03.md` reproduced the 55-pass
gate and confirmed the scanner fix. It found one defect in `connect()`: a
non-numeric gateway login raised `ValueError` instead of a controlled refusal.
Fixed in the same file; regression test
`test_mt5x_connect_refuses_non_numeric_snapshot_login`; the module now runs 14
tests. The review also noted the W25 counts above were written before `T25.6`
existed; they are corrected to 201/185 here.

## Ledger

`W25` done 2026-12-03; `T25.1`–`T25.5` done with `done_evidence` =
`tests/test_account_connections.py`; gate `G25` command updated to the three
existing test modules (the originally drafted `tests/test_api_accounts.py`
does not exist).
