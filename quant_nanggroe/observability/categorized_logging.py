"""Categorized verbose logging for every QNA surface.

Contract (master plan §51):

    logs/<category>/<status>/<YYYY-MM-DD>.log

- ``category`` is a lowercase slash path, e.g. ``backend/strategies``.
- ``status`` is ``OK``, ``ERROR``, ``WARN``, ``INFO``, or ``DEBUG``.
- dates are UTC so one process-day maps to one file regardless of timezone.

Existing ``logging.getLogger(__name__)`` calls are captured by the root router
and mapped to ``backend/<module path>``. New code should use ``get_logger`` and
emit both ``ok()`` and ``error()`` branches.
"""

from __future__ import annotations

import json
import logging
import os
import re
import sys
import tarfile
import threading
import time
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Iterable, Iterator, Optional

from quant_nanggroe.core.pii_redaction import redact_pii

__all__ = [
    "CategorizedLogger",
    "LogCategoryError",
    "category_from_logger",
    "cleanup_logs",
    "configure_logging",
    "export_logs",
    "follow_logs",
    "get_logger",
    "log_path",
    "normalize_category",
    "read_recent_logs",
    "reset_logging",
    "status_for_level",
]

LOG_DIR_ENV = "QNA_LOG_DIR"
RETENTION_ENV = "QNA_LOG_RETENTION_DAYS"
EXPORT_ON_TIMEOUT_ENV = "QNA_LOG_EXPORT_ON_TIMEOUT"
DAILY_EXPORT_ENV = "QNA_LOG_DAILY_EXPORT"
DEFAULT_RETENTION_DAYS = 30
STATUSES = ("OK", "ERROR", "WARN", "INFO", "DEBUG")

_CATEGORY_SEGMENT = re.compile(r"^[a-z0-9][a-z0-9_-]*$")
_REPO_ROOT = Path(__file__).resolve().parents[2]
_HANDLER: Optional["CategoryRouterHandler"] = None
_HANDLER_LOCK = threading.Lock()
_LAST_CLEANUP: Optional[date] = None
_LAST_TIMEOUT_EXPORT: dict[str, float] = {}


class LogCategoryError(ValueError):
    """Raised when a category or status would escape the log root."""


def normalize_category(category: str) -> str:
    """Validate and normalize a slash-separated category.

    Rejects absolute paths, empty segments, dot segments, backslashes, and any
    segment outside ``[a-z0-9][a-z0-9_-]*``. This is the path-safety boundary:
    a log category is never allowed to resolve outside the log root.
    """
    if not isinstance(category, str) or not category.strip():
        raise LogCategoryError("category must be a non-empty string")
    if category.startswith("/") or "\\" in category:
        raise LogCategoryError(f"category must be a relative slash path: {category!r}")
    segments = category.strip().split("/")
    if any(seg in ("", ".", "..") for seg in segments):
        raise LogCategoryError(f"category contains an invalid segment: {category!r}")
    for seg in segments:
        if not _CATEGORY_SEGMENT.match(seg):
            raise LogCategoryError(f"category segment is not lowercase safe: {seg!r}")
    return "/".join(segments)


def normalize_status(status: str) -> str:
    value = str(status).strip().upper()
    if value not in STATUSES:
        raise LogCategoryError(
            f"status must be one of {', '.join(STATUSES)}; got {status!r}"
        )
    return value


def status_for_level(levelno: int) -> str:
    if levelno >= logging.ERROR:
        return "ERROR"
    if levelno >= logging.WARNING:
        return "WARN"
    if levelno >= logging.INFO:
        return "INFO"
    return "DEBUG"


