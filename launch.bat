@echo off
setlocal EnableDelayedExpansion
REM ═══════════════════════════════════════════════════════════════════════
REM ═══════════════════════════════════════════════════════════════════════
REM  SAFETY: this launcher is NOT the authority on live trading.
REM  The live-trading decision is made at the money path, in
REM  quant_nanggroe\engine\execution\builder.py::build_execution_manager(),
REM  which reads QNA_LIVE_TRADING and fails closed (allow_live defaults to
REM  False when the variable is absent). The QNA_LIVE_TRADING=0 below only
REM  affects the generated .env on a FIRST run with no .env present; an
REM  operator who edits .env, or any script that sets the variable itself,
REM  overrides it. Do not read this file as the live-trading gate.
REM  `all` does NOT start the trading daemon (fail-closed); use launch.bat daemon.
REM  launch.sh is the mirror of this file and makes the SAME decisions.
REM ═══════════════════════════════════════════════════════════════════════
REM  QNA v8.2.0 — Single Complete Launcher (WIB UTC+7)
REM  ONE BAT TO RULE THEM ALL — api/daemon/dashboard/test/status/all
REM ═══════════════════════════════════════════════════════════════════════
REM  Usage:
REM    launch.bat              → All-in-One (backend+dashboard+tray+browser)
REM    launch.bat all          → All-in-One
REM    launch.bat api          → FastAPI :8000 only
REM    launch.bat daemon       → CandleScheduler daemon only
REM    launch.bat dashboard    → Next.js :3000 only
REM    launch.bat test [args]  → pytest
REM    launch.bat status       → Health check
REM    launch.bat weekly-reset → Manual weekly PnL reset (WIB)
REM ═══════════════════════════════════════════════════════════════════════
set "PYTHONPATH="
set "TZ=Asia/Jakarta"
set "QNA_ROOT=%~dp0"
cd /d "%QNA_ROOT%"
if not exist "%QNA_ROOT%logs" mkdir "%QNA_ROOT%logs" >nul 2>&1
if not exist "%QNA_ROOT%data" mkdir "%QNA_ROOT%data" >nul 2>&1
if not exist "%QNA_ROOT%data\persistence" mkdir "%QNA_ROOT%data\persistence" >nul 2>&1
set "PY=%QNA_ROOT%.venv\Scripts\python.exe"
if not exist "%PY%" set "PY=python"
REM Auto-generate .env if missing (WIB)
if not exist "%QNA_ROOT%.env" (
    echo [SETUP] Generating .env WIB ...
    "%PY%" -c "import secrets,pathlib; k=secrets.token_hex(32); a='qna-'+secrets.token_hex(16); pathlib.Path(r'%QNA_ROOT%.env').write_text(f'QNAI_JWT_SECRET={k}\nQNAI_API_KEY={a}\nQNA_ADMIN_API_KEY={a}\nQNA_LIVE_TRADING=0\nQNA_SCHEDULER_ENABLED=1\nQNA_LOG_LEVEL=INFO\nTZ=Asia/Jakarta\n', encoding='utf-8')" 2>nul
    echo [SETUP] .env created.
)
if "%~1"=="" goto :all
if /I "%~1"=="all" goto :all
if /I "%~1"=="api" goto :api
if /I "%~1"=="daemon" goto :daemon
if /I "%~1"=="dashboard" goto :dashboard
if /I "%~1"=="test" goto :test
if /I "%~1"=="status" goto :status
if /I "%~1"=="weekly-reset" goto :weekly_reset
if /I "%~1"=="logs" goto :logs
if /I "%~1"=="monitor" goto :monitor
if /I "%~1"=="verbose" goto :verbose
goto :usage

:api
echo [QNA] API :8000 ...
start "QNA-API" /min /D "%QNA_ROOT%" cmd /c "%PY%" qna.py api ^> logs\backend.log 2^>^&1
goto :eof

:daemon
echo [QNA] Daemon WIB ...
if /I "%~2"=="--verbose" set "QNA_LOG_LEVEL=DEBUG"
if /I "%~2"=="verbose" set "QNA_LOG_LEVEL=DEBUG"
if /I "%QNA_LOG_LEVEL%"=="DEBUG" (
    echo  Verbose DEBUG mode — realtime color log
    "%PY%" qna.py daemon --log-level DEBUG
) else (
    "%PY%" qna.py daemon
)
goto :eof

:dashboard
echo [QNA] Dashboard :3000 ...
start "QNA-DASHBOARD" /min /D "%QNA_ROOT%" cmd /c "%PY%" qna.py dashboard ^> logs\dashboard.log 2^>^&1
cd /d "%QNA_ROOT%"
echo Dashboard http://localhost:3000
start http://localhost:3000
goto :eof

