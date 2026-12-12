# TRACE_BOOT — qna.py → launcher → daemon → tray
> **📊 SUPERSEDED — the figures in this document are NOT verified.**
> Measured state lives in [`TRUTH.md`](../TRUTH.md), generated from disk by
> `python scripts/verify_truth.py` (CI fails if it goes stale). Do not restate counts
> here. Trading verdict: `TRADING_CAPITAL_VERDICT.md`. Journal verdict: `P4_JOURNAL_VERDICT.md`.


## Chain
1. `launch.bat:17` PYTHONPATH="" + venv pick + ensure logs/data/persistence → `.env` auto (TZ=Asia/Jakarta) `:27-31`
2. `qna.py:27-39` load_dotenv .env → strip hermes paths → UTF-8
3. `qna.py:1104` configure_kill_switch_file → single `data/kill_switch_state.json`
4. dispatch `:1110-1121`: daemon `:415` PID→scheduler→retrainer→DaemonRunner 30s loop `:258` | api `:191` :8000 | tui `:567` poll /health 2s | status `:629`
5. `launch.bat:141-183` detached api→dashboard→tray, open :3000
6. `qna_tray.py:49-55` spawn daemon PYTHONPATH="", health=PID alive `:29-40`

## Breaks
- B1 no supervisor — `start` fire-forget; tray death=orphan; stale PID hanya `stop` yang bersihkan `qna.py:402-405`.
- B2 log infinite — `qna.py:58` stdout-only; `logging_config.py:111,140` FileHandler tanpa rotation; `live_engine.py:57` append infinite.
- B3 PID split-brain — canonical `data/daemons/qna_daemon.pid` vs `data/qna.pid` (live_engine:499) vs legacy paper_state/daemon.pid.
- B4 TZ rusak — launch.bat tanpa `set TZ`; hanya tulis ke .env; `launch.sh:18` export benar.
- B5 dashboard drift — `scripts/launch_dashboard.bat:22` dev vs `launch.bat:75` prod start; port :3000 kill-all.

## Verify
`python qna.py status` → modes table. Kill daemon → catat restart manual (belum otomatis).

<!-- Updated 2026-10-30 02:11:54 -->

<!-- Updated 2026-10-30 02:36:48 -->

<!-- Updated 2026-10-30 03:02:30 -->

<!-- Updated 2026-10-30 03:14:58 -->

<!-- Updated 2026-10-30 03:29:03 -->