def category_from_logger(name: str) -> str:
    """Map a stdlib logger name to a safe category."""
    raw = (name or "backend").strip()
    if raw == "QNA" or raw.startswith("QNA."):
        raw = "backend"
    elif raw.startswith("quant_nanggroe."):
        raw = "backend/" + raw[len("quant_nanggroe.") :]
    elif raw == "quant_nanggroe":
        raw = "backend"
    elif not raw.startswith("backend/"):
        raw = "backend/" + raw
    candidate = raw.replace(".", "/").lower()
    try:
        return normalize_category(candidate)
    except LogCategoryError:
        # A third-party logger name such as ``uvicorn.error`` is safe; anything
        # that still fails is collapsed to a known-good parent.
        safe = re.sub(r"[^a-z0-9/_-]+", "-", candidate).strip("-/")
        safe = re.sub(r"/+", "/", safe) or "backend/uncategorized"
        return normalize_category(safe)


def log_root(root: Optional[Path | str] = None) -> Path:
    if root is not None:
        return Path(root).expanduser().resolve()
    configured = os.environ.get(LOG_DIR_ENV)
    if configured:
        return Path(configured).expanduser().resolve()
    return (_REPO_ROOT / "logs").resolve()


def log_path(
    category: str,
    status: str,
    day: Optional[date | str] = None,
    root: Optional[Path | str] = None,
) -> Path:
    cat = normalize_category(category)
    stat = normalize_status(status)
    if day is None:
        day_text = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    elif isinstance(day, date):
        day_text = day.isoformat()
    else:
        day_text = str(day)
    if not re.match(r"^\d{4}-\d{2}-\d{2}$", day_text):
        raise LogCategoryError(f"date must be YYYY-MM-DD; got {day_text!r}")
    base = log_root(root)
    path = (base / cat / stat / f"{day_text}.log").resolve()
    if not path.is_relative_to(base):
        raise LogCategoryError("log path escaped the log root")
    return path


class _CategoryFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:  # noqa: A003
        category = getattr(record, "qna_category", None) or category_from_logger(
            record.name
        )
        status = getattr(record, "qna_status", None) or status_for_level(
            record.levelno
        )
        timestamp = datetime.fromtimestamp(record.created, timezone.utc).isoformat(
            timespec="milliseconds"
        )
        message = record.getMessage()
        line = f"{timestamp} [{status}] {category} {message}"
        fields = getattr(record, "qna_fields", None)
        if fields:
            try:
                line += " " + json.dumps(fields, default=str, sort_keys=True)
            except (TypeError, ValueError):
                line += f" {fields!r}"
        if record.exc_info:
            line += "\n" + self.formatException(record.exc_info)
        return redact_pii(line)


class CategoryRouterHandler(logging.Handler):
    """Write every record to ``<root>/<category>/<status>/<date>.log``."""

    def __init__(self, root: Path | str) -> None:
        super().__init__()
        self.root = log_root(root)
        self.setFormatter(_CategoryFormatter())

    def emit(self, record: logging.LogRecord) -> None:
        try:
            category = getattr(record, "qna_category", None) or category_from_logger(
                record.name
            )
            status = getattr(record, "qna_status", None) or status_for_level(
                record.levelno
            )
            path = log_path(category, status, root=self.root)
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("a", encoding="utf-8", newline="\n") as fh:
                fh.write(self.format(record) + "\n")
        except Exception as exc:  # never let a log sink crash the caller
            self.handleError(record)
            try:
                print(f"QNA log write failed: {exc}", file=sys.stderr)
            except Exception:
                pass


