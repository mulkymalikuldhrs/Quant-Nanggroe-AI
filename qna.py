#!/usr/bin/env python3
"""

   This is the SINGLE source of truth for all entry points.
   All other entry points (main.py, cli.py, daemon_manager.py,
   qna_prod.py, standalone.py, worker.py) have been archived.
   Use `qna.py <mode>` for everything.
"""

from __future__ import annotations

import argparse
import ipaddress
import json
import logging
import os
import signal
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Optional

# ── Ensure project root is on sys.path (BEFORE any project imports) ─
PROJECT_ROOT = Path(__file__).parent.resolve()
sys.path.insert(0, str(PROJECT_ROOT))

# ── Load .env BEFORE any module import reads env vars (QNA_LIVE_TRADING, JWT, etc.) ──
try:
    from dotenv import load_dotenv as _load_dotenv
    _load_dotenv(str(PROJECT_ROOT / ".env"), override=False)
except ImportError:
    pass  # dotenv not installed; rely on explicit env vars only.

# ── Environment sanitize (strip Hermes venv leak) ──────────────
# Note: this cannot rescue a blank PYTHONPATH. `set PYTHONPATH= && cmd` assigns
# a single space, and CPython then dies in getpath at startup, before this file
# is ever read. The only fix is not to poison the environment — see
# tests/test_pythonpath_sanitize.py.
_hermes_paths = [p for p in os.environ.get("PYTHONPATH", "").split(";") if "hermes" in p.lower()]
if _hermes_paths:
    clean = [p for p in os.environ.get("PYTHONPATH", "").split(";") if "hermes" not in p.lower()]
    os.environ["PYTHONPATH"] = ";".join(clean)
    sys.path = [p for p in sys.path if "hermes" not in p.lower()]

