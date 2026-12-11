#!/usr/bin/env bash
# ═══════════════════════════════════════════════════════════════════════
#  SAFETY: this launcher is NOT the authority on live trading.
#  The live-trading decision is made at the money path, in
#  quant_nanggroe/engine/execution/builder.py::build_execution_manager(),
#  which reads QNA_LIVE_TRADING and fails closed (allow_live defaults to
#  False when the variable is absent). The QNA_LIVE_TRADING=0 written below
#  only affects the generated .env for a FIRST run with no .env present; an
#  operator who edits .env, or any script that sets the variable itself,
#  overrides it. Do not read this file as the live-trading gate.
#  `all` does NOT start the trading daemon (fail-closed); use `./launch.sh daemon`.
# ═══════════════════════════════════════════════════════════════════════
#  QNA v8.2.0 — Single Complete Launcher (Linux/macOS)
#  Mirror of launch.bat — WIB UTC+7, PYTHONPATH cleared (no Hermes leak)
#  Usage:
#    ./launch.sh              → All-in-One (backend+daemon+dashboard)
#    ./launch.sh all          → All-in-One
#    ./launch.sh api          → FastAPI :8000 only
#    ./launch.sh daemon       → CandleScheduler daemon only
#    ./launch.sh dashboard    → Next.js :3000 only
#    ./launch.sh test [args]  → pytest
#    ./launch.sh status       → Health check
#    ./launch.sh weekly-reset → Manual weekly PnL reset (WIB)
# ═══════════════════════════════════════════════════════════════════════
set -u

export PYTHONPATH=""
export TZ="Asia/Jakarta"
QNA_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$QNA_ROOT" || exit 1

mkdir -p logs data data/persistence

PY="${QNA_ROOT}/.venv/bin/python"
if [ ! -x "$PY" ]; then PY="$(command -v python3 || command -v python)"; fi

# Auto-generate .env if missing (WIB)
if [ ! -f "${QNA_ROOT}/.env" ]; then
  echo "[SETUP] Generating .env (WIB) ..."
  "$PY" - <<'PYEOF'
import secrets, pathlib
k = secrets.token_hex(32)
a = 'qna-' + secrets.token_hex(16)
pathlib.Path('.env').write_text(
    f'QNAI_JWT_SECRET={k}\nQNAI_API_KEY={a}\nQNA_ADMIN_API_KEY={a}\n'
    f'QNA_LIVE_TRADING=0\nQNA_SCHEDULER_ENABLED=1\nQNA_LOG_LEVEL=INFO\nTZ=Asia/Jakarta\n',
    encoding='utf-8')
PYEOF
  echo "[SETUP] .env created."
fi

CMD="${1:-all}"
case "$CMD" in
  api)
    echo "[QNA] API :8000 ..."
    "$PY" qna.py api
    ;;
  daemon)
    echo "[QNA] Daemon WIB ..."
    if [ "${2:-}" = "--verbose" ] || [ "${2:-}" = "verbose" ]; then
      export QNA_LOG_LEVEL=DEBUG
      "$PY" qna.py daemon
    else
      "$PY" qna.py daemon
    fi
    ;;
  dashboard)
    echo "[QNA] Dashboard via qna.py ..."
    "$PY" qna.py dashboard
    ;;
  logs)
    echo "[QNA] Logs via qna.py ..."
    "$PY" qna.py logs
    ;;
  test)
    shift
    echo "[QNA] Tests ..."
    "$PY" qna.py test "$@"
    ;;
  status)
    echo "[QNA] Status WIB Asia/Jakarta ..."
    "$PY" qna.py status
    ;;
  weekly-reset)
    echo "[QNA] Weekly reset WIB manual (owner override) ..."
    "$PY" qna.py weekly-reset
    ;;
  all)
    echo "╔════════════════════════════════════════════╗"
    echo "║   Quant-Nanggroe-AI v8.2.0 WIB            ║"
    echo "║   Autonomous Quant Hedge Fund              ║"
    echo "╚════════════════════════════════════════════╝"
    echo "[1/3] Backend :8000 ..."
    nohup "$PY" qna.py api > logs/backend.log 2>&1 &
    sleep 5
    echo "[2/3] Dashboard :3000 ..."
    nohup "$PY" qna.py dashboard > logs/dashboard.log 2>&1 &
    sleep 8
    echo "[3/3] Done. Backend http://localhost:8000/docs  Dashboard http://localhost:3000"
    # Daemon is intentionally NOT auto-started here (fail-closed).
    # This mirrors launch.bat :all so the two launchers make the SAME decision.
    # Rationale: `all` is the convenience path an operator reaches for without
    # reading this file. Backgrounding the trading loop with `nohup` means the
    # daemon is live the moment the shell exits, with no prompt and no log on
    # the console an operator is actually watching. Starting money-moving
    # software as a side effect of a dashboard launch is the wrong default.
    # The live loop is started deliberately and visibly instead:
    #     ./launch.sh daemon            (foreground)
    #     nohup ./launch.sh daemon &    (background, explicit)
    echo "  Daemon: NOT started (fail-closed). Start it deliberately: ./launch.sh daemon"
    echo "  Logs: logs/backend.log | logs/dashboard.log"
    echo "  Status: ./launch.sh status   Weekly: ./launch.sh weekly-reset"
    ;;
  *)
    echo "QNA v8.1.1 — Single Launcher WIB"
    echo "Usage:"
    echo "  ./launch.sh              All-in-One"
    echo "  ./launch.sh api          FastAPI :8000"
    echo "  ./launch.sh daemon       Daemon WIB"
    echo "  ./launch.sh dashboard    Next.js :3000"
    echo "  ./launch.sh test [args]  pytest"
    echo "  ./launch.sh status       Health check WIB"
    echo "  ./launch.sh weekly-reset Manual weekly PnL reset WIB"
    echo "All commands use PYTHONPATH='' (no Hermes contamination) WIB UTC+7"
    ;;
esac
