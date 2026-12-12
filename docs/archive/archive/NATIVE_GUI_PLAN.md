# QNA Native GUI Plan (PyQt6/PySide6)

Planning phase only. No code changes yet.

## Goal
Build a native desktop GUI for QNA that provides the same 5 primary screens (Portfolio, Risk, Activity, Intelligence, Operations) + Today screen, with the same honesty contract (null → —, loading → skeleton, empty → cause+action) as the web dashboard. Uses the same FastAPI backend (localhost:8000) as data source.

## Technology choice
- **PyQt6** (or PySide6) — native widgets, QSS theming for Bloomberg-terminal look (amber on black, monospace, tabular numerals).
- Reuse existing Python backend; GUI is a thin client calling REST endpoints.
- No new backend routes needed; GUI consumes existing /health, /api/system/doctor, /api/trading/*, /api/portfolio/*, etc.

## Architecture
```
FastAPI backend (localhost:8000)
       ↑ REST (httpx)
Native GUI (PyQt6)
  ├── Today screen (gate verdict, exposure, P&L, exceptions, next action)
  ├── Portfolio (positions, P&L, unresolved exits bucket)
  ├── Risk (gate verdict, risk utilization, kill switch, limits)
  ├── Activity (trades, pending orders, execution audit)
  ├── Intelligence (feeds with provenance, macro, orderflow)
  └── Operations (health, doctor, guardian, event stream)
```

## Screens (mirror web dashboard)
1. Today (landing) — gate verdict, exposure, P&L vs expectation, open exceptions, next action.
2. Portfolio — what I own, what it's worth, unresolved exits as separate bucket.
3. Risk — risk taken, gate verdict with reason code, kill switch state.
4. Activity — what happened, pending LIMIT/STOP as exposure.
5. Intelligence — market data with source + timestamp provenance.
6. Operations — health (503 = stop), doctor fixes, guardian, event stream.

## Honesty contract (same as web)
- null → `—` in amber, never 0.
- Loading → skeleton (pulsing, no glyph), distinct from unmeasured.
- Empty → cause + next action.
- Value carries provenance (source endpoint + as-of timestamp).

## Implementation plan
1. Scaffold PyQt6 project under `gui/` (or `native_gui/`).
2. Create httpx-based API client mirroring dashboard/src/lib/api.
3. Implement 6 screens with QSS Bloomberg theme.
4. Add 4-state widget for every numeric tile.
5. Wire to backend endpoints; handle 503 as stop (not degraded badge).
6. Add keyboard nav, responsive layout (QSplitter).
7. Test with pytest-qt or manual.

## Constraints
- Same backend, same fail-closed safety. No safety gate bypass.
- No new backend routes; consume existing.
- Dashboard/src untouched (omp-owned). Native GUI is separate.
- Credentials from .env only.

## Status
Planning phase only. No code written. Needs approval before implementation.