# ── Windows console is cp1252: force UTF-8 stdout/stderr so emoji/log
# output (🚀 etc.) never crashes boot with UnicodeEncodeError (v8.1.5 fix —
# `qna.py api` died on cp1252 before serving a single request).
for _s in (sys.stdout, sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
__version__ = "8.2.0"
QNA_VERSION = __version__

# ── PID management for daemon mode ─────────────────────────────────
PID_DIR = PROJECT_ROOT / "data" / "daemons"
PID_FILE = PID_DIR / "qna_daemon.pid"

# ── Logging ─────────────────────────────────────────────────────────
LOG_LEVEL = os.environ.get("QNAI_LOG_LEVEL", os.environ.get("QNA_LOG_LEVEL", "INFO")).upper()
logging.basicConfig(
    level=getattr(logging, LOG_LEVEL, logging.INFO),
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("QNA")


# ── Banner ──────────────────────────────────────────────────────────

BANNER = """
"""


#  AGENT CONFIGURATION — Single source of truth
#  (main.py and daemon_manager.py delegate here via load_agent_config)

DEFAULT_AGENTS: Dict[str, Dict[str, Any]] = {
    # ── Verified existing agent modules only ───────────
    "researcher": {
        "module": "quant_nanggroe.agents.researcher",
        "class": "ResearcherAgent",
        "priority": 2,
        "auto_start": True,
        "description": "🔬 Market research & analysis",
    },
    "trader": {
        "module": "quant_nanggroe.agents.trader",
        "class": "TraderAgent",
        "priority": 2,
        "auto_start": True,
        "description": "📈 Trade execution & decision making",
    },
    "strategist": {
        "module": "quant_nanggroe.agents.strategist",
        "class": "StrategistAgent",
        "priority": 2,
        "auto_start": True,
        "description": "📊 Strategy generation & optimization",
    },
}


def load_agent_config() -> Dict[str, Dict[str, Any]]:
    """Load agent configuration, merging defaults with user overrides."""
    config_path = PROJECT_ROOT / "config" / "agents.json"
    agents = dict(DEFAULT_AGENTS)

    if config_path.exists():
        try:
            with open(config_path, "r", encoding="utf-8") as f:
                user_config = json.load(f)
            agents.update(user_config)
            logger.info("Loaded agent config from %s", config_path)
        except Exception as e:
            logger.warning("Failed to load agent config: %s", e)

    return agents


#  MODE: CLI

def run_cli(args: argparse.Namespace) -> int:
    """[DEPRECATED] Run interactive CLI shell. Use unified mode instead."""
    print(BANNER)
    print("🎯 Entering CLI mode. Type 'help' for commands, 'exit' to quit.")
    print()

    agents = load_agent_config()

    while True:
        try:
            cmd = input("QNA > ").strip()
            if not cmd:
                continue
            if cmd.lower() in ("exit", "quit"):
                break
            if cmd.lower() == "help":
                _print_cli_help()
                continue
            if cmd.lower() == "status":
                print(f"  Version: {__version__}")
                print(f"  Agents: {len(agents)} configured")
                print("  Modes: unified | api | daemon | hedge | status | cli [deprecated] | web [deprecated]")
                continue
            if cmd.lower() == "agents":
                for name, cfg in agents.items():
                    icon = cfg.get("description", "🤖")[:2]
                    print(f"  {icon} {name} (priority {cfg['priority']})")
                continue
            print(f"  Unknown command: {cmd}. Type 'help' for options.")
        except KeyboardInterrupt:
            print("\n👋 Goodbye!")
            break
        except EOFError:
            break

    return 0


def _print_cli_help() -> None:
    """Print CLI usage help."""
    print("""
  Commands:
    help              Show this help
    status            Show system status
    agents            List configured agents
    exit / quit       Exit CLI

  To run in other modes:
    python qna.py unified   Auto-detect & orchestrate (default)
    python qna.py api       Start API server
    python qna.py daemon    Start daemon mode
    python qna.py hedge     Hedge Fund aggregator
    python qna.py status    System health check
    python qna.py cli       [DEPRECATED] Interactive CLI
""")


#  MODE: API Server

def run_api(args: argparse.Namespace) -> int:
    """Start the FastAPI server with a loopback-only local-auth boundary."""
    port = args.port or 8000
    local_auth = os.environ.get("QNA_AUTH_MODE", "").strip().lower() == "local"
    host = args.host or ("127.0.0.1" if local_auth else "0.0.0.0")
    if local_auth:
        try:
            loopback = host.lower() == "localhost" or ipaddress.ip_address(host).is_loopback
        except ValueError:
            loopback = False
        if not loopback:
            print(
                "Refusing to bind QNA_AUTH_MODE=local to a non-loopback address. "
                "Use 127.0.0.1/::1 or configure authenticated mode.",
                file=sys.stderr,
            )
            return 2

    print(BANNER)
    print(f"🚀 Starting API server on {host}:{port}...")
    print()

    try:
        import uvicorn

        from quant_nanggroe.api.app import create_app

        app = create_app()
        logger.info("API server starting on %s:%s", host, port)

        uvicorn.run(
            app,
            host=host,
            port=port,
            log_level=LOG_LEVEL.lower(),
            reload=args.reload,
        )
    except ImportError as e:
        logger.error("Failed to start API server: %s", e)
        logger.error("Install required packages: pip install uvicorn fastapi")
        return 1
    except Exception as e:
        logger.error("API server error: %s", e)
        return 1

    return 0


#  MODE: Daemon

class DaemonRunner:
    """Background daemon that manages agent lifecycle."""

    def __init__(self, agents: Dict[str, Dict[str, Any]], once: bool = False):
        self.agents = agents
        self.running: Dict[str, Any] = {}
        self._shutdown = False
        self.once = once
        self._scheduler_ref: Any = None
        self._scheduler_factory: Any = None
        self._last_scheduler_attempt = 0.0
        self._setup_signal_handlers()

    def _setup_signal_handlers(self) -> None:
        """Register signal handlers for graceful shutdown."""
        for sig in (signal.SIGINT, signal.SIGTERM):
            try:
                signal.signal(sig, self._signal_handler)
            except (OSError, ValueError):
                pass

    def _signal_handler(self, signum: int, frame) -> None:
        """Handle shutdown signals."""
        logger.info("Received signal %s, initiating shutdown...", signum)
        self._shutdown = True

    def start(self) -> None:
        """Start all agents and enter monitor loop."""
        logger.info("Starting %d agents...", len(self.agents))

        # Start agents in priority order
        sorted_agents = sorted(
            self.agents.items(),
            key=lambda x: x[1].get("priority", 5),
        )

        for agent_id, config in sorted_agents:
            if config.get("auto_start", True):
                if self._start_agent(agent_id, config):
                    logger.info("  [OK] %s", agent_id)
                else:
                    logger.warning("  [FAIL] %s", agent_id)

        logger.info("All agents started.")

        if self.once:
            logger.info("One-shot mode: running single cycle and exiting")
            self._check_health()
            return

        logger.info("Entering monitor loop...")
        # Monitor loop
        while not self._shutdown:
            time.sleep(30)
            self._check_health()
    def _start_agent(self, agent_id: str, config: Dict[str, Any]) -> bool:
        """Start a single agent."""
        try:
            module_path = config["module"]
            class_name = config.get("class", "")
            instance_name = config.get("instance", agent_id)

            module = __import__(module_path, fromlist=[instance_name])
            agent_instance = getattr(module, instance_name, None)

            if agent_instance is None and class_name:
                agent_class = getattr(module, class_name, None)
                if agent_class:
                    # Agents require an LLM instance — create one from settings
                    # Fallback chain: settings -> 9router (free local gateway)
                    import inspect
                    sig = inspect.signature(agent_class)
                    if "llm" in sig.parameters:
                        from quant_nanggroe.agents.base import create_llm
                        llm = None
                        # Try settings-based LLM first
                        try:
                            from quant_nanggroe.config.settings import get_settings
                            _s = get_settings()
                            llm = create_llm(
                                provider=config.get("llm_provider", _s.default_llm_provider),
                                model=config.get("llm_model", _s.default_llm_model),
                                temperature=config.get("llm_temperature", _s.default_llm_temperature),
                            )
                        except Exception:
                            pass
                        # Fallback: 9router local gateway (free, always available)
                        if llm is None:
                            llm = create_llm(
                                provider="openrouter",
                                model="deepseek/deepseek-chat-v3-0324",
                                base_url="http://localhost:20128/v1",
                                api_key="9router",
                                temperature=0.0,
                            )
                        agent_instance = agent_class(llm=llm)
                    else:
                        agent_instance = agent_class()

            if agent_instance is not None:
                self.running[agent_id] = {
                    "instance": agent_instance,
                    "config": config,
                    "start_time": datetime.now(),
                    "status": "running",
                }
                return True

            logger.warning("Agent %s: module loaded but no instance found", agent_id)
            return False

        except ImportError as e:
            logger.debug("Agent %s not available: %s", agent_id, e)
            return False
        except Exception as e:
            logger.warning("Failed to start agent %s: %s", agent_id, e)
            return False

    def _check_health(self) -> None:
        """Check health of all running agents + scheduler watchdog."""
        for agent_id in list(self.running.keys()):
            try:
                agent = self.running[agent_id]["instance"]
                if hasattr(agent, "status") and agent.status in ("error", "crashed"):
                    logger.warning("Agent %s unhealthy, restarting...", agent_id)
                    self._restart_agent(agent_id)
            except Exception:
                pass
        # Restart a dead scheduler, or acquire one that never started (missing
        # MT5 at boot is transient: the terminal can be logged in later). The
        # retry is throttled so a permanently unavailable broker does not spin
        # a failing import/handshake every 30s monitor tick.
        sched = getattr(self, "_scheduler_ref", None)
        factory = getattr(self, "_scheduler_factory", None)
        needs_scheduler = sched is None or (
            hasattr(sched, "is_running") and not sched.is_running
        )
        if needs_scheduler and factory is not None:
            now = time.monotonic()
            if now - getattr(self, "_last_scheduler_attempt", 0.0) >= 60.0:
                self._last_scheduler_attempt = now
                logger.warning(
                    "Scheduler %s — attempting supervised start",
                    "dead" if sched is not None else "absent",
                )
                try:
                    self._scheduler_ref = factory()
                    logger.info("Scheduler started by watchdog")
                except Exception as e:
                    logger.error("Scheduler start failed (retry in 60s): %s", e)
        # O1: disk floor — full disk kills SQLite first. Warn-only (no safe
        # self-heal); operator/backup must act. MT5 presence warn-only too.
        try:
            import shutil
            free_mb = shutil.disk_usage(str(PROJECT_ROOT / "data")).free / (1024 * 1024)
            if free_mb < 500:
                logger.critical("Disk low: %.0fMB free on data/ — SQLite at risk, run backup + rotate logs", free_mb)
        except Exception:
            pass
        try:
            import MetaTrader5 as _mt5
            if not _mt5.terminal_info():
                logger.warning("MT5 terminal not connected — live path degraded to fail-closed")
        except Exception:
            pass

    def _restart_agent(self, agent_id: str) -> None:
        """Restart a failed agent."""
        if agent_id in self.running:
            config = self.running[agent_id]["config"]
            self.stop_agent(agent_id)
            time.sleep(1)
            self._start_agent(agent_id, config)

    def stop_agent(self, agent_id: str) -> None:
        """Stop a specific agent."""
        if agent_id in self.running:
            try:
                agent = self.running[agent_id]["instance"]
                if hasattr(agent, "stop"):
                    agent.stop()
                elif hasattr(agent, "status"):
                    agent.status = "stopped"
            except Exception as e:
                logger.warning("Error stopping agent %s: %s", agent_id, e)
            del self.running[agent_id]

    def stop_all(self) -> None:
        """Stop all running agents."""
        for agent_id in list(self.running.keys()):
            self.stop_agent(agent_id)
        logger.info("All agents stopped.")


def _write_pid() -> None:
    """Write current PID to PID file."""
    PID_DIR.mkdir(parents=True, exist_ok=True)
    PID_FILE.write_text(str(os.getpid()))


def _read_pid() -> Optional[int]:
    """Read PID from PID file."""
    if not PID_FILE.exists():
        return None
    try:
        return int(PID_FILE.read_text().strip())
    except (ValueError, OSError):
        return None


def stop_daemon() -> int:
    """Stop the running daemon process."""
    pid = _read_pid()
    if pid is None:
        print("❌ No daemon PID file found. Is the daemon running?")
        print("   Try: python qna.py status")
        return 1
    try:
        os.kill(pid, signal.SIGTERM)
        print(f"✅ Daemon (PID {pid}) stopped.")
        if PID_FILE.exists():
            PID_FILE.unlink()
    except ProcessLookupError:
        print(f"⚠️  Daemon (PID {pid}) not found. Removing stale PID file.")
        if PID_FILE.exists():
            PID_FILE.unlink()
    except Exception as e:
        print(f"❌ Failed to stop daemon: {e}")
        return 1
    return 0


def run_backup() -> int:
    """Snapshot state (data/*.json + *.db + kill-switch) to backups/, keep newest 7.

    Cross-platform stdlib tar.gz (scripts/backup.sh is bash-only). Run before
    risky ops and on a weekly schedule — single-copy state dies on corrupt disk.
    """
    import tarfile

    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    backup_dir = PROJECT_ROOT / "backups"
    backup_dir.mkdir(parents=True, exist_ok=True)
    target = backup_dir / f"qna_state_{stamp}.tar.gz"
    sources = [
        PROJECT_ROOT / "data" / "kill_switch_state.json",
        PROJECT_ROOT / "data" / "weekly_override.json",
        PROJECT_ROOT / "paper_state" / "strategy_lifecycle.json",
    ]
    sources += sorted((PROJECT_ROOT / "data").glob("*.db"))
    sources += sorted((PROJECT_ROOT / "data").glob("*.json"))
    try:
        with tarfile.open(target, "w:gz") as tar:
            for src in sources:
                if src.exists():
                    tar.add(src, arcname=src.name)
        snaps = sorted(backup_dir.glob("qna_state_*.tar.gz"))
        for old in snaps[:-7]:
            old.unlink()
        print(f"✅ Backup → {target} ({len(snaps[:7])} kept)")
        return 0
    except Exception as e:
        print(f"❌ Backup failed: {e}")
        return 1


def run_weekly_reset(args: argparse.Namespace) -> int:
    """Refuse the former manual weekly PnL override.

    ``data/weekly_override.json`` used to replace the broker-derived weekly
    P&L with an owner-written value. Nothing authenticated the file, so writing
    ``0.0`` erased a weekly loss and re-opened the weekly loss gate. Broker deal
    history is authoritative (AGENTS.md, "Broker reconciliation"); the override
    is therefore disabled, and this command refuses instead of writing a file
    that would no longer be honoured.
    """
    target = PROJECT_ROOT / "data" / "weekly_override.json"
    print("  ❌ Weekly PnL override is disabled (RISK-CEIL-001).")
    print("     Weekly P&L is derived from broker deal history; an unsigned")
    print("     override cannot erase a loss. The weekly gate resets by the")
    print("     Monday 00:00 WIB week boundary, not by a file.")
    if target.exists():
        print(f"     Existing {target.name} is present and will be ignored by RiskManager.")
    return 2


def _spawn_detached(cmd: list, cwd: Path) -> None:
    """Fire-and-forget child process (Windows: no console window)."""
    kwargs: Dict[str, Any] = {"cwd": str(cwd), "env": {**os.environ, "PYTHONPATH": ""}}
    if sys.platform == "win32":
        kwargs["creationflags"] = (
            subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP
        )
        kwargs["close_fds"] = True
    try:
        subprocess.Popen(cmd, **kwargs)
    except Exception as e:
        logger.debug("spawn %s failed: %s", cmd[0], e)


def _start_desktop_ui() -> None:
    """Auto-start system tray + Electron UI once. Skip with QNA_NO_UI=1."""
    if os.environ.get("QNA_NO_UI") == "1":
        return

    # Tray (pystray) — only if not already running
    tray = PROJECT_ROOT / "qna_tray.py"
    if tray.exists():
        _spawn_detached([sys.executable, str(tray)], PROJECT_ROOT)
        logger.info("Tray auto-started (qna_tray.py)")

    # Electron UI — only if binary present and not already open
    electron_dir = PROJECT_ROOT / "electron-app"
    electron_exe = electron_dir / "node_modules" / "electron" / "dist" / "electron.exe"
    if electron_exe.exists():
        _spawn_detached(["cmd", "/c", "npx", "--no-install", "electron", "."], electron_dir)
        logger.info("Electron UI auto-started (electron-app)")
    else:
        logger.debug("Electron binary missing — UI skipped")


def run_daemon(args: argparse.Namespace) -> int:
    """Run daemon mode with agent lifecycle management."""
    print(BANNER)
    _write_pid()
    agents = load_agent_config()

    # ── LIVE MODE GUARD (Constitutional FAIL-CLOSED) ──────────────────
    # Must verify live mode conditions BEFORE any trading can occur
    if os.environ.get("QNA_LIVE_TRADING", "0") == "1":
        try:
            from quant_nanggroe.engine.risk.kill_switch import KillSwitch
            from quant_nanggroe.engine.risk.live_mode_guard import get_live_mode_guard
            
            guard = get_live_mode_guard(KillSwitch())
            status = guard.verify()
            if not status.allowed:
                logger.critical("LIVE MODE GUARD BLOCKED: %s", status.reason)
                print(f"\n❌ LIVE MODE BLOCKED: {status.reason}")
                print("   Set QNA_LIVE_TRADING=0 for paper mode, or fix MT5 connection.")
                return 1
            logger.info("LIVE MODE GUARD PASSED: %s", status.reason)
        except ImportError as e:
            logger.critical("LIVE MODE GUARD UNAVAILABLE: %s", e)
            return 1
        except RuntimeError as e:
            logger.critical("LIVE MODE GUARD FAILED: %s", e)
            return 1

    # ── ACCOUNT AUTO-DETECT (before CandleScheduler inits MT5) ──
    # Fail-closed: warn if none; builder re-checks on live path.
    try:
        from quant_nanggroe.engine.execution.account_discovery import discover_accounts
        _accts = discover_accounts()
        if _accts:
            _a = _accts[0]
            logger.info(
                "ACCOUNT AUTO-DETECT: %d terminal(s), using login=%s server=%s equity=%.2f",
                len(_accts), _a.login, _a.server, _a.equity,
            )
        else:
            logger.warning("ACCOUNT AUTO-DETECT: no logged-in MT5 terminal — live path fail-closed")
    except Exception as _acc_err:
        logger.warning("ACCOUNT AUTO-DETECT failed: %s", _acc_err)

    # ── Start CandleScheduler (real-time candle-close watcher) ──
    # Skip in --once mode since we only run one health check
    _scheduler = None
    _retrainer = None
    if not getattr(args, 'once', False):
        _start_desktop_ui()
        try:
            from quant_nanggroe.engine.candle_scheduler import start_candle_scheduler
            _scheduler = start_candle_scheduler()
            if _scheduler is None:
                # Another process owns the scheduler lock. Starting the
                # PipelineScheduler fallback here would create the duplicate
                # execution the lock exists to prevent.
                logger.warning(
                    "CandleScheduler not started: scheduler lock is held by "
                    "another process. This process will not trade."
                )
            else:
                logger.info("CandleScheduler started (real-time multi-TF candle-close watcher)")
        except Exception as e:
            logger.warning("CandleScheduler failed, falling back to PipelineScheduler: %s", e)
            try:
                from quant_nanggroe.engine.scheduler import start_default_scheduler
                interval = int(os.environ.get("QNA_SCHEDULER_INTERVAL", "15"))
                _scheduler = start_default_scheduler(interval_minutes=interval)
                logger.info("PipelineScheduler fallback started (interval=%d min)", interval)
            except Exception as e2:
                logger.error("CRITICAL: Both schedulers failed — daemon will run but NO TRADING will occur: %s / %s", e, e2)
                logger.error("Check MT5 connection and try: python qna.py status")

        # ── Start Auto-Retrain loop (parameter freshness, fail-closed) ──
        try:
            from quant_nanggroe.engine.agentic import get_autonomous_pipeline
            from quant_nanggroe.engine.auto_retrain import get_auto_retrainer

            class _PipelineFetcher:
                """Lazy pipeline handle — resolves on first fetch, not at boot.
                Runs the async _fetch_data via asyncio.run() in the retrain thread
                (which has no running loop of its own)."""
                def __init__(self):
                    self._pipe = None
                def _resolve(self):
                    if self._pipe is None:
                        p = get_autonomous_pipeline()
                        p.load_strategies()
                        self._pipe = p
                    return self._pipe
                def __call__(self, symbol, timeframe):
                    import asyncio as _aio
                    coro = self._resolve()._fetch_data(symbol, timeframe=timeframe)
                    try:
                        loop = _aio.get_running_loop()
                    except RuntimeError:
                        loop = None
                    if loop is not None and loop.is_running():
                        # We're inside an async context — use run_coroutine_threadsafe
                        future = _aio.run_coroutine_threadsafe(coro, loop)
                        return future.result(timeout=30)
                    else:
                        return _aio.run(coro)

            _symbols = list(getattr(_scheduler, "symbols", None) or ["EURUSD"])
            _retrainer = get_auto_retrainer(fetcher=_PipelineFetcher(), symbols=_symbols)
            if _retrainer.start():
                logger.info("AutoRetrainer started (every %.1fh)", _retrainer.interval_hours)
        except Exception as e:
            logger.warning("AutoRetrainer init skipped: %s", e)

        # ── Journal Sync: now runs inside CandleScheduler's asyncio loop ──
        # (MT5 C-API is not thread-safe; daemon thread approach silently crashed)
        logger.info("JournalSync: integrated into CandleScheduler event loop (hourly)")

        # ── End-of-session flatten (G-11) ──
        # No separate daemon is started here: the scheduled flatten is owned by
        # whichever scheduler is running (CandleScheduler's thread, or the
        # PipelineScheduler fallback thread), because the flatten must share the
        # thread that owns the MT5 session. The consequence below is the thing that
        # must not stay silent.
        if _scheduler is None:
            logger.critical(
                "NO SCHEDULER RUNNING: the end-of-session flatten will NOT run. "
                "Positions will carry across the broker's trade-day boundary with "
                "nothing closing them. Start the daemon with a working MT5 "
                "connection."
            )
    else:
        logger.info("One-shot mode: skipping scheduler, retrainer, and UI startup")

    daemon = DaemonRunner(agents, once=getattr(args, 'once', False))
    # Supervise the scheduler even when boot-time start failed: the watchdog
    # owns recovery, so a missing MT5 at boot no longer means no scheduler for
    # the lifetime of the daemon.
    daemon._scheduler_ref = _scheduler
    try:
        from quant_nanggroe.engine.candle_scheduler import start_candle_scheduler
        daemon._scheduler_factory = start_candle_scheduler
    except Exception as _sched_import_err:
        logger.critical(
            "CandleScheduler factory unavailable; watchdog cannot recover: %s",
            _sched_import_err,
        )
    try:
        daemon.start()
    except KeyboardInterrupt:
        logger.info("Shutdown requested...")
    finally:
        daemon.stop_all()
        # JournalSync is now in CandleScheduler's loop — no daemon thread to stop
        if _retrainer is not None:
            try:
                _retrainer.stop()
            except Exception as e:
                logger.warning("Error stopping retrainer: %s", e)
        if _scheduler is not None:
            try:
                if hasattr(_scheduler, 'stop'):
                    _scheduler.stop()
                    logger.info("Scheduler stopped")
            except Exception as e:
                logger.warning("Error stopping scheduler: %s", e)
        if PID_FILE.exists() and not getattr(args, 'once', False):
            PID_FILE.unlink()

    return 0


#  MODE: LiveEngine Trading Loop

def run_live(args: argparse.Namespace) -> int:
    """Run the LiveEngine trading loop (60s cycle, full pipeline)."""
    print(BANNER)
    print("🏃 LiveEngine — trading loop starting...")
    print()
    try:
        from quant_nanggroe.live_engine import LiveEngine
        engine = LiveEngine()
        if getattr(args, 'once', False):
            logger.info("One-shot mode: running single cycle and exiting")
            engine.run_once() if hasattr(engine, 'run_once') else engine.start()
            return 0
        engine.start()
    except KeyboardInterrupt:
        print("\n🛑 LiveEngine stopped by user.")
    except Exception as e:
        logger.error("LiveEngine error: %s", e)
        return 1
    return 0


#  MODE: TUI — Terminal UI (completeness finishing)

def run_tui(args: argparse.Namespace) -> int:
    """Terminal UI — live pipeline view in terminal (Rich fallback to plain)."""
    print(BANNER)
    print("🖥️  QNA TUI — live terminal dashboard (q to quit)\n")
    try:
        import json as _json
        import urllib.request

        from rich.console import Console
        from rich.live import Live
        from rich.panel import Panel
        from rich.table import Table

        console = Console()

        def fetch_health():
            try:
                with urllib.request.urlopen("http://localhost:8000/health", timeout=2) as r:
                    return _json.load(r)
            except Exception:
                return {"status": "offline", "service": "quant-nanggroe-ai"}

        def make_table():
            h = fetch_health()
            t = Table(title="Quant Nanggroe Algorithmics — TUI (auto refresh 2s) — q to quit", show_header=True)
            t.add_column("Field", style="cyan")
            t.add_column("Value", style="white")
            t.add_row("Service", str(h.get("service", "-")))
            t.add_row("Status", str(h.get("status", "-")))
            t.add_row("Trades", str(h.get("journal", {}).get("total_trades", "-")))
            t.add_row("PnL", str(h.get("journal", {}).get("net_pnl", "-")))
            t.add_row("Win", f"{h.get('journal', {}).get('wins', '-')} / {h.get('journal', {}).get('losses', '-')}")
            ks = "ACTIVE" if h.get("kill_switch_active") else "inactive"
            t.add_row("KillSwitch", ks)
            return Panel(t, border_style="green" if h.get("status") == "healthy" else "red")

        try:
            with Live(make_table(), console=console, refresh_per_second=0.5, screen=False) as live:
                import time as _t
                for _ in range(300):  # 10 min max, q to quit via Ctrl+C
                    _t.sleep(2)
                    live.update(make_table())
        except KeyboardInterrupt:
            pass
        return 0
    except ImportError:
        # Fallback plain loop when rich not installed
        import json as _json
        import time as _t
        import urllib.request
        print("Rich not installed — falling back to plain polling. Install: pip install rich")
        for _ in range(30):
            try:
                with urllib.request.urlopen("http://localhost:8000/health", timeout=2) as r:
                    h = _json.load(r)
                print(f"[{_t.strftime('%H:%M:%S')}] {h.get('status')} trades={h.get('journal',{}).get('total_trades')} pnl={h.get('journal',{}).get('net_pnl')} kill={h.get('kill_switch_active')}")
            except Exception as e:
                print(f"health fetch failed: {e}")
            _t.sleep(5)
        return 0


#  MODE: Status / Health Check

def run_status(args: argparse.Namespace) -> int:
    """Show system status and health."""
    print(BANNER)
    print("📊 System Status\n")

    print(f"  Version:      {__version__}")
    print(f"  Python:       {sys.version.split()[0]}")
    print(f"  Platform:     {sys.platform}")
    print(f"  Project Root: {PROJECT_ROOT}")
    print()

    # Daemon PID
    _pid = _read_pid()
    if _pid is not None:
        try:
            os.kill(_pid, 0)
            print(f"  Daemon:       ✅ Running (PID {_pid})")
        except OSError:
            print(f"  Daemon:       ❌ Stale PID {_pid} (not running)")
    else:
        print("  Daemon:       ❌ Not running")

    # MT5 account (if terminal connected)
    try:
        import MetaTrader5 as _mt5
        _info = _mt5.account_info()
        if _info is not None:
            print(f"  MT5 Account:  ✅ login={_info.login} server={_info.server} eq={_info.equity:.2f}")
        else:
            print("  MT5 Account:  ⚠️  Terminal not connected")
    except ImportError:
        print("  MT5 Account:  ⚠️  MetaTrader5 lib not installed")
    except Exception as _mt5_err:
        print(f"  MT5 Account:  ⚠️  {_mt5_err}")

    # Check if API server is running
    try:
        import urllib.request
        resp = urllib.request.urlopen("http://localhost:8000/health", timeout=3)
        if resp.status == 200:
            print("  API Server:   ✅ Running (port 8000)")
        else:
            print("  API Server:   ⚠️  Responding but unhealthy")
    except Exception:
        print("  API Server:   ❌ Not running (port 8000)")
        print("                 Start with: python qna.py api")

    # Import project to check version consistency
    _import_quant_nanggroe()

    print()
    print("  Modes available:")
    print("    python qna.py unified              [DEFAULT] auto: API if QNA_MODE=api, else hedge")
    print("    python qna.py unified --mode hedge  Causal macro pre-filter + hedge fund cycle")
    print("    python qna.py unified --mode agentic  AutonomousPipeline (LLM-routed cycle)")
    print("    python qna.py unified --mode agentic --continuous  Repeat cycles until Ctrl+C")
    print("    python qna.py api                   API server (FastAPI)")
    print("    python qna.py daemon                Background daemon")
    print("    python qna.py status                This status check")
    print("    python qna.py hedge                 Hedge Fund aggregator (multi-provider voting)")
    print("    python qna.py hedge --paper EURUSD  Paper trade EURUSD")
    print("    python qna.py stop                  Stop running daemon")
    print("    python qna.py cli         [DEPRECATED] Interactive CLI")

    return 0


def _import_quant_nanggroe() -> bool:
    """Lazy import of quant_nanggroe package. Returns True if successful."""
    try:
        import quant_nanggroe  # noqa: F401
        logger.debug("quant_nanggroe package loaded successfully")
        return True
    except ImportError as e:
        logger.debug("quant_nanggroe package not available: %s", e)
        return False
    except Exception as e:
        logger.warning("quant_nanggroe package import warning: %s", e)
        return False


#  MODE: Hedge Fund Aggregator

def run_hedge(args: argparse.Namespace) -> int:
    """Run the multi-provider hedge fund aggregator.

    Reads causal macro context from env vars (set by unified mode's pre-filter):
      - QNA_CAUSAL_BIAS_{ASSET}: Directional bias (-1.0 to +1.0) per CME futures symbol
        e.g. QNA_CAUSAL_BIAS_GC1! = +0.72 (Gold bias)
      - QNA_MACRO_WEATHER: Risk-On / Risk-Off / NEUTRAL_MIXED
      - QNA_COT_STATUS: EXTREME_LONG_OVERBOUGHT / EXTREME_SHORT_OVERSOLD / BALANCED

    Also reads DCC-GARCH dynamic correlation context:
      - QNA_DCC_MEAN_CORR: Mean DCC correlation across assets
      - QNA_DCC_MEAN_VOL_PCT: Mean GARCH volatility %
      - QNA_DCC_N_ASSETS: Number of assets in the correlation model

    Signal providers and strategy selectors should read these to filter
    signals by macro context. Example:
      bias_gc = float(os.environ.get("QNA_CAUSAL_BIAS_GC1!", "0"))
      if bias_gc < 0.3 and signal == "BUY" on XAUUSD: skip
    """
    import os
    print(BANNER)
    symbols = args.symbols or ["EURUSD"]
    print(f"🛡️  Hedge Fund Aggregator — symbols: {', '.join(symbols)}")
    if args.paper:
        print("   Paper trading mode ON")
        os.environ["PAPER_TRADE"] = "true"
    print()

    # Log macro context if available from causal pre-filter
    weather = os.environ.get("QNA_MACRO_WEATHER", "")
    cot = os.environ.get("QNA_COT_STATUS", "")
    biases = {k: v for k, v in os.environ.items() if k.startswith("QNA_CAUSAL_BIAS_")}
    if weather or cot or biases:
        logger.info(
            "Macro context active: weather=%s cot=%s biases=%d assets",
            weather, cot, len(biases),
        )

    # Log DCC-GARCH dynamic correlation context if available
    dcc_mean_corr = os.environ.get("QNA_DCC_MEAN_CORR", "")
    dcc_mean_vol = os.environ.get("QNA_DCC_MEAN_VOL_PCT", "")
    if dcc_mean_corr:
        logger.info(
            "DCC-GARCH context: mean_corr=%s mean_vol=%s%%",
            dcc_mean_corr, dcc_mean_vol or "?",
        )

    # Log COT institutional positioning context if available
    cot_signal = os.environ.get("QNA_COT_SIGNAL", "")
    cot_symbol = os.environ.get("QNA_COT_SYMBOL", "")
    if cot_signal:
        logger.info(
            "COT context: %s=%s (grade=%s, action=%s)",
            cot_symbol or "?",
            cot_signal,
            os.environ.get("QNA_COT_GRADE", "?"),
            os.environ.get("QNA_COT_ACTION", "?"),
        )

    # Thesis Drift Guard runs intra-engine in LiveEngine.execute_cycle()
    # and is not exposed via env vars (engine-internal concern).

    # Log Macro Surprise Index context if available
    msi_n = os.environ.get("QNA_MSI_N_SIGNIFICANT", "")
    if msi_n:
        logger.info(
            "MSI context: %s significant surprises",
            msi_n,
        )

    # This mode's engine is the hedge_fund 7-stage cycle (`run_once`) and
    # nothing else. An earlier revision tried `quant_nanggroe.pipeline
    # .factory` first: that package has never existed in this repo, so the
    # import always raised ImportError, the handler logged `critical` and
    # fell through to the code below. `logger.critical` is not a refusal —
    # the exit code stayed 0 and the operator got a clean run of an engine
    # they had not asked for. The branch is deleted, not silenced.
    # See docs/GAPS.md G-03.
    try:
        from quant_nanggroe.hedge_fund import run_once

        results = []
        for sym in symbols:
            print(f"  {'='*58}")
            print(f"  HF RUN: {sym}")
            print(f"  {'='*58}")
            result = run_once(sym)
            results.append((sym, result))
            if result:
                verdict = "EXECUTED" if result.get("executed") else "SKIPPED"
                print(f"  → {verdict}: {json.dumps(result, default=str, indent=4)}")
            else:
                print("  → FAILED: no result returned")
            print()

            # If --once, only run first symbol and exit
            if getattr(args, 'once', False):
                break

        print(f"  {'='*58}")
        print(f"  DONE — {len(results)} symbols processed")
        for sym, res in results:
            status = "✅" if res and res.get("executed") else "⏭️"
            print(f"  {status} {sym}: verdict={res.get('verdict','?') if res else 'NONE'}")
        return 0

    except ImportError as e:
        logger.error("Hedge Fund module not available: %s", e)
        logger.error("  Ensure quant_nanggroe.hedge_fund is in your PYTHONPATH")
        return 1
    except Exception as e:
        logger.error("Hedge Fund error: %s", e)
        return 1


# The unified sub-modes that have an engine behind them. `crypto` was
# removed with the dead `quant_nanggroe/pipeline/factory` branch: the
# hedge fund cycle is MT5/FX only, so "crypto" had nothing to run.
UNIFIED_SUBMODES = ("auto", "hedge", "agentic")



def run_agentic(args: argparse.Namespace) -> int:
    """Run the AutonomousPipeline — the LLM-routed end-to-end cycle.

    The engine is `quant_nanggroe.engine.agentic.autonomous.AutonomousPipeline`,
    which loads its strategies from `engine/strategies/` and resolves data
    through the DataManager, falling back to the connected MT5 broker.

    One cycle per requested symbol, each awaited individually so a failure
    in one symbol cannot abort the rest. The verdict is whatever the
    pipeline reported: a failed cycle exits non-zero rather than being
    reported as success.
    """
    print("  Agentic mode: AutonomousPipeline (engine/agentic/autonomous.py)")
    symbols = list(args.symbols or ["EURUSD"])
    if getattr(args, "continuous", False):
        interval_arg = int(getattr(args, "interval", 300) or 300)
        if interval_arg < 10:
            print("  ❌ --continuous requires --interval >= 10 seconds (refusing a busy loop)")
            return 2
    try:
        from quant_nanggroe.engine.agentic import get_autonomous_pipeline
    except ImportError as e:
        logger.critical("Agentic engine unavailable: %s", e)
        print(f"  ❌ Agentic engine unavailable: {e}")
        return 1

    import asyncio

    try:
        pipeline = get_autonomous_pipeline()
        pipeline.load_strategies()
    except Exception as e:
        logger.critical("Agentic pipeline init failed: %s", e)
        print(f"  ❌ Agentic pipeline init failed: {e}")
        return 1

    failures = 0
    while True:
        failures = 0
        for sym in symbols:
            print(f"  {'='*58}")
            print(f"  AGENTIC RUN: {sym}")
            print(f"  {'='*58}")
            try:
                result = asyncio.run(pipeline.run(symbol=sym))
            except Exception as e:
                logger.critical("Agentic cycle failed for %s: %s", sym, e)
                print(f"  → FAILED: {e}")
                failures += 1
                continue
            success = bool(getattr(result, "success", False))
            failures += 0 if success else 1
            print(f"  → {'OK' if success else 'FAILED'}: signal="
                  f"{getattr(result, 'signal', '?')} "
                  f"strategy={getattr(result, 'strategy', '') or '-'} "
                  f"reason={getattr(result, 'reason', '') or '-'}")

        if failures:
            print(f"  DONE — {failures} of {len(symbols)} cycle(s) failed")
        else:
            print(f"  DONE — {len(symbols)} cycle(s) completed")

        if not getattr(args, "continuous", False):
            return 1 if failures else 0

        interval = int(getattr(args, "interval", 300) or 300)
        print(f"  Continuous mode — next cycle in {interval}s (Ctrl+C to stop)")
        try:
            time.sleep(interval)
        except KeyboardInterrupt:
            print("  Continuous mode — interrupted, exiting cleanly")
            return 0


#  MODE: Unified — Auto-detect & orchestrate

def run_unified(args: argparse.Namespace) -> int:
    """Run in unified mode — pick one engine and name it.

    This is the DEFAULT entry point. Sub-mode resolution, in order:
      1. `--mode <sub>` on the command line.
      2. `QNA_UNIFIED_MODE` from the environment, but only when `--mode`
         was left at its `auto` default.
      3. `auto`.

    Sub-modes, each of which reaches its OWN engine:
      hedge    — causal macro pre-filter, then the hedge_fund 7-stage cycle.
      agentic  — the AutonomousPipeline (engine/agentic/autonomous.py),
                 the LLM-routed end-to-end cycle.
      auto     — the documented default routing: the API server when
                 QNA_MODE=api, otherwise the hedge fund aggregator.

    `auto` selecting the aggregator is a stated default, not a fallback:
    there is no first-choice engine that failed. An earlier revision tried
    `quant_nanggroe.pipeline.factory` first and, because
    `quant_nanggroe/pipeline/` has never existed, that import always
    raised ImportError — the handler printed a warning glyph and fell into
    the aggregator below, so every sub-mode, and `auto` itself, ended up
    running an engine the operator had not selected. An unrecognised
    sub-mode landed in the same silent fall-through. Both are refusals
    now, with a non-zero exit. `crypto` is gone: the hedge fund cycle is
    MT5/FX only, so that sub-mode never had an engine behind it.
    See docs/GAPS.md G-03.
    """
    print(BANNER)
    mode = args.unified_mode
    if mode == "auto":
        mode = os.environ.get("QNA_UNIFIED_MODE", "").strip() or mode
    print(f"🔀 Unified mode — mode={mode}")
    print()

    if mode not in UNIFIED_SUBMODES:
        logger.critical(
            "Unknown unified sub-mode %r — refusing to guess an engine. Valid: %s",
            mode, ", ".join(UNIFIED_SUBMODES),
        )
        print(f"  ❌ Unknown unified sub-mode: {mode}")
        print(f"     Valid sub-modes: {', '.join(UNIFIED_SUBMODES)}")
        print("     `python qna.py --help` lists every mode that exists.")
        return 2

    if mode == "agentic":
        return run_agentic(args)

    if mode == "hedge":
        print("  Hedge mode: delegating to run_hedge...")
        # Run causal macro pre-filter before hedge execution
        macro_event = os.environ.get("QNA_MACRO_EVENT", "")
        if macro_event:
            try:
                from quant_nanggroe.engine.causal import MasterQuantNanggroeEngine
                causal = MasterQuantNanggroeEngine()
                # ponytail: fetch real DXY via yfinance — env var was always 0
                try:
                    from quant_nanggroe.hedge_fund.tools.market_context import get_dxy
                    _dxy = get_dxy()
                    dxy = float(_dxy.get("change", 0)) if _dxy.get("price", 0) > 0 else 0.0
                except Exception:
                    dxy = 0.0
                bond = float(os.environ.get("QNA_BOND_CHANGE", "0"))
                # Phase 1-2: Macro context only (weather, biases, COT)
                # SMC alignment (Phase 3-4) requires a trade signal, which
                # doesn't exist yet at this pipeline stage. The macro context
                # is exposed via env for downstream signal generation to use.
                #
                # Build returns data for DCC-GARCH from available market data
                # (best-effort — if no data available, DCC phase is skipped).
                _returns_data = None
                try:
                    import numpy as np
                    import pandas as pd

                    from quant_nanggroe.engine_bridge import EnginePriceProvider as _EPP
                    _provider = _EPP()
                    _klines_data: dict[str, list[float]] = {}
                    for _sym in ["EURUSD", "GBPUSD", "USDJPY", "XAUUSD"]:
                        try:
                            _klines = _provider.get_klines(_sym, interval="1h", limit=50)
                            if _klines and len(_klines) >= 30:
                                _klines_data[_sym] = [c["close"] for c in _klines]
                        except Exception:
                            pass
                    if len(_klines_data) >= 2:
                        _min_n = min(len(v) for v in _klines_data.values())
                        _aligned = {s: v[-_min_n:] for s, v in _klines_data.items()}
                        _df = pd.DataFrame(_aligned)
                        _returns_data = np.log(_df / _df.shift(1)).dropna()
                        logger.info(
                            "DCC returns data: %d rows x %d assets",
                            len(_returns_data), len(_returns_data.columns),
                        )
                except Exception as _e:
                    logger.debug("DCC returns fetch unavailable: %s", _e)

                pre_filter = causal.evaluate_full_pipeline(
                    event_type=macro_event,
                    geopolitical_risk_delta=float(os.environ.get("QNA_GEOPOLITICAL_RISK", "0")),
                    dxy_change=dxy,
                    bond_change=bond,
                    smc_signal="HOLD",  # no signal yet — macro context only
                    returns=_returns_data,  # pass returns for DCC-GARCH fitting
                )
                logger.info("Causal macro context: %s", pre_filter["summary"])
                # Expose macro context to downstream via env vars
                for asset, bias in pre_filter.get("phase1_causal", {}).get("asset_biases", {}).items():
                    os.environ[f"QNA_CAUSAL_BIAS_{asset}"] = str(bias)
                weather = pre_filter.get("phase2_weather", {}).get("classification", "UNKNOWN")
                os.environ["QNA_MACRO_WEATHER"] = weather
                cot = pre_filter.get("phase2_cot", {}).get("status", "UNKNOWN")
                os.environ["QNA_COT_STATUS"] = cot
                # Expose DCC-GARCH dynamic correlation context
                dcc = pre_filter.get("phase2_dcc", {})
                if dcc.get("mean_corr") is not None:
                    os.environ["QNA_DCC_MEAN_CORR"] = str(dcc["mean_corr"])
                    os.environ["QNA_DCC_MEAN_VOL_PCT"] = str(dcc.get("mean_vol_pct", ""))
                    os.environ["QNA_DCC_N_ASSETS"] = str(dcc.get("n_assets", 0))
                # Expose detailed COT signal from phase2_cot (if available from COTAnalyzer)
                cot_detail = pre_filter.get("phase2_cot", {})
                cot_status = cot_detail.get("status", "UNKNOWN")
                os.environ["QNA_COT_STATUS"] = cot_status
                if cot_detail.get("analyzer_used"):
                    os.environ["QNA_COT_SYMBOL"] = str(cot_detail.get("symbol", ""))
                    os.environ["QNA_COT_SIGNAL"] = cot_status
                    os.environ["QNA_COT_GRADE"] = str(cot_detail.get("grade", ""))
                    os.environ["QNA_COT_ACTION"] = str(cot_detail.get("action", ""))
                    pct = cot_detail.get("percentile_noncomm")
                    if pct is not None:
                        os.environ["QNA_COT_PERCENTILE"] = str(pct)

                # Expose Macro Surprise Index context from phase1_msi
                msi = pre_filter.get("phase1_msi", {})
                if msi.get("connected"):
                    os.environ["QNA_MSI_CONNECTED"] = "1"
                    os.environ["QNA_MSI_N_SIGNIFICANT"] = str(msi.get("n_significant", 0))
                    events = msi.get("events", {})
                    for event_name, event_data in events.items():
                        if event_data.get("is_significant"):
                            os.environ[f"QNA_MSI_{event_name}"] = str(event_data.get("avg_msi", 0))

                if pre_filter.get("phase2_smt", {}).get("smt_divergence_detected"):
                    logger.warning("SMT divergence detected between correlated pairs — review positions")
                logger.info(
                    "Macro context: weather=%s cot=%s biases=%s",
                    weather, cot,
                    {k: round(float(v), 2) for k, v in os.environ.items()
                     if k.startswith("QNA_CAUSAL_BIAS_")},
                )
            except Exception as e:
                logger.debug("Causal pre-filter unavailable: %s", e)
        else:
            logger.info("No macro event set. Set QNA_MACRO_EVENT to enable causal macro context.")
        return run_hedge(args)

    # mode == "auto" (default). The documented routing, not a fallback:
    # the API server when the operator asked for it via QNA_MODE=api,
    # otherwise the hedge fund aggregator. Both are real engines reached
    # directly, and the run is labelled so the operator can see which.
    if os.environ.get("QNA_MODE") == "api":
        print("  → QNA_MODE=api. Starting API server.")
        return run_api(args)

    print("  → auto: routing to the hedge fund aggregator (run_hedge).")
    print("    Pass --mode hedge|agentic to choose an engine explicitly.")
    return run_hedge(args)


def run_dashboard(args: argparse.Namespace) -> int:
    """Start the Next.js dashboard.

    This lived only in launch.bat / launch.sh, which meant the Windows
    launcher, the POSIX launcher and the installed `qna` console script
    offered three different ways to reach the same thing — and `launch.sh`
    used `npm run dev` while `launch.bat` used `npm run start`, so the
    POSIX path never produced a production build. One dispatch, one
    behaviour.
    """
    dashboard = PROJECT_ROOT / "dashboard"
    if not dashboard.is_dir():
        logger.critical("Dashboard directory missing: %s", dashboard)
        print(f"  ❌ No dashboard at {dashboard}")
        return 1
    if not (dashboard / "node_modules").is_dir():
        print("  Dashboard dependencies missing — running npm install ...")
        rc = subprocess.run(
            ["npm", "install", "--no-audit", "--no-fund"],
            cwd=str(dashboard), check=False,
        )
        if rc.returncode != 0:
            print("  ❌ npm install failed")
            return rc.returncode
    # `start`, not `dev`: dev serves no production build and is the mode
    # Next 16 blocks loopback dev resources under (see next.config.ts
    # allowedDevOrigins). QNA_DASHBOARD_DEV=1 is the deliberate opt-in.
    npm_script = "dev" if os.environ.get("QNA_DASHBOARD_DEV") == "1" else "start"
    if npm_script == "start" and not (dashboard / ".next" / "BUILD_ID").exists():
        print("  No production build — running npm run build ...")
        rc = subprocess.run(
            ["npm", "run", "build"], cwd=str(dashboard), check=False,
        )
        if rc.returncode != 0:
            print("  ❌ npm run build failed")
            return rc.returncode
    print(f"  Dashboard :{args.port or 3000} ({npm_script})")
    return subprocess.run(
        ["npm", "run", npm_script], cwd=str(dashboard), check=False,
    ).returncode



#  MODE: Full-Stack (backend + dashboard)


def _check_trading_gates(*, live: bool = False) -> bool:
    """Fail-closed gate check for the full-stack launcher.

    Verifies all four constitutional protections BEFORE the API server boots:
      1. Kill switch — must be inactive (cross-proc reconciled).
      2. Trading permission — OOS evidence file must permit trading.
      3. Session calendar — the FX venue must be open (or we are paper-only).
      4. MT5 identity — when QNA_LIVE_TRADING=1, the connected account must
         match the expected login/server (fail-closed on mismatch).

    Returns True only when ALL gates pass. On any refusal the function
    prints a clear reason and returns False — the caller exits non-zero so
    the process never serves a market-facing surface with a gate down.
    """
    ok = True

    # 1. Kill switch — cross-process reconciled truth.
    try:
        from quant_nanggroe.engine.risk.kill_switch import KillSwitch, configure_kill_switch_file
        configure_kill_switch_file()  # converge on the shared state file
        ks = KillSwitch()
        if ks.is_active:
            print("  ❌ GATE 1/4 FAILED: Kill switch is ACTIVE")
            print(f"     Reason: {ks.status()['activation_reason']}")
            ok = False
        else:
            print("  ✅ GATE 1/4 PASSED: Kill switch is INACTIVE")
    except Exception as exc:
        print(f"  ❌ GATE 1/4 FAILED: Kill switch unreadable — {exc}")
        ok = False

    # 2. Trading permission — OOS evidence must permit trading.
    try:
        from quant_nanggroe.engine.risk.trading_permission import load_permission
        perm = load_permission()
        if perm.allowed:
            print("  ✅ GATE 2/4 PASSED: Trading permission granted")
        else:
            print(f"  ❌ GATE 2/4 FAILED: Trading permission DENIED — {perm.reason}")
            ok = False
    except Exception as exc:
        print(f"  ❌ GATE 2/4 FAILED: Trading permission check error — {exc}")
        ok = False

    # 3. Session calendar — venue must be open for new risk.
    try:
        from quant_nanggroe.utils.market_calendar import session_verdict
        verdict = session_verdict()
        if verdict.may_open:
            print(f"  ✅ GATE 3/4 PASSED: Session open ({verdict.detail})")
        else:
            print(f"  ❌ GATE 3/4 FAILED: Session gate — {verdict.detail}")
            ok = False
    except Exception as exc:
        print(f"  ❌ GATE 3/4 FAILED: Session calendar error — {exc}")
        ok = False

    # 4. MT5 identity — only when live trading is enabled.
    if live:
        try:
            from quant_nanggroe.engine.risk.kill_switch import KillSwitch as _KS
            from quant_nanggroe.engine.risk.live_mode_guard import get_live_mode_guard
            guard = get_live_mode_guard(_KS())
            status = guard.verify(force_refresh=True)
            if status.allowed:
                print(f"  ✅ GATE 4/4 PASSED: MT5 identity verified (account {status.account_id})")
            else:
                print(f"  ❌ GATE 4/4 FAILED: MT5 identity — {status.reason}")
                ok = False
        except Exception as exc:
            print(f"  ❌ GATE 4/4 FAILED: MT5 identity check error — {exc}")
            ok = False
    else:
        print("  ⏭  GATE 4/4 SKIPPED: Live trading not enabled (QNA_LIVE_TRADING != 1)")

    return ok


def _spawn_backend(port: int, host: str = "127.0.0.1") -> subprocess.Popen:
    """Start the FastAPI backend as a child process."""
    env = {**os.environ, "QNA_API_URL": f"http://{host}:{port}"}
    cmd = [sys.executable, str(PROJECT_ROOT / "qna.py"), "api", "--port", str(port)]
    if host != "0.0.0.0":
        cmd += ["--host", host]
    return subprocess.Popen(cmd, cwd=str(PROJECT_ROOT), env=env)


def _spawn_dashboard(port: int) -> subprocess.Popen:
    """Start the Next.js dashboard as a child process."""
    dashboard = PROJECT_ROOT / "dashboard"
    if not (dashboard / "node_modules").is_dir():
        print("  Dashboard dependencies missing — running npm install ...")
        rc = subprocess.run(
            ["npm", "install", "--no-audit", "--no-fund"],
            cwd=str(dashboard), check=False,
        )
        if rc.returncode != 0:
            raise RuntimeError(f"npm install failed (rc={rc.returncode})")
    npm_script = "dev" if os.environ.get("QNA_DASHBOARD_DEV") == "1" else "start"
    env = {**os.environ, "PORT": str(port)}
    return subprocess.Popen(
        ["npm", "run", npm_script],
        cwd=str(dashboard), env=env,
    )


def _wait_for_health(url: str, timeout: float = 30.0) -> bool:
    """Poll /health until it returns 200 or timeout expires."""
    import time as _time
    import urllib.request
    deadline = _time.time() + timeout
    while _time.time() < deadline:
        try:
            with urllib.request.urlopen(url, timeout=3) as resp:
                if resp.status == 200:
                    return True
        except Exception:
            pass
        _time.sleep(0.5)
    return False


def run_fullstack(args: argparse.Namespace) -> int:
    """Start both the FastAPI backend and the Next.js dashboard.

    Checks all four constitutional gates first (fail-closed). If any gate
    fails, prints a clear reason and exits non-zero — no server starts.
    On success, launches both processes, waits for the backend /health
    endpoint to return 200, then opens the dashboard in a browser.

    /api/* and /health are forwarded from the dashboard to the backend via
    Next.js rewrites (next.config.ts), so a single browser URL at the
    dashboard port serves both the UI and the API.
    """
    print(BANNER)
    backend_port = args.backend_port or 8000
    dashboard_port = args.dashboard_port or 3000
    live = os.environ.get("QNA_LIVE_TRADING", "0") == "1"

    print(f"📡 Full-Stack Launcher (backend:{backend_port}, dashboard:{dashboard_port}, live:{live})\n")

    print("── Gate Check ──────────────────────────────────────────")
    if not _check_trading_gates(live=live):
        print("\n❌ ONE OR MORE GATES FAILED — refusing to start servers (fail-closed).")
        print("   Fix the gate failure above, then re-run: python qna.py fullstack")
        return 1
    print()

    backend_proc = None
    dashboard_proc = None
    try:
        print("── Starting Backend ────────────────────────────────────")
        backend_proc = _spawn_backend(backend_port)
        print(f"  Backend PID: {backend_proc.pid}")

        print("  Waiting for backend /health ...")
        health_url = f"http://127.0.0.1:{backend_port}/health"
        if not _wait_for_health(health_url, timeout=30):
            print("  ❌ Backend failed to become healthy within 30s.")
            backend_proc.terminate()
            return 1
        print(f"  ✅ Backend healthy: {health_url}\n")

        print("── Starting Dashboard ───────────────────────────────────")
        dashboard_proc = _spawn_dashboard(dashboard_port)
        print(f"  Dashboard PID: {dashboard_proc.pid}")

        dashboard_url = f"http://localhost:{dashboard_port}"
        print(f"  Dashboard: {dashboard_url}\n")

        # Wait for dashboard to serve
        import time as _time
        import urllib.request
        deadline = _time.time() + 30
        while _time.time() < deadline:
            try:
                with urllib.request.urlopen(dashboard_url, timeout=3) as resp:
                    if resp.status in (200, 301, 302):
                        break
            except Exception:
                pass
            _time.sleep(1)
        else:
            print("  ⚠️  Dashboard did not respond within 30s — check dashboard logs.")

        print("\n  QNA Full-Stack is live:")
        print(f"     Backend:   {health_url}")
        print(f"     Dashboard: {dashboard_url}")
        print("     /api/* and /health are rewritten to the backend.\n")

        if not args.no_browser:
            _auto_open_browser(dashboard_url)

        # Block until either process exits or signal received
        while True:
            if backend_proc.poll() is not None:
                print(f"\n  ⚠️  Backend exited (code {backend_proc.returncode})")
                break
            if dashboard_proc.poll() is not None:
                print(f"\n  ⚠️  Dashboard exited (code {dashboard_proc.returncode})")
                break
            time.sleep(1)

    except KeyboardInterrupt:
        print("\n  🛑 Shutdown requested...")
    finally:
        for proc in (dashboard_proc, backend_proc):
            if proc is not None and proc.poll() is None:
                proc.terminate()
                try:
                    proc.wait(timeout=10)
                except Exception:
                    proc.kill()
                logger.info("Child process terminated (pid=%s)", proc.pid)

    return 0

def run_test(args: argparse.Namespace) -> int:
    """Run the Python test suite.

    Only the Python suite. The dashboard suite needs node and lives in a
    different toolchain, so `qna test` does not pretend to cover it.
    """
    cmd = [sys.executable, "-m", "pytest", "tests/", "quant_nanggroe/tests/", "-q"]
    cmd += list(getattr(args, "symbols", []) or [])
    print(f"  Running: {' '.join(cmd)}")
    # PYTHONPATH is already sanitised at import; inherit the sanitised value.
    return subprocess.run(cmd, cwd=str(PROJECT_ROOT), check=False).returncode


def run_logs(args: argparse.Namespace) -> int:
    """Tail the log files, newest last. Ctrl+C to stop."""
    log_dir = PROJECT_ROOT / "logs"
    if not log_dir.is_dir():
        print(f"  ❌ No logs directory at {log_dir}")
        return 1
    patterns = ("daemon*.log", "backend.log", "dashboard.log")
    found: list[Path] = []
    for pat in patterns:
        found.extend(sorted(log_dir.glob(pat)))
    if not found:
        print(f"  No log files matching {patterns} in {log_dir}")
        return 1
    print("  " + "  ".join(p.name for p in found))
    print("  Ctrl+C to stop.\n")
    import time as _time
    tail = 20
    try:
        while True:
            for p in found:
                try:
                    lines = p.read_text(encoding="utf-8", errors="replace").splitlines()[-tail:]
                except OSError as e:
                    print(f"  [unreadable] {p.name}: {e}")
                    continue
                print(f"\n── {p.name} " + "─" * max(0, 56 - len(p.name)))
                for ln in lines:
                    # Surface the words an operator needs first.
                    upper = ln.upper()
                    mark = "!!" if any(w in upper for w in
                                      ("CRITICAL", "BLOCKED", "VETOED", "KILL", "ERROR")) else "  "
                    print(f"  {mark} {ln}")
            _time.sleep(5)
            print("\n" + "─" * 60)
    except KeyboardInterrupt:
        print("\n  Stopped.")
    return 0



def _auto_open_browser(url: str) -> None:
    """Open browser to URL if QNA_AUTO_OPEN is set (or default True)."""
    if os.environ.get("QNA_AUTO_OPEN", "1").lower() in ("1", "true", "yes"):
        try:
            import webbrowser
            webbrowser.open(url)
            logger.info("Auto-opened browser: %s", url)
        except Exception as e:
            logger.debug("Auto-open browser failed: %s", e)


#  CLI ARGUMENT PARSER

# Every launch mode that has a runner in main()'s dispatch table. The
# parser's positional `choices` is this tuple, so the two cannot drift.
LAUNCH_MODES = (
    "unified", "cli", "api", "daemon", "status",
    "stop", "hedge", "live", "tui", "backup",
    "dashboard", "test", "logs", "fullstack", "all",
    "weekly-reset",
)

# ── account / broker connection CLI ──────────────────────────────────────────
# Connectivity only: `activate` changes the stored role, it does not grant
# trading permission. Order paths still enforce account_policy + ledger +
# kill switch + risk gates.

def build_account_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="qna account",
        description="Inspect and manage broker/account connections (masked secrets)",
    )
    parser.add_argument("--json", action="store_true", help="machine-readable output")
    sub = parser.add_subparsers(dest="account_action", required=True)

    sub.add_parser("list", help="list stored connections")

    add = sub.add_parser("add", help="add a connection (never connects)")
    add.add_argument("--name", required=True)
    add.add_argument("--type", required=True, choices=["mt5", "mt5x", "direct_api"])
    add.add_argument("--login", type=int)
    add.add_argument("--server")
    add.add_argument("--password")
    add.add_argument("--terminal-path")
    add.add_argument("--binary")
    add.add_argument("--worker")
    add.add_argument("--exchange")
    add.add_argument("--api-key")
    add.add_argument("--api-secret")
    add.add_argument("--passphrase")
    add.add_argument("--disabled", action="store_true")

    edit = sub.add_parser("edit", help="edit a connection (omitted secrets are preserved)")
    edit.add_argument("id")
    edit.add_argument("--name")
    edit.add_argument("--type", choices=["mt5", "mt5x", "direct_api"])
    edit.add_argument("--login", type=int)
    edit.add_argument("--server")
    edit.add_argument("--password")
    edit.add_argument("--clear-password", action="store_true")
    edit.add_argument("--terminal-path")
    edit.add_argument("--binary")
    edit.add_argument("--worker")
    edit.add_argument("--exchange")
    edit.add_argument("--api-key")
    edit.add_argument("--api-secret")
    edit.add_argument("--clear-api-secret", action="store_true")
    edit.add_argument("--passphrase")
    edit.add_argument("--disabled", action="store_true")
    edit.add_argument("--enabled", action="store_true")

    for name in ("remove", "test", "monitor", "enable", "disable", "deactivate"):
        cmd = sub.add_parser(name)
        cmd.add_argument("id")

    activate = sub.add_parser("activate", help="explicitly allow execution routing")
    activate.add_argument("id")
    activate.add_argument("--role", required=True, choices=["failover", "primary", "data_only"])
    activate.add_argument("--confirm", action="store_true", help="required for non-data_only")
    return parser


def run_logs_cli(argv: list[str]) -> int:
    """List, export, clean, or follow categorized QNA logs (master plan §51)."""
    from quant_nanggroe.observability.categorized_logging import (
        cleanup_logs,
        export_logs,
        follow_logs,
        log_root,
    )

    parser = argparse.ArgumentParser(
        prog="qna.py --logs",
        description="Categorized logs: list, export, cleanup, or follow",
    )
    parser.add_argument(
        "action",
        nargs="?",
        choices=("export", "cleanup", "list", "follow"),
        default=None,
    )
    parser.add_argument("--follow", action="store_true", help="tail new log lines")
    parser.add_argument("--once", action="store_true", help="print a snapshot and exit")
    parser.add_argument("--category", help="category prefix, e.g. backend/strategies")
    parser.add_argument("--status", help="OK, ERROR, WARN, INFO, or DEBUG")
    parser.add_argument("--date", help="UTC date YYYY-MM-DD")
    parser.add_argument("--since", help="include dates >= YYYY-MM-DD")
    parser.add_argument("--out", help="archive path under logs/exports")
    parser.add_argument("--retention-days", type=int, default=None)
    args = parser.parse_args(argv)

    root = log_root()
    action = args.action or ("follow" if args.follow else None)
    if action is None:
        parser.print_help()
        return 0

    if action == "export":
        try:
            archive = export_logs(
                root,
                day=args.date,
                since=args.since,
                category=args.category,
                status=args.status,
                output=args.out,
            )
        except FileNotFoundError as exc:
            print(f"logs export: {exc}")
            return 1
        except Exception as exc:
            print(f"logs export failed: {exc}")
            return 1
        print(str(archive))
        return 0

    if action == "cleanup":
        removed = cleanup_logs(root, retention_days=args.retention_days)
        print(f"logs cleanup: removed {len(removed)} file(s)")
        return 0

    if action == "list":
        files = sorted(
            p for p in root.rglob("*.log")
            if "exports" not in p.parts and p.is_file() and not p.is_symlink()
        )
        for path in files:
            print(path.relative_to(root))
        return 0

    return follow_logs(
        root,
        category=args.category,
        status=args.status,
        once=args.once,
    )


def run_doctor_cli(argv: list[str]) -> int:
    """Diagnose the system; optionally apply every registered safe repair."""
    parser = argparse.ArgumentParser(prog="qna.py doctor", description="Diagnose and repair QNA")
    parser.add_argument("--fix", action="store_true", help="apply all auto-fixable repairs")
    parser.add_argument("--json", action="store_true", help="machine-readable output")
    parser.add_argument("--strict", action="store_true", help="exit 1 when findings remain")
    args = parser.parse_args(argv)

    from quant_nanggroe.engine.api.health import _collect_findings, _run_safe_fix

    findings = _collect_findings()
    repairs: list[dict] = []
    if args.fix:
        # A single fix can reveal another (e.g. several missing packages);
        # iterate to a stable state, bounded so a broken repair cannot spin.
        attempted: set[str] = set()
        for _ in range(10):
            auto = [
                f for f in findings
                if f.get("auto_fixable") and f.get("fix_id") and f["fix_id"] not in attempted
            ]
            if not auto:
                break
            for finding in auto:
                attempted.add(finding["fix_id"])
                repairs.append(_run_safe_fix(finding["fix_id"]))
            findings = _collect_findings()

    if args.json:
        print(json.dumps({"findings": findings, "repairs": repairs}, indent=2))
    else:
        for repair in repairs:
            status = "FIXED" if repair.get("applied") else "FAILED"
            print(f"[{status}] {repair['fix_id']}: {repair.get('error') or repair.get('summary', '')}")
        if repairs:
            print()
        if not findings:
            print("doctor: no findings")
        for finding in findings:
            fix = f"  fix: qna.py doctor --fix ({finding['fix_id']})" if finding.get("auto_fixable") else ""
            print(f"[{finding['severity'].upper()}] {finding['component']}: {finding['detail']}")
            print(f"  -> {finding['remediation']}{fix}")
    return 1 if args.strict and findings else 0


def run_llm_cli(argv: list[str]) -> int:
    """Configure the LLM provider used by agents, council and evolution."""
    from quant_nanggroe.llm import provider_settings

    parser = argparse.ArgumentParser(prog="qna.py llm", description="LLM provider settings")
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("show", help="show effective settings (key masked)")
    setp = sub.add_parser("set", help="update provider settings")
    setp.add_argument("--provider")
    setp.add_argument("--model")
    setp.add_argument("--base-url")
    setp.add_argument("--api-key")
    setp.add_argument("--timeout-seconds", type=int)
    setp.add_argument("--max-tokens", type=int)
    setp.add_argument("--clear-api-key", action="store_true")
    testp = sub.add_parser("test", help="probe the configured endpoint")
    testp.add_argument("--base-url")
    testp.add_argument("--api-key")
    args = parser.parse_args(argv)

    if args.cmd == "show":
        print(json.dumps(provider_settings.public_view(), indent=2))
        return 0

    if args.cmd == "set":
        updates = {
            "provider": args.provider,
            "model": args.model,
            "base_url": args.base_url,
            "api_key": args.api_key,
            "timeout_seconds": args.timeout_seconds,
            "max_tokens": args.max_tokens,
        }
        updates = {k: v for k, v in updates.items() if v is not None}
        if not updates and not args.clear_api_key:
            parser.error("set requires at least one field or --clear-api-key")
        try:
            view = provider_settings.save(updates, clear_api_key=args.clear_api_key)
        except ValueError as exc:
            print(f"error: {exc}", file=sys.stderr)
            return 2
        print(json.dumps(view, indent=2))
        return 0

    if args.cmd == "test":
        current = provider_settings.load()
        base_url = (args.base_url or current.get("base_url") or "https://api.openai.com/v1").strip()
        api_key = (args.api_key or current.get("api_key") or "").strip()
        if not api_key:
            print("error: no API key configured (set it with: qna.py llm set --api-key ...)", file=sys.stderr)
            return 2
        try:
            result = provider_settings.probe(
                base_url, api_key, float(current.get("timeout_seconds", 60))
            )
        except ValueError as exc:
            print(f"error: {exc}", file=sys.stderr)
            return 2
        result["base_url"] = base_url
        print(json.dumps(result, indent=2))
        return 0 if result.get("reachable") else 1

    return 2


def run_account_cli(argv: list[str]) -> int:
    # Accept `account --json list` and `account list --json`. argparse only
    # binds a parent option before the subcommand, but users type it after.
    argv = list(argv)
    force_json = "--json" in argv
    argv = [arg for arg in argv if arg != "--json"]
    args = build_account_parser().parse_args(argv)
    args.json = bool(getattr(args, "json", False) or force_json)
    import json as _json

    from quant_nanggroe.accounts import connections as svc

    action = args.account_action
    try:
        if action == "list":
            result = {"connections": svc.list_connections()}
        elif action == "add":
            payload = {
                k: getattr(args, k)
                for k in (
                    "name", "type", "login", "server", "password", "terminal_path",
                    "binary", "worker", "exchange", "api_key", "api_secret", "passphrase",
                )
                if getattr(args, k) is not None
            }
            payload["enabled"] = not args.disabled
            result = svc.add_connection(payload)
        elif action == "edit":
            payload = {
                k: getattr(args, k)
                for k in (
                    "name", "type", "login", "server", "password", "terminal_path",
                    "binary", "worker", "exchange", "api_key", "api_secret", "passphrase",
                )
                if getattr(args, k) is not None
            }
            if args.clear_password:
                payload["password"] = None
            if args.clear_api_secret:
                payload["api_secret"] = None
            if args.disabled:
                payload["enabled"] = False
            if args.enabled:
                payload["enabled"] = True
            result = svc.update_connection(args.id, payload)
        elif action == "remove":
            svc.remove_connection(args.id)
            result = {"deleted": args.id}
        elif action == "test":
            result = svc.test_connection(svc.get_connection(args.id))
        elif action == "monitor":
            result = svc.monitor_connection(svc.get_connection(args.id))
        elif action == "enable":
            result = svc.set_enabled(args.id, True)
        elif action == "disable":
            result = svc.set_enabled(args.id, False)
        elif action == "deactivate":
            result = svc.set_role(args.id, "data_only")
        elif action == "activate":
            if args.role != "data_only" and not args.confirm:
                print("refused: activation requires --confirm for failover/primary", file=sys.stderr)
                return 2
            result = svc.set_role(args.id, args.role)
        else:  # pragma: no cover - argparse enforces
            print(f"unknown account action: {action}", file=sys.stderr)
            return 2
    except Exception as exc:  # noqa: BLE001 - CLI must surface, not fake success
        if getattr(args, "json", False):
            print(_json.dumps({"ok": False, "error": str(exc)}, indent=2))
        else:
            print(f"error: {exc}", file=sys.stderr)
        return 1

    if args.json:
        print(_json.dumps({"ok": True, "result": result}, indent=2, default=str))
        return 0
    if action == "list":
        rows = result["connections"]
        if not rows:
            print("no connections configured")
            return 0
        print(f"{'ID':20} {'TYPE':10} {'NAME':24} {'LOGIN':>10} {'ROLE':10} {'ENABLED':7} POLICY")
        for row in rows:
            policy = (row.get("policy") or {}).get("status", "-")
            print(
                f"{row.get('id',''):20} {row.get('type',''):10} {row.get('name','')[:24]:24} "
                f"{str(row.get('login','')):>10} {row.get('role',''):10} "
                f"{str(row.get('enabled')):7} {policy}"
            )
        return 0
    print(_json.dumps(result, indent=2, default=str))
    return 0


def build_parser() -> argparse.ArgumentParser:
    """Build the argument parser."""
    parser = argparse.ArgumentParser(
        prog="qna",
        description="Quant Nanggroe Algorithmics — Unified Launcher",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""Examples:
  python qna.py unified                    [DEFAULT] auto: API if QNA_MODE=api, else hedge
  python qna.py unified --mode hedge       Causal macro pre-filter + hedge fund cycle
  python qna.py unified --mode agentic     AutonomousPipeline (LLM-routed cycle)
  python qna.py unified --mode agentic --continuous --interval 300  Repeat until Ctrl+C
  python qna.py api                        Start API server on port 8000
  python qna.py api --port 8080            Custom port
  python qna.py live                        LiveEngine trading loop (60s cycle)
  python qna.py backup                      Snapshot data/*.json+*.db to backups/ (keep 7)
  python qna.py weekly-reset                [DISABLED] Refuses manual weekly PnL override
  python qna.py cli             [DEPRECATED] Interactive CLI shell
  python qna.py fullstack                   Full-stack: backend (8000) + dashboard (3000)
  python qna.py fullstack --backend-port 8001 --dashboard-port 3001
  python qna.py account list              List MT5/MT5X/direct-API connections (masked)
  python qna.py account add --name main --type mt5 --login 123 --server Broker-Demo
  python qna.py account test main         Explicit connectivity probe (never trades)
  python qna.py account activate main --role failover --confirm
        """,
    )

    parser.add_argument(
        "mode",
        nargs="?",
        choices=list(LAUNCH_MODES),
        default="unified",
        help="Launch mode (default: unified)",
    )
    parser.add_argument(
        "--mode",
        dest="unified_mode",
        type=str,
        default="auto",
        choices=list(UNIFIED_SUBMODES),
        help=(
            "Sub-mode for unified mode "
            f"({'|'.join(UNIFIED_SUBMODES)}, default: auto). "
            "auto = API server when QNA_MODE=api, else the hedge fund aggregator"
        ),
    )
    parser.add_argument(
        "--port",
        type=int,
        default=None,
        help="Port number (api: 8000)",
    )
    parser.add_argument(
        "--host",
        type=str,
        default=None,
        help="Host address (default: 127.0.0.1 in local auth mode, otherwise 0.0.0.0)",
    )
    parser.add_argument(
        "--reload",
        action="store_true",
        help="Enable hot-reload (api mode only)",
    )
    parser.add_argument(
        "--no-browser",
        action="store_true",
        help="Disable auto-open browser on start",
    )
    parser.add_argument(
        "--paper",
        action="store_true",
        default=False,
        help="Force paper trading mode (hedge mode only)",
    )
    parser.add_argument(
        "--backend-port",
        type=int,
        default=None,
        help="Backend API port (fullstack mode only; default: 8000)",
    )
    parser.add_argument(
        "--dashboard-port",
        type=int,
        default=None,
        help="Dashboard UI port (fullstack mode only; default: 3000)",
    )
    parser.add_argument(
        "symbols",
        nargs="*",
        default=None,
        help="Symbols to trade (hedge and agentic modes; default: EURUSD)",
    )
    parser.add_argument(
        "--once",
        action="store_true",
        default=False,
        help="Run exactly one cycle and exit (daemon/hedge/live modes)",
    )
    parser.add_argument(
        "--continuous",
        action="store_true",
        default=False,
        help="Repeat agentic cycles until interrupted (unified --mode agentic)",
    )
    parser.add_argument(
        "--interval",
        type=int,
        default=300,
        help="Seconds between agentic cycles in --continuous mode (default: 300)",
    )
    parser.add_argument(
        "--version",
        action="store_true",
        help="Show version and exit",
    )

    return parser


#  MAIN ENTRY POINT

def main() -> int:
    """Main entry point — routes to the selected mode."""
    if len(sys.argv) > 1 and sys.argv[1] in ("--logs", "logs"):
        return run_logs_cli(sys.argv[2:])
    if len(sys.argv) > 1 and sys.argv[1] == "account":
        return run_account_cli(sys.argv[2:])
    if len(sys.argv) > 1 and sys.argv[1] == "llm":
        return run_llm_cli(sys.argv[2:])
    if len(sys.argv) > 1 and sys.argv[1] == "doctor":
        return run_doctor_cli(sys.argv[2:])

    # Categorized file logging (master plan §51). The stdlib logger keeps its
    # console handler; this adds the category router without changing control
    # flow. A sink failure prints to stderr and never blocks the command.
    try:
        from quant_nanggroe.observability import configure_logging
        configure_logging()
    except Exception as exc:  # pragma: no cover - defensive boot path
        print(f"QNA categorized logging unavailable: {exc}", file=sys.stderr)

    parser = build_parser()
    args, _ = parser.parse_known_args()

    if args.version:
        print(f"Quant Nanggroe Algorithmics v{__version__}")
        return 0

    # ── C5: converge every mode (cli/daemon/api/web) on ONE kill-switch
    # state file. Without this the daemon + api + any bridge each keep their
    # own in-memory switch and never agree (split-brain). Idempotent; tests
    # that set QNA_KILL_SWITCH_STATE_FILE keep their isolation. Fail-closed
    # is enforced inside KillSwitch() if the file later becomes unreadable.
    try:
        from quant_nanggroe.engine.risk.kill_switch import configure_kill_switch_file
        configure_kill_switch_file()
    except Exception:  # pragma: no cover - never block boot on this
        pass

    # Route to the selected mode. `args.mode` is constrained to
    # LAUNCH_MODES by the parser, so an unknown mode here would mean the
    # parser and this table disagree — refuse rather than run a different
    # engine than the one that was asked for.
    mode_map = {
        "unified": run_unified,
        "cli": run_cli,
        "api": run_api,
        "daemon": run_daemon,
        "status": run_status,
        "hedge": run_hedge,
        "live": run_live,
        "tui": run_tui,
        "stop": lambda a: stop_daemon(),
        "backup": lambda a: run_backup(),
        # These three lived only in launch.bat / launch.sh, so the Windows
        # launcher, the POSIX launcher and the installed `qna` console
        # script each had their own path to them — and `launch.sh` ran
        # `npm run dev` while `launch.bat` ran `npm run start`.
        "dashboard": run_dashboard,
        "test": run_test,
        "logs": run_logs,
        "fullstack": run_fullstack,
        "all": run_fullstack,
        "weekly-reset": run_weekly_reset,
    }

    runner = mode_map.get(args.mode)
    if runner is None:
        logger.critical(
            "Unknown launch mode %r — refusing to guess an engine. Valid: %s",
            args.mode, ", ".join(LAUNCH_MODES),
        )
        print(f"  ❌ Unknown launch mode: {args.mode}")
        print(f"     Valid modes: {', '.join(LAUNCH_MODES)}")
        return 2

    exit_code = runner(args)

    # Auto-open browser for api mode (unless --no-browser)
    if args.mode == "api" and not args.no_browser:
        port = args.port or 8000
        _auto_open_browser(f"http://localhost:{port}")

    return exit_code


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        print("\n👋 Shutdown requested.")
        sys.exit(0)
    except Exception as e:
        logger.critical("Fatal error: %s", e)
        sys.exit(1)
