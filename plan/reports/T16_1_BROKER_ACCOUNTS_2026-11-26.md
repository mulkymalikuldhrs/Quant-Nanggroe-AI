# T16.1 — Broker abstraction + account discovery/ledger

Status: **DONE** (2026-11-26)
Wave: W16 | Owner: OMP | Branch: `reconstruct_rust`

## Change

- `quant_nanggroe/exchange/base.py` — `ExchangeInterface` gains concrete
  `discover_accounts()` (default `[]`) and `discover_symbols()` (default
  `get_markets()`), so existing brokers stay instantiable.
- `quant_nanggroe/exchange/mt5_broker.py` — implements `discover_accounts()`
  (connected terminal account, `tradable=False`) and `discover_symbols()`
  (visible MT5 symbols). Discovery failure returns `[]`, never raises.
- `quant_nanggroe/exchange/factory.py` — `ExchangeFactory.discover_all_accounts()`
  discovers on every created/ supplied broker, isolates per-broker failures,
  and persists rows through the ledger.
- `quant_nanggroe/engine/execution/account_ledger.py` — canonical keys are
  `"<broker>:<login>"`; legacy bare-login rows migrate in memory via
  `normalize_ledger()` (later `last_seen` wins, `trades` max, `tradable` never
  OR-ed). `record_discovered_accounts()` writes `tradable=False`; only
  `set_tradable()` (operator path) changes it. Atomic save via `os.replace`.

## Gate evidence

Command:

```
PYTHONPATH="" .venv/Scripts/python.exe -m pytest tests/test_broker_accounts.py -q
```

Output:

```
........                                                                 [100%]
8 passed, 1 warning in 3.85s
```

Regression set (ledger/policy/builder consumers):

```
PYTHONPATH="" .venv/Scripts/python.exe -m pytest tests/test_account_policy.py tests/test_builder_multiterminal.py tests/test_live_engine_broker_ledger.py tests/test_risk_equity_is_per_account.py -q
```

```
47 passed, 1 warning in 4.19s
```

## Negative controls

- `test_unknown_broker_returns_empty_account_list` — broker with no accounts
  produces `{"ghost": []}` and an empty ledger; no fabricated rows.
- `test_discovery_never_enables_trading` — new row has `tradable=False`;
  re-discovery does not flip it.
- `test_operator_toggle_survives_rediscovery` — explicit `set_tradable(True)`
  is preserved; discovery cannot silently disable or enable.
- `test_set_tradable_unknown_account_is_refused` — `KeyError`, not a new row.
- `test_legacy_bare_login_rows_migrate_to_broker_keys` — old rows keep
  `login/server/trades`, gain `broker`, default `tradable=False`.
- `test_duplicate_merge_never_ors_tradable` — legacy + canonical duplicate
  cannot become enabled through migration.
- `test_failing_broker_is_isolated` — a raising broker yields `[]` while the
  other broker's accounts are still recorded.
- `test_mt5_discovery_without_terminal_is_empty` — no terminal means no
  account, no live broker call.

## Not done in this task

- Ledger persistence of multi-account operator toggles in the HTTP API (T16.2).
- Per-account kill switch (T16.3), multi-account execution (T16.4),
  Exness adapter (T16.5–T16.7), native GUI (T16.8–T16.9).
- `account_discovery.py` remains MT5-terminal-specific; the broker interface is
  the multi-broker path.
