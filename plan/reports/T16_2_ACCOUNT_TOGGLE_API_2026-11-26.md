# T16.2 — Account toggle API + dashboard account page

- **Task**: `plan/qna_plan.json` T16.2 (W16)
- **Branch**: `reconstruct_rust`
- **HEAD**: `9ecd84bd`
- **Date (UTC)**: 2026-11-26T07:43Z
- **Status**: done

## What changed

| File | Change |
|---|---|
| `quant_nanggroe/api/routes/accounts.py` (new) | `GET /api/accounts/ledger`, `POST /api/accounts/discover`, `POST /api/accounts/{login}/toggle` |
| `quant_nanggroe/api/app.py` | Registers the accounts router; removes the legacy `trading.get_account_ledger` alias |
| `quant_nanggroe/api/routes/trading.py` | Deletes the superseded `/accounts/ledger` handler (clean cutover) |
| `tests/test_account_policy.py` | Verdict-disclosure test retargeted to `accounts._composed_row` |
| `tests/test_account_toggle_api.py` (new) | 8 tests: 403 / 404 / disable / 409 / composition / stale-flag / discovery / discovery auth |
| `dashboard/src/app/accounts/page.tsx` (new) | Operator page: policy status, operator switch, effective tradability, refusal reason |
| `dashboard/src/app/api/accounts/discover/route.ts` (new) | Next proxy for discovery |
| `dashboard/src/app/api/accounts/[login]/toggle/route.ts` (new) | Next proxy for toggle (numeric-login guard) |
| `dashboard/src/lib/api-client.ts` | `accountsApi` + `AccountLedgerRow` / `AccountsLedgerResponse` / `DiscoverAccountsResponse` |
| `dashboard/src/components/layout/sidebar.tsx` | Adds `/accounts` nav entry |
| `dashboard/src/components/control/OpsPanels.tsx` | Ledger probe retargeted from `/api/trading/accounts/ledger` |

## Authority model

`tradable = policy_may_trade AND operator_enabled`.

- Discovery writes `tradable=False`; it cannot enable.
- Enabling a policy-denied account → HTTP 409, file unchanged.
- Disabling is always allowed.
- A stale `tradable=true` row renders as blocked when the policy denies it
  (`refusal_reason` names the policy reason).

## Verification (executed)

```text
.venv\Scripts\python.exe -m pytest tests/test_account_toggle_api.py tests/test_account_policy.py -q
32 passed, 1 warning in 5.50s   (exit 0)

cd dashboard && npx tsc --noEmit
exit 0

cd dashboard && npx next build
Compiled successfully; routes present in .next/routes-manifest.json:
  /accounts
  /api/accounts/ledger
  /api/accounts/discover
  /api/accounts/[login]/toggle
```

## Negative control (proven)

`test_toggle_requires_admin` — VIEWER `POST /api/accounts/111/toggle` → **403**,
and the on-disk `tradable` flag remains `false`.

`test_enabling_a_policy_denied_account_is_409` — ADMIN enable request for an
account the policy refuses → **409**; file remains `false`.

`test_discovery_never_enables_an_account` — discovery inserts the row with
`operator_enabled=false`, `tradable=false`, even when `QNA_TRADABLE_ACCOUNTS`
would permit the policy to trade it.

## Residual risk

- `GET /api/accounts/ledger` keeps the pre-existing read access (any caller that
  passes `AuthMiddleware`); only writes require ADMIN.
- The ledger has no `trade_mode`, so the policy verdict for historical rows is
  the conservative UNKNOWN path. Live per-terminal state stays at
  `/api/trading/accounts`.