:test
echo [QNA] Tests ...
if "%~2"=="" (
    "%PY%" qna.py test
) else (
    REM %%* is not updated by SHIFT in cmd.exe, so forward only arguments
    REM after the subcommand. qna.py owns the test invocation.
    "%PY%" qna.py test %2 %3 %4 %5 %6 %7 %8 %9
)
goto :eof

:status
echo [QNA] Status WIB Asia/Jakarta ...
"%PY%" qna.py status
goto :eof

:weekly_reset
echo [QNA] Weekly reset WIB manual (owner override) ...
"%PY%" qna.py weekly-reset
goto :eof

:logs
echo [QNA] Logs WIB realtime ...
"%PY%" qna.py logs
goto :eof

:monitor
echo [QNA] Monitor WIB verbose realtime ...
"%PY%" qna.py logs
goto :eof

:verbose
echo [QNA] Verbose daemon WIB DEBUG ...
set "QNA_LOG_LEVEL=DEBUG"
set "PYTHONPATH="
echo  QNA_LOG_LEVEL=DEBUG  WIB UTC+7
"%PY%" qna.py daemon
goto :eof

:all
title QNA v8.2.0 — Autonomous Hedge Fund (WIB)
color 0A
echo.
echo  ╔════════════════════════════════════════════╗
echo  ║   Quant-Nanggroe-AI v8.2.0 WIB            ║
echo  ║   Autonomous Quant Hedge Fund              ║
echo  ║   FX / Commodity MT5  |  WIB UTC+7         ║
echo  ╚════════════════════════════════════════════╝
echo.
echo [1/4] Backend :8000 ...
start "QNA-Backend" /min /D "%QNA_ROOT%" cmd /c "%PY%" qna.py api ^> logs\backend.log 2^>^&1
timeout /t 5 /nobreak >nul
echo      Backend launched.
echo [2/4] Dashboard :3000 ...
start "QNA-Dashboard" /min /D "%QNA_ROOT%" cmd /c "%PY%" qna.py dashboard ^> logs\dashboard.log 2^>^&1
timeout /t 8 /nobreak >nul
echo      Dashboard launched.
echo [3/4] Tray ...
REM Legacy Electron view is not started: it is a read-only proxy and the
REM Next dashboard is the supported surface. Live loop: launch.bat daemon
set "QNA_TRAY=%QNA_ROOT%qna_tray.py"
if not exist "%QNA_TRAY%" set "QNA_TRAY=%QNA_ROOT%scripts\qna_tray.py"
if exist "%QNA_TRAY%" (
    if exist "%QNA_ROOT%.venv\Scripts\pythonw.exe" (
        start "" "%QNA_ROOT%.venv\Scripts\pythonw.exe" "%QNA_TRAY%"
    ) else (
        start "" "%QNA_ROOT%.venv\Scripts\python.exe" "%QNA_TRAY%"
    )
    timeout /t 2 /nobreak >nul
    echo      Tray launched.
) else (
    echo      Tray skipped (qna_tray.py not found).
)
if exist "%QNA_ROOT%electron-app\node_modules\electron\dist\electron.exe" (
    echo      Electron skipped: legacy read-only view, not part of ALL.
)
echo [4/4] Browser ...
start http://localhost:3000
echo.
echo  ══════════════════════════════════════════════
echo   ALL SERVICES RUNNING (WIB)
echo   Backend:    http://localhost:8000/docs
echo   Dashboard:  http://localhost:3000
echo   Logs:       logs\backend.log / logs\dashboard.log / logs\daemon*.log
echo   Monitor:    launch.bat logs      ^(tail color^)
echo               launch.bat monitor   ^(verbose WIB^)
echo               launch.bat verbose   ^(daemon DEBUG^)
echo   Weekly:     launch.bat weekly-reset  ^(manual WIB^)
echo   Status:     launch.bat status
echo  ══════════════════════════════════════════════
echo.
pause
goto :eof

:usage
echo QNA v8.2.0 — Single Launcher WIB
echo.
echo Usage:
echo   launch.bat              All-in-One
echo   launch.bat all          All-in-One
echo   launch.bat api          FastAPI :8000
echo   launch.bat daemon       Daemon WIB
echo   launch.bat daemon --verbose  Daemon DEBUG verbose
echo   launch.bat dashboard    Next.js :3000
echo   launch.bat test [args]  pytest
echo   launch.bat status       Health check WIB
echo   launch.bat weekly-reset Manual weekly PnL reset WIB
echo   launch.bat logs         Tail logs realtime color
echo   launch.bat monitor      Verbose monitor realtime WIB
echo   launch.bat verbose      Daemon DEBUG verbose foreground
echo.
echo All commands use PYTHONPATH="" ^(no Hermes contamination^) WIB UTC+7
echo Logs: logs\daemon*.log ^| Backend: logs\backend.log ^| Dashboard: logs\dashboard.log
goto :eof
