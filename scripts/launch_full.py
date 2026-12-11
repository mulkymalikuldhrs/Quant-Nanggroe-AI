"""
QNA Full Stack Launcher — starts everything:
1. Hermes Free Model Proxy (port 8420)
2. QNA FastAPI server (port 8000)
3. Pipeline Scheduler (auto-triggers every N minutes)
4. Ensemble voting (enabled by default)

Usage:
    python launch_full.py                    # paper mode (the default)
    python launch_full.py --live             # live MT5 trading
    python launch_full.py --interval 5       # custom scheduler interval

LIVE TRADING IS OFF UNLESS --live IS PASSED. QNA_LIVE_TRADING is forced to 0
in both the child server's environment and this process's own environment, so
the .env value (which ships as 1) cannot silently promote a default launch to
a live-money one — the in-process PipelineScheduler would otherwise pick it
up. --live additionally requires LiveModeGuard to verify MT5, account
372044706 @ ValetaxIntl-Live2, and the kill switch; the flag alone is a
request, not a verification, and an unevaluable guard refuses.
"""
from __future__ import annotations

import argparse
import os
import signal
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PROXY_SCRIPT = ROOT.parent / "Obsidian" / "DhaherLabs" / "_scripts" / "hermes_proxy.py"
QNA_ENTRY = ROOT / "qna.py"
ENV_FILE = ROOT / ".env"


def load_env():
    """Load .env file into os.environ."""
    if ENV_FILE.exists():
        for line in ENV_FILE.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                key, _, val = line.partition("=")
                os.environ.setdefault(key.strip(), val.strip())


def _live_mode_guard_allows() -> bool:
    """Ask the repo's fail-closed LiveModeGuard whether live is permitted.

    Returns False on ANY problem, including being unable to evaluate the guard
    at all. An unevaluable safety check is a refusal: if the import fails, or
    MT5 is not reachable, or the account is not 372044706 @ ValetaxIntl-Live2,
    or the kill switch is engaged, the answer is no. Reporting "allowed"
    because we could not ask would be exactly the false confidence this
    launcher previously offered by trusting a bare environment variable.
    """
    try:
        from quant_nanggroe.engine.risk.kill_switch import KillSwitch
        from quant_nanggroe.engine.risk.live_mode_guard import get_live_mode_guard
    except Exception as exc:  # noqa: BLE001
        print(f"[BLOCKED] live_mode_guard unavailable: {type(exc).__name__}: {exc}")
        return False
    try:
        status = get_live_mode_guard(KillSwitch()).assert_live_mode(force_refresh=True)
    except Exception as exc:  # noqa: BLE001
        print(f"[BLOCKED] {exc}")
        return False
    print(f"[OK] {status.reason} (account {status.account_id})")
    return True


def start_proxy(port: int = 8420) -> subprocess.Popen | None:
    """Start the Hermes free model proxy."""
    script = PROXY_SCRIPT if PROXY_SCRIPT.exists() else ROOT / "_scripts" / "hermes_proxy.py"
    if not script.exists():
        print(f"[WARN] Proxy script not found at {script}, skipping")
        return None

    print(f"[LAUNCH] Starting Hermes Proxy on port {port}...")
    proc = subprocess.Popen(
        [sys.executable, str(script), str(port)],
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        creationflags=subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0,
    )
    time.sleep(2)
    if proc.poll() is None:
        print(f"[OK] Hermes Proxy running (PID={proc.pid})")
        return proc
    print("[WARN] Hermes Proxy failed to start")
    return None


def start_qna_server(live: bool = False) -> subprocess.Popen | None:
    """Start the QNA FastAPI server.

    The live flag is applied to a FORCED value, never a setdefault. This
    script calls load_env() first, and `.env` in this tree ships
    QNA_LIVE_TRADING=1. A launcher that only *adds* the flag would therefore
    start a live-money API server on a plain `python launch_full.py`, with no
    flag and nothing on screen saying so. Forcing "0" makes the launcher's
    own argument the only thing that can turn live on, which is what an
    operator passing --live believes happened.

    --live additionally requires the repo's fail-closed LiveModeGuard to
    verify the terminal before the server is started. An env var is a request,
    not a verification: the guard is what confirms we are pointed at account
    372044706 on ValetaxIntl-Live2 rather than at whatever the terminal
    happens to be logged into.
    """
    env = os.environ.copy()
    if live:
        if not _live_mode_guard_allows():
            print("[BLOCKED] LIVE MODE GUARD refused --live. Refusing to start the server.")
            print("         Verify the MT5 terminal, account 372044706 @ "
                  "ValetaxIntl-Live2, and the kill switch, then re-run.")
            return None
        env["QNA_LIVE_TRADING"] = "1"
        env["QNA_MT5_LIVE"] = "1"
        print("[WARN] LIVE TRADING MODE ENABLED (live_mode_guard verified)")
    else:
        # Force paper. Inheriting "1" from .env would make the default launch
        # a live-money launch, and the operator would have asked for nothing.
        env["QNA_LIVE_TRADING"] = "0"
        env["QNA_MT5_LIVE"] = "0"

    print("[LAUNCH] Starting QNA API server on port 8000...")
    proc = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "quant_nanggroe.api.app:create_app",
         "--factory", "--host", "127.0.0.1", "--port", "8000"],
        cwd=str(ROOT),
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        creationflags=subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0,
    )
    time.sleep(3)
    if proc.poll() is None:
        print(f"[OK] QNA Server running (PID={proc.pid})")
        return proc
    print("[WARN] QNA Server failed to start — check logs")
    return proc


