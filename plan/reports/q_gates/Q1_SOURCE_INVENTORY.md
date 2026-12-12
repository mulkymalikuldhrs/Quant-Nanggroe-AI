# Q1_SOURCE_INVENTORY.md — Entry Point Inventory

Generated: 2026-11-25 (read-only Q1 audit)

## Entry points discovered

### Primary CLI entry points
- **qna.py** — main entry; one top-level `def main()`; daemon modes, scheduler invocation, PID management; single-entrypoint invariant test at `tests/test_single_entrypoint.py`
- **quant_nanggroe/api/app.py** — FastAPI app factory; `lifespan` handler with `QNA_SCHEDULER_ENABLED=1` starts default scheduler (line 113); health routes mounted
- **scripts/*.py** — 100+ utility scripts, many with `if __name__ == "__main__"` entry points

### Dashboard
- **dashboard/package.json** — scripts: `dev` (next dev), `build` (next build), `start` (next start)

### Desktop / launchers
- **qna_tray.py** — system tray wrapper
- **launch.sh** — bash launcher; writes `.env` if absent; sets `QNA_LIVE_TRADING=0`, `QNA_SCHEDULER_ENABLED=1`
- **launch.bat** — Windows launcher; same `.env` bootstrap; starts API + qna.py
- **run_qna.sh** — minimal shell wrapper

## Commands run / exit codes
| Command | Result |
|---------|--------|
| `find . -maxdepth 2 -name "qna.py" -o -name "app.py" -o -name "package.json" -o -name "launch.sh" -o -name "launch.bat" -o -name "run_qna.sh"` | all found |
| `ls qna.py qna_tray.py launch.sh launch.bat run_qna.sh` | all found |
| `ls dashboard/package.json` | found |
| `ls quant_nanggroe/api/app.py` | **found at actual path** (not `api/app.py`) |

## Notes
- `api/app.py` at repo root does **not exist**; actual FastAPI app is at `quant_nanggroe/api/app.py` (confirmed by grep).
- Scheduler invocation: `qna.py` daemon at ~line 548 starts `candle_scheduler.run()`; API lifespan starts scheduler when `QNA_SCHEDULER_ENABLED=1`.
- PID file: `data/daemons/qna_daemon.pid` (written by qna.py daemon mode).