class CategorizedLogger:
    """Thin facade that attaches category/status/fields to stdlib records."""

    def __init__(self, category: str) -> None:
        self.category = normalize_category(category)
        self._logger = logging.getLogger(f"qna.category.{self.category}")
        level_name = os.environ.get("QNA_LOG_LEVEL", "INFO").upper()
        self._logger.setLevel(getattr(logging, level_name, logging.INFO))

    def _emit(
        self,
        level: int,
        status: str,
        event: str,
        fields: Optional[dict[str, Any]] = None,
        exc_info: Any = None,
    ) -> None:
        self._logger.log(
            level,
            event,
            extra={
                "qna_category": self.category,
                "qna_status": normalize_status(status),
                "qna_fields": fields or {},
            },
            exc_info=exc_info,
        )

    def ok(self, event: str, **fields: Any) -> None:
        self._emit(logging.INFO, "OK", event, fields)

    def error(self, event: str, exc_info: Any = None, **fields: Any) -> None:
        self._emit(logging.ERROR, "ERROR", event, fields, exc_info=exc_info)

    def warn(self, event: str, **fields: Any) -> None:
        self._emit(logging.WARNING, "WARN", event, fields)

    def info(self, event: str, **fields: Any) -> None:
        self._emit(logging.INFO, "INFO", event, fields)

    def debug(self, event: str, **fields: Any) -> None:
        self._emit(logging.DEBUG, "DEBUG", event, fields)

    def timeout(self, event: str, seconds: float, **fields: Any) -> None:
        fields = dict(fields)
        fields["timeout_seconds"] = seconds
        self.error(event, **fields)
        _maybe_export_timeout(self.category)


def get_logger(category: str) -> CategorizedLogger:
    return CategorizedLogger(category)


def configure_logging(
    root: Optional[Path | str] = None,
    *,
    force: bool = False,
    cleanup: bool = True,
) -> CategoryRouterHandler:
    """Install the process-wide router. Idempotent unless ``force=True``."""
    global _HANDLER, _LAST_CLEANUP
    with _HANDLER_LOCK:
        if _HANDLER is not None and not force:
            return _HANDLER
        if _HANDLER is not None:
            logging.getLogger().removeHandler(_HANDLER)
        handler = CategoryRouterHandler(log_root(root))
        logging.getLogger().addHandler(handler)
        _HANDLER = handler
    if cleanup:
        today = datetime.now(timezone.utc).date()
        if _LAST_CLEANUP != today:
            cleanup_logs(root=root)
            _LAST_CLEANUP = today
        try:
            _maybe_export_daily(root=root)
        except Exception as exc:  # telemetry must never block boot
            print(f"QNA daily log export failed: {exc}", file=sys.stderr)
    return handler


def reset_logging() -> None:
    """Remove the router. Used by tests and by explicit teardown."""
    global _HANDLER
    with _HANDLER_LOCK:
        if _HANDLER is not None:
            logging.getLogger().removeHandler(_HANDLER)
            _HANDLER = None


def cleanup_logs(
    root: Optional[Path | str] = None,
    retention_days: Optional[int] = None,
    now: Optional[datetime] = None,
) -> list[Path]:
    """Delete ``*.log`` older than the retention window, inside the root only."""
    base = log_root(root)
    if retention_days is None:
        retention_days = int(os.environ.get(RETENTION_ENV, DEFAULT_RETENTION_DAYS))
    if retention_days < 1:
        raise ValueError("retention_days must be >= 1")
    current = now or datetime.now(timezone.utc)
    cutoff = current.date() - timedelta(days=retention_days)
    removed: list[Path] = []
    if not base.exists():
        return removed
    for path in base.rglob("*.log"):
        if path.is_symlink() or not path.is_file():
            continue
        try:
            resolved = path.resolve()
        except OSError:
            continue
        if not resolved.is_relative_to(base):
            continue
        if "exports" in path.parts:
            continue
        try:
            day = date.fromisoformat(path.stem)
        except ValueError:
            continue
        if day < cutoff:
            try:
                path.unlink()
                removed.append(path)
            except OSError:
                continue
    return removed


