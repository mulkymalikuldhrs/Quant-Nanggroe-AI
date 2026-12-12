# T16.8 — Native GUI scaffold + httpx API client

- **Task**: `plan/qna_plan.json` T16.8 (W16, P5)
- **Branch**: `reconstruct_rust`, HEAD `9ecd84bd`
- **Date (UTC)**: 2026-11-26T17:30Z
- **Files added**: `gui/__init__.py`, `gui/main.py`, `gui/client.py`,
  `gui/honesty.py`, `gui/widgets.py`, `gui/screens/base.py`, `gui/theme.qss`,
  `tests/test_gui_scaffold.py`
- **Files changed**: `pyproject.toml` (`gui` extra, dev extras)

## Behaviour

- `python -m gui.main` launches a `QMainWindow` with a 180 px navigation rail
  and a `QStackedWidget` of six lazily imported screens. `--api-url` and
  `--qss` override the defaults; the base URL otherwise comes from
  `QNA_API_URL` (fallback `http://localhost:8000`).
- `QnaApiClient` is an `httpx.Client` wrapper. The token comes only from
  `QNA_API_TOKEN` or the constructor — never from a repository file. Every
  method maps to an endpoint that already exists in the FastAPI app.
- 503 and transport failures raise `BackendUnavailable` (status 0 for
  transport); other 4xx/5xx raise `ApiError` and are not retryable below 500.
  A failed load is a visible state, never an empty payload.
- Loading runs on a module-level `ThreadPoolExecutor`; a main-thread `QTimer`
  polls the `Future` every 100 ms. Qt cross-thread signals from a `QRunnable`
  were proven undeliverable in this runtime (`emit` returned, no slot ran), so
  the polled-future design replaces them. A `RuntimeError` from a closed screen
  is impossible now because no Qt object crosses the thread boundary.
- Theme: near-black `#0b0b0b`, amber `#e6b450`/`#ffd479`, monospace stack
  (`Cascadia Mono`, `Consolas`, `DejaVu Sans Mono`), tabular numerals,
  `QFrame#metricTile[state="…"]` selectors for the four tile states.

## Verification

```text
.venv\Scripts\python.exe -m pytest tests/test_gui_scaffold.py -q
6 passed
```

Covered: entry/theme files exist; client sends `Authorization: Bearer …` and
targets `/api/qna-status`, `/api/portfolio/summary`, `/api/agents/kill-switch/status`;
503 → `BackendUnavailable` with the backend detail; 401 → non-retryable `ApiError`;
`ConnectError` → `BackendUnavailable`; `MainWindow` builds six nav entries and
six pages.

Offscreen runtime smoke (real client, no backend listening):

```text
QT_QPA_PLATFORM=offscreen python - <<'PY'
… MainWindow(); QTimer.singleShot(7000, app.quit) …
PY
state 1 STOP
exit ok 6
```

The window paints, six screens construct, the connection refusal is rendered as
`STOP — backend unavailable`, and the process exits 0. (Windows takes ~4.1 s to
refuse `localhost:8000`; the earlier 2.5 s probe simply ended before the future
settled.)

## Negative control

No backend route was added. `git status --porcelain quant_nanggroe/api` shows
only the pre-existing T16.4 files (`app.py`, `trading.py`, `routes/accounts.py`)
authored earlier in this wave; this task touched none of them. T16.9 asserts
every client path exists in `create_app().openapi()["paths"]`.

## Capital-safety note

Capital remains **NO-GO**. The GUI is read-only over existing endpoints; it
exposes no order entry and bypasses no gate. No live credentials or funded
accounts were used.
