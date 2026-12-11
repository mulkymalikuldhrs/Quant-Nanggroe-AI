"""Pipeline Scheduler — runs AutonomousPipeline periodically.

Wired into:
  - ``api/app.py`` lifespan (via ``QNA_SCHEDULER_ENABLED`` env var)
  - ``qna.py daemon`` mode (auto-starts when ``QNA_SCHEDULER_ENABLED`` is set)

Usage::

    from quant_nanggroe.engine.scheduler import PipelineScheduler

    scheduler = PipelineScheduler(interval_minutes=15)
    scheduler.start()
    ...
    scheduler.stop()
"""

from __future__ import annotations

import asyncio
import logging
import threading
from typing import Callable, Optional

logger = logging.getLogger(__name__)

#: The guardian is registered here rather than in a second scheduler. The
#: repo already owns exactly one periodic runner, and a watchdog that lives
#: outside the thing it watches cannot be stopped with it.
GUARDIAN_ENABLE_ENV = "QNA_GUARDIAN_ENABLED"
GUARDIAN_INTERVAL_ENV = "QNA_GUARDIAN_INTERVAL_S"
_DEFAULT_GUARDIAN_INTERVAL_S: float = 300.0


def guardian_enabled() -> bool:
    """Whether the guardian may be registered on the scheduler.

    Off unless `QNA_GUARDIAN_ENABLED=1`. The guardian has its own reason to be
    opt-in rather than riding `QNA_SCHEDULER_ENABLED`: that flag arms the
    *trading* scheduler, and a watchdog that only appears when live trading is
    switched on is not watching anything. The name says what it turns on.
    """
    import os

    return os.environ.get(GUARDIAN_ENABLE_ENV, "0") == "1"


def guardian_interval() -> float:
    """Seconds between guardian passes. Read once, at registration."""
    import os

    raw = os.environ.get(GUARDIAN_INTERVAL_ENV)
    if raw is None:
        return _DEFAULT_GUARDIAN_INTERVAL_S
    try:
        value = float(raw)
    except (TypeError, ValueError):
        logger.warning("%s=%r is not a number; using %.0fs",
                       GUARDIAN_INTERVAL_ENV, raw, _DEFAULT_GUARDIAN_INTERVAL_S)
        return _DEFAULT_GUARDIAN_INTERVAL_S
    return value if value > 0 else _DEFAULT_GUARDIAN_INTERVAL_S


def build_guardian_runner() -> Callable[[], None]:
    """The one-pass function the scheduler will call on the interval.

    `enable_dispatch=False` is load-bearing, not a precaution. `run_once()`
    spawns a coding agent (opencode/hermes) on any WARNING/CRITICAL when
    dispatch is on — an unreviewed action against live state, launched from a
    timer. The scheduled guardian only observes and records; a dispatch stays
    an explicit, human-initiated action via `POST /api/guardian/dispatch`.
    """
    from quant_nanggroe.engine.guardian.core import Guardian, GuardianConfig

    guardian = Guardian(GuardianConfig(enable_dispatch=False))

    def _run_once() -> None:
        results = guardian.run_once()
        fails = [r for r in results if not r.ok]
        if fails:
            logger.warning("guardian scheduled pass: %d/%d checks failing (%s)",
                           len(fails), len(results),
                           ", ".join(r.name for r in fails))
        else:
            logger.info("guardian scheduled pass: all %d checks healthy",
                        len(results))

    return _run_once


