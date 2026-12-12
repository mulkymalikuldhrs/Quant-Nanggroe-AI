"""Cross-process scheduler lock.

Ensures only one trading scheduler (CandleScheduler or PipelineScheduler) runs
at a time across daemon + API processes. File-based, non-blocking, fail-closed:
if the lock cannot be acquired, the scheduler must NOT start.

Usage:
    from quant_nanggroe.utils.scheduler_lock import acquire_scheduler_lock, release_scheduler_lock

    if not acquire_scheduler_lock():
        logger.error("Another scheduler is already running — refusing to start.")
        return
    try:
        scheduler.start()
    finally:
        release_scheduler_lock()
"""
from __future__ import annotations

import logging
import os
import sys
from pathlib import Path
from typing import Optional

logger = logging.getLogger(__name__)

_LOCK_FILE_ENV = "QNA_SCHEDULER_LOCK_FILE"
_DEFAULT_LOCK = Path("data") / "scheduler.lock"


def _lock_path() -> Path:
    raw = os.environ.get(_LOCK_FILE_ENV)
    if raw:
        return Path(raw)
    # Resolve relative to project root if possible
    try:
        from quant_nanggroe.engine.journal_sync import JOURNAL_DB
        return JOURNAL_DB.parent.parent / "scheduler.lock"
    except Exception:
        return _DEFAULT_LOCK


class _LockHandle:
    """Holds the open file descriptors for the lock (PID file + lock file)."""
    def __init__(self, path: Path, fd, lck_fd, lck_path: Path):
        self.path = path
        self.fd = fd
        self.lck_fd = lck_fd
        self.lck_path = lck_path

    def close(self):
        try:
            if sys.platform == "win32":
                import msvcrt
                msvcrt.locking(self.lck_fd.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                import fcntl
                fcntl.flock(self.lck_fd, fcntl.LOCK_UN)
            self.lck_fd.close()
            self.fd.close()
        except Exception as exc:
            logger.warning("scheduler_lock release error: %s", exc)
        finally:
            try:
                self.fd.close()
            except Exception:
                pass
            try:
                self.lck_fd.close()
            except Exception:
                pass


_handle: Optional[_LockHandle] = None


def acquire_scheduler_lock() -> bool:
    """Try to acquire the cross-process scheduler lock (non-blocking).

    Returns True on success, False if another process holds it.
    Fail-closed: any error → False.
    """
    global _handle
    if _handle is not None:
        return True  # already held in this process

    path = _lock_path()
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        fd = open(path, "w")
        pid_str = str(os.getpid())
        # Write PID to the main lock file (unlocked, readable by any handle).
        fd.write(pid_str)
        fd.flush()
        # Lock a separate .lck file so the PID file remains readable.
        lck_path = path.with_suffix(path.suffix + ".lck")
        lck_fd = open(lck_path, "w")
        if sys.platform == "win32":
            import msvcrt
            msvcrt.locking(lck_fd.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(lck_fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        _handle = _LockHandle(path, fd, lck_fd, lck_path)
        logger.info("Scheduler lock acquired (pid=%d, path=%s)", os.getpid(), path)
        return True
    except (IOError, OSError, BlockingIOError) as exc:
        logger.warning("Scheduler lock NOT acquired — another scheduler may be running: %s", exc)
        try:
            fd.close()
        except Exception:
            pass
        return False
    except Exception as exc:
        logger.error("Scheduler lock acquisition failed (fail-closed): %s", exc)
        return False


def release_scheduler_lock() -> None:
    """Release the scheduler lock. Safe to call multiple times."""
    global _handle
    if _handle is None:
        return
    _handle.close()
    _handle = None
    logger.info("Scheduler lock released")