def _recent_candidates(
    root: Path,
    category: Optional[str] = None,
    status: Optional[str] = None,
) -> Iterator[tuple[float, Path]]:
    """Yield ``(mtime, path)`` for matching logs without resolving every path.

    ``os.walk(followlinks=False)`` keeps the walk inside ``root``; symlinked
    directories are not traversed and ``exports`` archives are pruned. This is
    the read path for the live tail, where resolving ~700 candidates on Windows
    dominated the request.
    """
    cat = normalize_category(category) if category else None
    stat = normalize_status(status) if status else None
    stack: list[tuple[str, str]] = [(str(root), "")]
    while stack:
        directory, relative_posix = stack.pop()
        try:
            entries = os.scandir(directory)
        except OSError:
            continue
        with entries:
            for entry in entries:
                try:
                    if entry.is_dir(follow_symlinks=False):
                        if entry.name != "exports":
                            child = f"{relative_posix}/{entry.name}" if relative_posix else entry.name
                            stack.append((entry.path, child))
                        continue
                    if not entry.is_file(follow_symlinks=False) or not entry.name.endswith(".log"):
                        continue
                    if cat and relative_posix != cat and not relative_posix.startswith(f"{cat}/"):
                        continue
                    if stat and relative_posix.rsplit("/", 1)[-1] != stat:
                        continue
                    yield entry.stat(follow_symlinks=False).st_mtime_ns, Path(entry.path)
                except OSError:
                    continue


def _matching_files(
    root: Path,
    category: Optional[str] = None,
    status: Optional[str] = None,
    day: Optional[str] = None,
    since: Optional[str] = None,
) -> Iterator[Path]:
    cat = normalize_category(category) if category else None
    stat = normalize_status(status) if status else None
    for path in sorted(root.rglob("*.log")):
        if path.is_symlink() or not path.is_file():
            continue
        if "exports" in path.parts or not path.resolve().is_relative_to(root):
            continue
        relative = path.relative_to(root)
        if cat and not str(relative.parent).replace("\\", "/").startswith(cat):
            continue
        if stat and relative.parent.name != stat:
            continue
        if day and path.stem != day:
            continue
        if since and path.stem < since:
            continue
        yield path


def export_logs(
    root: Optional[Path | str] = None,
    *,
    day: Optional[str] = None,
    since: Optional[str] = None,
    category: Optional[str] = None,
    status: Optional[str] = None,
    output: Optional[Path | str] = None,
) -> Path:
    """Archive matching logs as ``logs/exports/qna-logs-<day>-<ts>.tar.gz``."""
    base = log_root(root)
    files = list(_matching_files(base, category, status, day, since))
    if not files:
        raise FileNotFoundError("no log files match the requested filter")
    exports = (base / "exports").resolve()
    if output is not None:
        target = Path(output).expanduser().resolve()
        if not target.is_relative_to(base) or not target.is_relative_to(exports):
            raise LogCategoryError("export output must stay under logs/exports")
        if target.suffixes[-2:] != [".tar", ".gz"]:
            target = target.with_suffix(".tar.gz")
    else:
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        label = day or since or "all"
        target = exports / f"qna-logs-{label}-{stamp}.tar.gz"
    exports.mkdir(parents=True, exist_ok=True)
    with tarfile.open(target, "w:gz") as archive:
        for path in files:
            archive.add(path, arcname=str(path.relative_to(base)))
    return target


def _maybe_export_daily(
    root: Optional[Path | str] = None,
    now: Optional[datetime] = None,
) -> Optional[Path]:
    """Archive the previous UTC day once; skip when nothing was logged."""
    if os.environ.get(DAILY_EXPORT_ENV, "1") != "1":
        return None
    base = log_root(root)
    previous_day = (now or datetime.now(timezone.utc)).date() - timedelta(days=1)
    label = previous_day.isoformat()
    target = base / "exports" / f"qna-logs-daily-{label}.tar.gz"
    if target.exists():
        return None
    if not any(_matching_files(base, day=label)):
        return None
    return export_logs(root, day=label, output=target)


def _maybe_export_timeout(category: str) -> None:
    if os.environ.get(EXPORT_ON_TIMEOUT_ENV, "1") != "1":
        return
    now = time.monotonic()
    previous = _LAST_TIMEOUT_EXPORT.get(category, 0.0)
    if now - previous < 300:
        return
    _LAST_TIMEOUT_EXPORT[category] = now
    try:
        path = export_logs(day=datetime.now(timezone.utc).strftime("%Y-%m-%d"))
        print(f"QNA timeout log exported: {path}", file=sys.stderr)
    except Exception as exc:
        print(f"QNA timeout log export failed: {exc}", file=sys.stderr)