class PipelineScheduler:
    """Periodic scheduler for the AutonomousPipeline.

    Runs ``AutonomousPipeline.run_batch()`` on a configurable interval.
    Uses a background thread with its own asyncio event loop so it works
    with or without a pre-existing event loop (e.g. inside the sync daemon).
    """

    def __init__(
        self,
        interval_minutes: int = 15,
        symbols: Optional[list[str]] = None,
    ):
        if interval_minutes < 1:
            raise ValueError("interval_minutes must be >= 1")

        self.interval_minutes = interval_minutes
        self.symbols = symbols  # None = discover dynamically from MT5

        self._running = False
        self._thread: Optional[threading.Thread] = None
        self._loop: Optional[asyncio.AbstractEventLoop] = None
        self._task: Optional[asyncio.Task] = None

        # End-of-session flatten (G-11). One KillSwitch per scheduler, NOT per
        # cycle: the flatten keys off the boundary it has already handled, so a
        # fresh instance every cycle would re-take the baseline forever and
        # never fire. The work itself runs on its own SYNC thread — see
        # `_start_session_flatten_thread` — because flatten_open_positions
        # bridges to execute_order with asyncio.run and refuses to run under a
        # live event loop.
        from quant_nanggroe.engine.risk.kill_switch import KillSwitch

        self._session_kill_switch = KillSwitch()
        self._session_stop = threading.Event()
        self._session_thread: Optional[threading.Thread] = None

        # Guardian watchdog. Optional, and OFF unless QNA_GUARDIAN_ENABLED=1.
        # Like the flatten thread it is a daemon thread on its own stop Event,
        # so it neither shares the trading loop nor outlives `stop()`.
        self._guardian_stop = threading.Event()
        self._guardian_thread: Optional[threading.Thread] = None
        self._guardian_runs = 0

    # ── public API ──────────────────────────────────────────────────

    @property
    def is_running(self) -> bool:
        return self._running

    def start(self) -> None:
        """Start the scheduler in a background daemon thread."""
        if self._running:
            logger.warning("PipelineScheduler already running")
            return
        from quant_nanggroe.utils.scheduler_lock import acquire_scheduler_lock
        if not acquire_scheduler_lock():
            logger.error("PipelineScheduler refused to start — scheduler lock held by another process")
            return

        self._running = True
        self._thread = threading.Thread(
            target=self._run_event_loop,
            daemon=True,
            name="pipeline-scheduler",
        )
        self._thread.start()
        self._start_session_flatten_thread()
        self.start_guardian()
        logger.info(
            "PipelineScheduler started (interval=%d min, symbols=%s)",
            self.interval_minutes,
            self.symbols,
        )

    # ── Guardian watchdog ────────────────────────────────────────────

    @property
    def guardian_running(self) -> bool:
        """Whether the guardian watchdog thread is live. False = never registered."""
        return self._guardian_thread is not None and self._guardian_thread.is_alive()

    @property
    def guardian_runs(self) -> int:
        """Passes completed. Exists so a caller can tell 'registered' from 'running'."""
        return self._guardian_runs

    def start_guardian(self) -> bool:
        """Register the guardian watchdog. Idempotent; returns True if running.

        A no-op returning False when `QNA_GUARDIAN_ENABLED` is not `1`, so the
        scheduler starts normally and simply has no watchdog. Two guards make
        this safe to call twice: the env flag, and the liveness check — a second
        call while the thread is alive returns True without spawning another.
        """
        if not guardian_enabled():
            return False
        if self.guardian_running:
            logger.info("guardian watchdog already registered — not starting a second")
            return True
        interval = guardian_interval()
        try:
            run_once = build_guardian_runner()
        except Exception as exc:
            # A watchdog that cannot be built must not stop the trading
            # scheduler from starting. Fail loudly, keep trading alive.
            logger.error("guardian watchdog registration failed: %s", exc)
            return False

        self._guardian_stop.clear()

        def _loop() -> None:
            while not self._guardian_stop.wait(interval):
                try:
                    run_once()
                except Exception as exc:
                    # A crash here must be visible, not swallowed — the same
                    # reasoning as the session-flatten loop above.
                    logger.error("guardian pass failed: %s", exc)
                self._guardian_runs += 1

        self._guardian_thread = threading.Thread(
            target=_loop, daemon=True, name="qna-guardian",
        )
        self._guardian_thread.start()
        logger.info("Guardian watchdog registered (every %gs, dispatch off)", interval)
        return True

    def stop(self, timeout: float = 5.0) -> None:
        """Stop the scheduler gracefully."""
        self._session_stop.set()
        if self._session_thread is not None and self._session_thread.is_alive():
            self._session_thread.join(timeout=timeout)
        self._guardian_stop.set()
        if self._guardian_thread is not None and self._guardian_thread.is_alive():
            # A guardian pass is HTTP-bound and can outlast the default
            # timeout (9 checks x ~5s against a down API). Join on the same
            # budget, then SAY it is still alive rather than reporting a clean
            # stop that did not happen. The thread is a daemon and re-checks
            # `_guardian_stop` between passes, so it exits on its own; nothing
            # survives into the next start.
            self._guardian_thread.join(timeout=timeout)
            if self._guardian_thread.is_alive():
                logger.warning(
                    "guardian watchdog still mid-pass after %.1fs; it is a "
                    "daemon and will exit after the current pass",
                    timeout,
                )
        self._running = False

        if self._loop is not None and not self._loop.is_closed():
            future = asyncio.run_coroutine_threadsafe(
                self._cancel_task(), self._loop,
            )
            try:
                future.result(timeout=timeout)
            except asyncio.TimeoutError:
                logger.warning("PipelineScheduler stop timed out")
            except Exception as exc:
                logger.warning("PipelineScheduler stop error: %s", exc)

        if self._thread is not None and self._thread.is_alive():
            self._thread.join(timeout=timeout)

        from quant_nanggroe.utils.scheduler_lock import release_scheduler_lock
        release_scheduler_lock()
        logger.info("PipelineScheduler stopped")

    # ── End-of-session flatten (G-11) ────────────────────────────────
    #
    # A dedicated SYNC thread, for the same reason `flatten_open_positions`
    # refuses to run under a live event loop: it bridges to
    # `ExecutionManager.execute_order` with `asyncio.run`, and blocking the
    # scheduler's loop on the broker call it depends on is how a flatten ends
    # up fired and forgotten. This scheduler is the FALLBACK path (qna.py only
    # reaches it when CandleScheduler failed to start), so it must be
    # self-sufficient — it cannot lean on the candle scheduler's thread.

    _SESSION_FLATTEN_INTERVAL_S: float = 300.0

    def _start_session_flatten_thread(self) -> None:
        """Start the periodic session-boundary probe. Idempotent."""
        if self._session_thread is not None and self._session_thread.is_alive():
            return
        self._session_stop.clear()

        def _loop() -> None:
            while not self._session_stop.wait(self._SESSION_FLATTEN_INTERVAL_S):
                try:
                    self._session_kill_switch.run_session_flatten()
                    # Re-attempt ONLY when the last flatten left the book in an
                    # unestablished state. A completed flatten is never
                    # re-attempted, so this cannot double-close.
                    self._session_kill_switch.retry_flatten_if_needed()
                except Exception as exc:
                    # A crash here must be visible, not silently swallowed: a
                    # scheduled protection that dies quietly is the exact
                    # "reads as present but cannot fire" defect.
                    logger.error("Session flatten cycle failed: %s", exc)

        self._session_thread = threading.Thread(
            target=_loop, daemon=True, name="qna-session-flatten"
        )
        self._session_thread.start()
        logger.info(
            "Session flatten scheduled (every %.0fs, boundary read from the "
 "broker's D1 bar — not a clock)",
            self._SESSION_FLATTEN_INTERVAL_S,
        )

    # ── internals ───────────────────────────────────────────────────

    def _run_event_loop(self) -> None:
        """Run the async scheduler loop in a dedicated event loop."""
        self._loop = asyncio.new_event_loop()
        asyncio.set_event_loop(self._loop)
        try:
            self._loop.run_until_complete(self._run_forever())
        except Exception:
            logger.exception("PipelineScheduler event loop failed")
        finally:
            # P1 FIX (2026-08-22): zombie-state guard. After a loop crash,
            # _running stayed True → is_running lied and start() early-returned
            # → scheduler permanently dead while reporting healthy.
            self._running = False
            try:
                self._loop.close()
            except Exception:
                pass

    async def _run_forever(self) -> None:
        """Wrap the scheduler loop as a task so it can be cancelled."""
        self._task = asyncio.create_task(self._run_loop())
        try:
            await self._task
        except asyncio.CancelledError:
            pass

    async def _cancel_task(self) -> None:
        """Cancel the running task from the event loop thread."""
        if self._task is not None and not self._task.done():
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass

    async def _run_loop(self) -> None:
        """Main scheduler loop — cycle then sleep."""
        while self._running:
            await self._run_cycle()
            if self._running:
                await asyncio.sleep(self.interval_minutes * 60)

    async def _run_cycle(self) -> None:
        """Execute one pipeline cycle for all configured symbols."""
        logger.info(
            "Scheduler cycle starting (symbols=%s)",
            self.symbols,
        )

        try:
            from quant_nanggroe.engine.agentic import get_autonomous_pipeline

            pipeline = get_autonomous_pipeline()
            if not pipeline.list_available_strategies():
                pipeline.load_strategies()

            # Dynamic symbol discovery: use configured symbols, or discover from MT5
            symbols = self.symbols or pipeline._discover_tradable_symbols()
            results = await pipeline.run_batch(symbols=symbols)
            success_count = sum(1 for r in results if r.success)

            logger.info(
                "Scheduler cycle complete: %d/%d succeeded",
                success_count,
                len(results),
            )

            for r in results:
                if not r.success:
                    logger.warning(
                        "Symbol %s failed: %s", r.symbol, r.reason,
                    )

        except asyncio.CancelledError:
            raise
        except Exception as exc:
            logger.exception("Scheduler cycle failed: %s", exc)
            try:
                from quant_nanggroe.engine.agentic import SelfCorrection
                from quant_nanggroe.engine.agentic.autonomous import (
                    LessonSeverity,
                )
                sc = SelfCorrection()
                sc.record(
                    category="scheduler",
                    summary="Pipeline cycle failed",
                    detail=str(exc),
                    severity=LessonSeverity.ERROR,
                )
            except Exception as inner:
                logger.warning(
                    "Failed to record lesson for cycle failure: %s", inner,
                )


