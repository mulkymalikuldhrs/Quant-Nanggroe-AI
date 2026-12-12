"""
Independent implementation of bounded logger + atomic JSON write + safe read.

Based on published algorithm descriptions from TradeBobbyTerminal (MIT).
No source code copied; independent implementation from public documentation.
"""

from __future__ import annotations

import json
import logging
import os
import tempfile
import threading
from collections import deque
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Callable, Generic, TypeVar

T = TypeVar("T")


@dataclass
class LogEntry:
    """A single log entry."""
    level: str
    message: str
    timestamp: datetime
    extra: dict[str, Any] = None

    def __post_init__(self):
        if self.extra is None:
            self.extra = {}


class BoundedLogger:
    """Logger with bounded in-memory buffer and optional file output.

    Invariant: buffer never exceeds max_size; oldest entries are dropped.
    """

    def __init__(
        self,
        name: str,
        max_size: int = 10000,
        file_path: Path | str | None = None,
        level: int = logging.INFO
    ):
        self.name = name
        self.max_size = max_size
        self.file_path = Path(file_path) if file_path else None
        self.level = level

        self._buffer: deque[LogEntry] = deque(maxlen=max_size)
        self._lock = threading.RLock()
        self._file_handler: logging.Handler | None = None

        # Set up standard logger
        self._logger = logging.getLogger(name)
        self._logger.setLevel(level)

        if self.file_path:
            self._setup_file_handler()

    def _setup_file_handler(self) -> None:
        """Set up rotating file handler."""
        self.file_path.parent.mkdir(parents=True, exist_ok=True)
        self._file_handler = logging.FileHandler(self.file_path)
        self._file_handler.setLevel(self.level)
        formatter = logging.Formatter(
            "%(asctime)s - %(name)s - %(levelname)s - %(message)s"
        )
        self._file_handler.setFormatter(formatter)
        self._logger.addHandler(self._file_handler)

    def _log(self, level: int, message: str, extra: dict[str, Any] | None = None) -> None:
        """Internal log method."""
        entry = LogEntry(
            level=logging.getLevelName(level),
            message=message,
            timestamp=datetime.utcnow(),
            extra=extra
        )

        with self._lock:
            self._buffer.append(entry)

        # Also log to standard logger
        self._logger.log(level, message, extra=extra)

    def debug(self, message: str, extra: dict[str, Any] | None = None) -> None:
        self._log(logging.DEBUG, message, extra)

    def info(self, message: str, extra: dict[str, Any] | None = None) -> None:
        self._log(logging.INFO, message, extra)

    def warning(self, message: str, extra: dict[str, Any] | None = None) -> None:
        self._log(logging.WARNING, message, extra)

    def error(self, message: str, extra: dict[str, Any] | None = None) -> None:
        self._log(logging.ERROR, message, extra)

    def critical(self, message: str, extra: dict[str, Any] | None = None) -> None:
        self._log(logging.CRITICAL, message, extra)

    def get_recent(self, n: int | None = None) -> list[LogEntry]:
        """Get recent log entries."""
        with self._lock:
            if n is None:
                return list(self._buffer)
            return list(self._buffer)[-n:]

    def clear(self) -> None:
        """Clear the buffer."""
        with self._lock:
            self._buffer.clear()

    def __len__(self) -> int:
        with self._lock:
            return len(self._buffer)


# ──────────────────────────────────────────────────────────────────────
# Atomic JSON write + safe read
# ──────────────────────────────────────────────────────────────────────

class AtomicJSONError(Exception):
    """Base exception for atomic JSON operations."""
    pass


class AtomicWriteError(AtomicJSONError):
    """Raised when atomic write fails."""
    pass


class SafeReadError(AtomicJSONError):
    """Raised when safe read fails."""
    pass


def atomic_write_json(
    file_path: Path | str,
    data: Any,
    *,
    indent: int = 2,
    encoder: type[json.JSONEncoder] | None = None,
    mode: int = 0o644
) -> None:
    """Atomically write JSON to a file.

    Invariant: atomic write leaves either the old or the new file,
    never a truncated one.

    Args:
        file_path: Target file path
        data: Data to serialize as JSON
        indent: JSON indentation
        encoder: Custom JSON encoder
        mode: File permissions

    Raises:
        AtomicWriteError: If write fails
    """
    file_path = Path(file_path)
    file_path.parent.mkdir(parents=True, exist_ok=True)

    # Serialize first (may raise)
    json_str = json.dumps(data, indent=indent, cls=encoder)

    # Write to temp file in same directory (for atomic rename)
    tmp_path = file_path.parent / f".{file_path.name}.{os.getpid()}.tmp"
    try:
        with open(tmp_path, "w", encoding="utf-8") as tmp:
            tmp.write(json_str)
            tmp.flush()
            os.fsync(tmp.fileno())
    except Exception as e:
        # Clean up temp file on error
        try:
            tmp_path.unlink()
        except OSError:
            pass
        raise AtomicWriteError(f"Failed to write temp file: {e}") from e
    # Atomic replace
    try:
        os.replace(tmp_path, file_path)
        os.chmod(file_path, mode)
    except Exception as e:
        # Clean up temp file on error
        try:
            tmp_path.unlink()
        except OSError:
            pass
        raise AtomicWriteError(f"Failed to replace file: {e}") from e