def start_scheduler(interval: int = 15):
    """Start the pipeline scheduler in-process.

    This runs in THIS process, so it reads os.environ directly. That matters:
    AutonomousPipeline calls build_execution_manager() with no argument
    (quant_nanggroe/engine/agentic/autonomous.py:445), and the builder defaults
    allow_live to os.environ["QNA_LIVE_TRADING"] == "1". Because load_env()
    has already run, the in-process scheduler would otherwise inherit
    QNA_LIVE_TRADING=1 from .env and trade live on a plain
    `python launch_full.py` — no flag, no warning. main() therefore pins the
    process env to the operator's explicit choice before this is called.
    """
    print(f"[LAUNCH] Starting Scheduler (interval={interval}min)...")
    try:
        from quant_nanggroe.engine.scheduler import PipelineScheduler
        scheduler = PipelineScheduler(interval_minutes=interval)
        scheduler.start()
        print(f"[OK] Scheduler running (every {interval} min)")
        return scheduler
    except Exception as e:
        print(f"[WARN] Scheduler failed: {e}")
        return None


def print_status(procs: dict, scheduler=None):
    """Print current status."""
    print("\n" + "=" * 60)
    print("  QNA FULL STACK STATUS")
    print("=" * 60)
    for name, proc in procs.items():
        if proc is None:
            status = "SKIPPED"
        elif proc.poll() is None:
            status = f"RUNNING (PID={proc.pid})"
        else:
            status = f"STOPPED (exit={proc.returncode})"
        print(f"  {name:20s} {status}")
    if scheduler:
        print(f"  {'Scheduler':20s} {'RUNNING' if scheduler.is_running else 'STOPPED'}")
    print("\n  API:       http://127.0.0.1:8000/docs")
    print("  Proxy:     http://127.0.0.1:8420/v1/models")
    print("  Ensemble:  POST http://127.0.0.1:8000/api/ensemble/vote")
    print("=" * 60)


def main():
    parser = argparse.ArgumentParser(description="QNA Full Stack Launcher")
    parser.add_argument("--live", action="store_true", help="Enable live MT5 trading")
    parser.add_argument("--interval", type=int, default=15, help="Scheduler interval in minutes")
    parser.add_argument("--proxy-port", type=int, default=8420, help="Hermes proxy port")
    parser.add_argument("--no-proxy", action="store_true", help="Skip proxy startup")
    parser.add_argument("--no-scheduler", action="store_true", help="Skip scheduler startup")
    args = parser.parse_args()

    load_env()
    os.environ["QNA_SCHEDULER_ENABLED"] = "1"

    # Pin the PROCESS env to the operator's explicit choice, after load_env().
    # load_env() uses setdefault, so .env's QNA_LIVE_TRADING=1 is sitting in
    # os.environ right now. The in-process PipelineScheduler
    # (start_scheduler) constructs an ExecutionManager whose allow_live
    # defaults straight off that variable, so without this line a plain
    # `python launch_full.py` — no --live, no warning — runs live. The
    # launcher's argument is the only thing that may set live intent.
    os.environ["QNA_LIVE_TRADING"] = "1" if args.live else "0"
    os.environ["QNA_MT5_LIVE"] = "1" if args.live else "0"
    if not args.live and ENV_FILE.exists() and "QNA_LIVE_TRADING=1" in ENV_FILE.read_text(encoding="utf-8"):
        print("[SAFE] .env requests QNA_LIVE_TRADING=1; --live was not passed, forcing paper (0).")

    print("=" * 60)
    print("  QNA — Quant Nanggroe AI v5.1.0")
    print("  Autonomous Hedge Fund with Ensemble Voting")
    print("=" * 60)

    procs = {}

    # 1. Start proxy
    if not args.no_proxy:
        procs["Hermes Proxy"] = start_proxy(args.proxy_port)

    # 2. Start QNA server
    procs["QNA Server"] = start_qna_server(args.live)

    # 3. Start scheduler
    scheduler = None
    if not args.no_scheduler:
        scheduler = start_scheduler(args.interval)

    # Print status
    print_status(procs, scheduler)

    # Wait for interrupt
    def shutdown(sig=None, frame=None):
        print("\n[SHUTDOWN] Stopping all services...")
        for name, proc in procs.items():
            if proc and proc.poll() is None:
                print(f"  Stopping {name}...")
                proc.terminate()
                try:
                    proc.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    proc.kill()
        if scheduler:
            scheduler.stop()
        print("[OK] All services stopped")
        sys.exit(0)

    signal.signal(signal.SIGINT, shutdown)
    signal.signal(signal.SIGTERM, shutdown)

    print("\n[READY] Press Ctrl+C to stop all services")
    try:
        while True:
            time.sleep(10)
            # Check if any process died
            for name, proc in procs.items():
                if proc and proc.poll() is not None and name != "QNA Server":
                    print(f"[WARN] {name} died (exit={proc.returncode}) — restarting...")
                    if name == "Hermes Proxy":
                        procs[name] = start_proxy(args.proxy_port)
    except KeyboardInterrupt:
        shutdown()


if __name__ == "__main__":
    main()
