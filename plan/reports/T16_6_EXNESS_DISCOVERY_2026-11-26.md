# T16.6 — Exness account discovery + ledger population

- **Task**: `plan/qna_plan.json` T16.6 (W16)
- **Branch**: `reconstruct_rust`, HEAD `9ecd84bd`
- **Date (UTC)**: 2026-11-26T09:36Z
- **Files**: `quant_nanggroe/exchange/exness_broker.py` (`discover_accounts`),
  `tests/test_exness_discovery.py` (new)

## Behaviour

- `ExnessBroker.discover_accounts()` performs a signed `GET /api/v1/accounts`
  and maps `login, server, name, currency, balance, equity` to account dicts.
  Rows without a numeric login are skipped with a warning; malformed input
  cannot abort the whole discovery.
- `tradable` is always `False` on discovery output. Enabling an account remains
  an operator ledger decision.
- The first discovered login is exposed as `account_login` for correlation; it
  does not bind execution.
- Empty `{"accounts": []}` is an empty result (not a wrapper object).
- Without a credential pair → `[]`, no network. With a half-configured pair →
  `AuthenticationError` rather than a misleading empty list.
- Ledger population uses the existing
  `ExchangeFactory.discover_all_accounts()` path, which persists through
  `account_ledger.record_discovered_accounts()` with `tradable=False` and never
  overrides an existing operator decision. No new write path was added.

## Verification

```text
.venv\Scripts\python.exe -m pytest tests/test_exness_discovery.py -q
5 passed
```

1. Field mapping incl. `tradable=False` and `account_login`.
2. **Negative control**: discovery without credentials returns `[]` and the
   transport fails the test if called.
3. Factory discovery writes `exness:<login>` into the ledger with
   `broker="exness"` and `tradable=False`.
4. Accounts without a numeric login are skipped.
5. Empty account collection → `[]`.

`scripts/check_imports.py` → clean.

## Residual risk

- Ledger file is read/written at the existing `account_ledger.LEDGER_PATH`;
  tests isolate it with monkeypatch. No production ledger was touched.
- A live account list has not been observed (no credentials in CI); field names
  follow the Web API contract and are covered only by mocks.
