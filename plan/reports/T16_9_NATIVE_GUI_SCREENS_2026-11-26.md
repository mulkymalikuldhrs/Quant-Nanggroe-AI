# T16.9 — Native GUI six screens + honesty contract

- **Task**: `plan/qna_plan.json` T16.9 (W16, P5), depends on T16.8
- **Branch**: `reconstruct_rust`, HEAD `9ecd84bd`
- **Date (UTC)**: 2026-11-26T17:30Z
- **Files added**: `gui/screens/today.py`, `portfolio.py`, `risk.py`,
  `activity.py`, `intelligence.py`, `operations.py`,
  `tests/test_gui_screens.py`

## Behaviour

| Screen | Endpoints |
|---|---|
| Today | `/api/readiness`, `/api/portfolio/summary`, `/api/portfolio/risk`, `/api/qna-status` |
| Portfolio | `/api/portfolio/summary`, `/api/trading/positions`, `/api/portfolio/risk` |
| Risk | `/api/readiness`, `/api/portfolio/risk`, `/api/agents/kill-switch/status`, `/api/risk-config` |
| Activity | `/api/trading/history`, `/api/trading/orders`, `/api/monitor/audit` |
| Intelligence | `/api/monitor/regime`, `/api/market/signals`, `/api/macro/fomc/events`, `/api/market/orderbook/{symbol}` |
| Operations | `/api/system/health`, `/api/system/doctor`, `/api/system/guardian`, `/api/security/events` |

Honesty rules enforced in `gui/honesty.py` and `gui/widgets.py`:

- `None`, non-finite numbers, and bools render `—`. A measured `0` renders
  `0.00`. The two are never conflated.
- `format_pct` requires the caller to state `fraction=`; no implicit 100×.
- An empty state requires both a cause and an operator action
  (`empty_message` raises without either).
- Every value tile carries a `Provenance(source, as_of)` label; the header
  starts at `provenance: not reported` and is replaced on render.
- HTTP 503 / transport failure renders `STOP — backend unavailable` on the
  shared status page, never a degraded badge and never a stale number.
- Portfolio has no unresolved-exit field in the summary payload, so the tile
  says exactly that and directs the operator to the journal — it does not
  render `0`.
- Operations with zero health components prints "This is NOT a healthy
  system" rather than an empty table that reads as healthy.
- Intelligence queries the order book for `QNA_GUI_SYMBOL` (default `EURUSD`)
  and renders `—` with a cause/action when the symbol has no book.
- Activity renders the execution audit from `/api/monitor/audit`; Operations
  renders the security/audit event stream from `/api/security/events`.
- Layout is a `QSplitter`; Ctrl+1..6 selects a screen, Ctrl+R refreshes, and
  Alt+Left/Right moves between screens.

## Verification

```text
.venv\Scripts\python.exe -m pytest tests/test_gui_scaffold.py tests/test_gui_screens.py -q
21 passed
```

`tests/test_gui_screens.py` (15 tests): null vs zero; empty-state validation;
four-state tile; all six screens render; background refresh reaches content via
`qtbot.waitUntil` (the polled-future path); Today renders `CAPITAL: NO-GO`,
`—` for a null exposure, `0.00` for a measured zero, `HALTED` for an active
kill switch; Portfolio flags the missing unresolved bucket; 503 renders STOP;
Operations refuses to claim health; route-existence check.

```text
.venv\Scripts\python.exe -m ruff check gui tests/test_gui_scaffold.py tests/test_gui_screens.py
All checks passed!
```

## Negative control

`test_every_client_path_exists_in_the_fastapi_app` builds the real app and
asserts all 18 consumed paths are in `create_app().openapi()["paths"]`. The GUI
therefore adds no route and cannot call a path the backend does not serve.
`dashboard/src/**` was not modified by this task.

## Capital-safety note

Capital remains **NO-GO**. Read-only screens only; no order entry, no
permission mutation, no kill-switch reset. No live credentials or funded
accounts were used.