# ── module-level convenience ──────────────────────────────────────────

_default_scheduler: Optional[PipelineScheduler] = None


def start_default_scheduler(
    interval_minutes: int = 15,
    symbols: Optional[list[str]] = None,
) -> PipelineScheduler:
    """Create and start the default pipeline scheduler.

    The scheduler runs until ``stop_default_scheduler()`` is called.
    Subsequent calls return the same (running) instance.
    """
    global _default_scheduler
    if _default_scheduler is not None and _default_scheduler.is_running:
        logger.warning("Default scheduler already running, returning existing")
        return _default_scheduler
    from quant_nanggroe.utils.scheduler_lock import acquire_scheduler_lock
    if not acquire_scheduler_lock():
        logger.warning(
            "Scheduler lock held by another process — "
            "pipeline scheduler NOT started to prevent duplicate execution.",
        )
        return _default_scheduler  # type: ignore[return-value]
    _default_scheduler = PipelineScheduler(
        interval_minutes=interval_minutes,
        symbols=symbols,
    )
    _default_scheduler.start()
    return _default_scheduler


def stop_default_scheduler(timeout: float = 5.0) -> None:
    """Stop the default pipeline scheduler if running."""
    global _default_scheduler
    if _default_scheduler is not None:
        _default_scheduler.stop(timeout=timeout)
        _default_scheduler = None
    from quant_nanggroe.utils.scheduler_lock import release_scheduler_lock
    release_scheduler_lock()


__all__ = [
    "GUARDIAN_INTERVAL_ENV",
    "PipelineScheduler",
    "build_guardian_runner",
    "guardian_enabled",
    "guardian_interval",
    "start_default_scheduler",
    "stop_default_scheduler",
]