def _read_lines(path: Path) -> Iterable[str]:
    try:
        with path.open("r", encoding="utf-8", errors="replace") as fh:
            yield from fh
    except OSError:
        return


def _tail_lines(path: Path, limit: int, *, block_size: int = 65536) -> tuple[list[str], bool]:
    """Return the last ``limit`` lines and whether the file holds more.

    Reads backwards in blocks and decodes only the bytes that hold the tail.
    The previous implementation decoded the whole file before slicing, which
    cost seconds on multi-megabyte logs for a 300-line answer.
    """
    try:
        with path.open("rb") as fh:
            fh.seek(0, os.SEEK_END)
            position = fh.tell()
            chunks: list[bytes] = []
            newlines = 0
            while position > 0 and newlines <= limit:
                size = min(block_size, position)
                position -= size
                fh.seek(position)
                chunk = fh.read(size)
                if not chunk:
                    break
                chunks.append(chunk)
                newlines += chunk.count(b"\n")
    except OSError:
        return [], False

    data = b"".join(reversed(chunks))
    lines = data.decode("utf-8", errors="replace").splitlines()
    if len(lines) > limit:
        return lines[-limit:], True
    return lines, False


def read_recent_logs(
    root: Optional[Path | str] = None,
    *,
    limit: int = 200,
    category: Optional[str] = None,
    status: Optional[str] = None,
) -> dict[str, Any]:
    """Return the most recent log lines, newest file last.

    Reads only under the log root (``_matching_files`` enforces containment and
    skips archives) so a category query cannot escape the tree. A missing or
    empty tree returns ``lines: []`` and ``files: 0`` — not an error, because
    "nothing logged yet" is a real state.
    """
    limit = max(1, min(int(limit), 1000))
    base = log_root(root)
    files = []
    for mtime, path in _recent_candidates(base, category, status):
        files.append((mtime, path))
    files.sort(key=lambda item: (-item[0], str(item[1])))

    chunks: list[list[str]] = []
    remaining = limit
    truncated = False
    for _mtime, path in files:
        if remaining <= 0:
            break
        take, has_more = _tail_lines(path, remaining)
        if not take:
            continue
        if has_more:
            truncated = True
        remaining -= len(take)
        chunks.append(take)
    chunks.reverse()
    recent = [line for chunk in chunks for line in chunk]
    return {
        "lines": recent,
        "files": len(chunks),
        "limit": limit,
        "truncated": truncated,
        "source": "categorized",
    }


def follow_logs(
    root: Optional[Path | str] = None,
    *,
    category: Optional[str] = None,
    status: Optional[str] = None,
    once: bool = False,
    poll_seconds: float = 0.5,
) -> int:
    """Print matching lines. ``once=True`` is a snapshot; otherwise tail new."""
    base = log_root(root)
    base.mkdir(parents=True, exist_ok=True)
    if once:
        for path in _matching_files(base, category, status):
            for line in _read_lines(path):
                print(line, end="")
        return 0

    offsets: dict[Path, int] = {}
    for path in _matching_files(base, category, status):
        try:
            offsets[path] = path.stat().st_size
        except OSError:
            offsets[path] = 0
    try:
        while True:
            for path in _matching_files(base, category, status):
                position = offsets.get(path, 0)
                try:
                    size = path.stat().st_size
                except OSError:
                    continue
                if size < position:
                    position = 0
                if size == position:
                    continue
                with path.open("r", encoding="utf-8", errors="replace") as fh:
                    fh.seek(position)
                    for line in fh:
                        print(line, end="")
                    offsets[path] = fh.tell()
            time.sleep(poll_seconds)
    except KeyboardInterrupt:
        return 0