def safe_read_json(
    file_path: Path | str,
    default: T | None = None,
    *,
    decoder: type[json.JSONDecoder] | None = None,
    log_warning: Callable[[str], None] | None = None
) -> T | None:
    """Safely read JSON from a file.

    Invariant: malformed JSON returns the documented default plus a warning,
    never raises in the caller's face, and never silently rewrites the file.

    Args:
        file_path: File to read
        default: Default value if file missing or malformed
        decoder: Custom JSON decoder
        log_warning: Optional callback for warnings (receives warning message)

    Returns:
        Parsed JSON data or default
    """
    file_path = Path(file_path)

    if not file_path.exists():
        if log_warning:
            log_warning(f"File not found: {file_path}, returning default")
        return default

    try:
        with open(file_path, "r", encoding="utf-8") as f:
            content = f.read()

        if not content.strip():
            if log_warning:
                log_warning(f"File empty: {file_path}, returning default")
            return default

        return json.loads(content, cls=decoder)

    except json.JSONDecodeError as e:
        if log_warning:
            log_warning(f"Malformed JSON in {file_path}: {e}, returning default")
        return default

    except OSError as e:
        if log_warning:
            log_warning(f"Error reading {file_path}: {e}, returning default")
        return default


# ──────────────────────────────────────────────────────────────────────
# JSONStore: combine atomic write + safe read with caching
# ──────────────────────────────────────────────────────────────────────

class JSONStore(Generic[T]):
    """Thread-safe JSON store with atomic writes and safe reads."""

    def __init__(
        self,
        file_path: Path | str,
        default_factory: Callable[[], T] | None = None,
        *,
        indent: int = 2,
        encoder: type[json.JSONEncoder] | None = None,
        decoder: type[json.JSONDecoder] | None = None
    ):
        self.file_path = Path(file_path)
        self.default_factory = default_factory or (lambda: None)  # type: ignore
        self.indent = indent
        self.encoder = encoder
        self.decoder = decoder
        self._lock = threading.RLock()
        self._cache: T | None = None
        self._loaded = False

    def load(self, force: bool = False) -> T | None:
        """Load data from file (with caching)."""
        with self._lock:
            if self._loaded and not force:
                return self._cache

            def log_warning(msg: str):
                logging.getLogger(__name__).warning(msg)

            data = safe_read_json(
                self.file_path,
                default=None,
                decoder=self.decoder,
                log_warning=log_warning
            )

            if data is None:
                data = self.default_factory()

            self._cache = data
            self._loaded = True
            return data

    def save(self, data: T | None = None) -> None:
        """Save data to file atomically."""
        with self._lock:
            if data is not None:
                self._cache = data

            if self._cache is not None:
                atomic_write_json(
                    self.file_path,
                    self._cache,
                    indent=self.indent,
                    encoder=self.encoder
                )

    def get(self) -> T | None:
        """Get current cached data (loads if needed)."""
        return self.load()

    def update(self, updater: Callable[[T | None], T]) -> T:
        """Atomically update data using a function."""
        with self._lock:
            current = self.load()
            new_data = updater(current)
            self._cache = new_data
            self.save(new_data)
            return new_data

    def set(self, data: T) -> None:
        """Set data and save."""
        with self._lock:
            self._cache = data
            self.save(data)


# ──────────────────────────────────────────────────────────────────────
# Global logger registry
# ──────────────────────────────────────────────────────────────────────

_loggers: dict[str, BoundedLogger] = {}
_loggers_lock = threading.Lock()


def get_bounded_logger(
    name: str,
    max_size: int = 10000,
    file_path: Path | str | None = None,
    level: int = logging.INFO
) -> BoundedLogger:
    """Get or create a bounded logger."""
    with _loggers_lock:
        if name not in _loggers:
            _loggers[name] = BoundedLogger(name, max_size, file_path, level)
        return _loggers[name]