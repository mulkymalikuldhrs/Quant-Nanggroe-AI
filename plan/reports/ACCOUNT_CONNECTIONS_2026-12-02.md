# Account / Broker Connections — 2026-12-02

Status: implemented and locally verified. Capital remains **NO-GO**. This
surface changes *connectivity visibility*, not trading authority.

## What changed

| Area | Path |
|---|---|
| Registry | `quant_nanggroe/accounts/connections.py` |
| API | `quant_nanggroe/api/routes/accounts.py` (`/api/accounts/connections`) |
| Credential store helpers | `quant_nanggroe/api/routes/credentials.py` (`load_store`, `save_store`, `mask_store`, `preserve_omitted_secrets`) |
| Retired bypass | `quant_nanggroe/api/routes/brokers.py` — `POST /api/brokers/register` now returns 410 |
| Startup | `quant_nanggroe/services.py` — registers persisted activated direct-API connections |
| CLI | `qna.py account list|add|edit|remove|test|monitor|enable|disable|activate|deactivate` |
| Dashboard | `dashboard/src/app/accounts/page.tsx`, `dashboard/src/lib/api-client.ts` |
| Tests | `tests/test_account_connections.py` |

## API contract

| Method | Path | Auth | Connects? |
|---|---|---|---|
| GET | `/api/accounts/connections` | any authenticated | no |
| POST | `/api/accounts/connections` | ADMIN | no |
| PATCH | `/api/accounts/connections/{id}` | ADMIN | no |
| DELETE | `/api/accounts/connections/{id}` | ADMIN | no |
| GET | `/api/accounts/connections/{id}/monitor` | any authenticated | no |
| POST | `/api/accounts/connections/{id}/test` | ADMIN | yes, explicit probe |
| POST | `/api/accounts/connections/{id}/activate` | ADMIN + `confirm=true` | no |

`GET` returns masked rows: `has_password/password_last4`, `has_api_key/api_key_last4`,
`has_api_secret/api_secret_last4`; raw secret values never leave the process.

## CLI

```text
python qna.py account list --json
python qna.py account add --name demo --type mt5 --login 111 --server Demo
python qna.py account add --name binance --type direct_api --exchange binance --api-key K --api-secret S
python qna.py account monitor demo
python qna.py account test demo
python qna.py account activate binance --role failover --confirm
```

Non-`data_only` activation without `--confirm` exits 2 and writes nothing.

## Safety invariants

1. **Connectivity ≠ permission.** `enabled`/`role` live in the connection
   registry; `tradable` remains in `data/account_ledger.json`; every order still
   passes kill switch, risk, and permission gates.
2. **No auto-connect.** Add/edit never connect. Only explicit `test` (and an
   explicit MT5X/direct-API probe) connects. `monitor` is read-only.
3. **Default is `data_only`.** New connections cannot become an order
   destination until an explicit ADMIN `activate` with `confirm=true`.
4. **MT5 is never credential-logged-in in-process.** `type=mt5` matches
   already-logged-in terminals through `discover_accounts()`; `type=mt5x` is the
   subprocess gateway path; `direct_api` rejects `exchange=mt5|metatrader5|metaquotes`.
5. **Policy gates command authority.** MT5/MT5X roles above `data_only` require
   `evaluate_account().may_trade`; a denied/unknown identity is stored for
   visibility but cannot be activated or registered.
6. **One secret store.** Secrets stay in `config/credentials.json` using the
   existing ACL/atomic writer. Omitted edit fields preserve the secret; explicit
   `null` clears it. A corrupt store refuses writes (strict load) instead of
   being replaced with defaults.
7. **Old bypass retired.** `POST /api/brokers/register` no longer defaults
   `role=primary` and auto-connects; it returns 410.

## Verification

Command:

```text
env -u QNA_LIVE_TRADING PYTHONPATH=. .venv/Scripts/python.exe -m pytest \
  tests/test_account_connections.py tests/test_account_toggle_api.py \
  tests/test_broker_accounts.py tests/test_api_boots.py -q -p no:cacheprovider
```

Result: **8 passed** for `tests/test_account_connections.py` (2026-12-02); the
four-file regression set is **33 passed**. Negative controls include
MT5-via-`direct_api`, non-ADMIN mutation 403, policy-denied MT5 activation, and
corrupt-store refusal.

CLI smoke (isolated `QNAI_STATE_DIR`, 2026-12-02):

```text
account list --json                      -> exit 0, connections []
account add ... --json                   -> exit 0, role=data_only, masked key/secret
account list --json                      -> exit 0, role=data_only
account activate ... --role failover     -> exit 2, refused without --confirm
account activate ... --role failover --confirm -> exit 0, role=failover
account deactivate ... --json            -> exit 0, role=data_only
```

Dashboard: `npx tsc --noEmit` in `dashboard/` — exit 0 (2026-12-02).

## Residual risks / not proven

- `type=mt5` monitoring only finds a terminal that is already logged in; it
  cannot start or credential-login MT5 by design.
- MT5X remains selected globally by `QNA_BROKER_BACKEND`; the registry does not
  yet route per-strategy to a specific MT5X worker.
- Per-connection monitor values are only as fresh as the terminal/gateway
  response; unknown stays `null`, never `0`.
- No live broker order was sent, and no funded account was touched. Capital
  verdict is unchanged: **NO-GO**.
- The dashboard manager is typechecked, not exercised against a live backend in
  a browser during this session.
