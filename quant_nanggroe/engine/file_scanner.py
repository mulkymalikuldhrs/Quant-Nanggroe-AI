"""
File-scanning scheduler with configurable interval.

Independent implementation based on published algorithm descriptions from OpenAlice (AGPL-3.0).
No source code copied; only the behavioral specification reimplemented.

Invariant: An unchanged file set triggers no work, and a changed file triggers exactly
one unit of work per change.
"""

import fnmatch
import hashlib
import os
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Optional


@dataclass(frozen=True)
class FileSnapshot:
    """Snapshot of a file's state."""

    path: str
    size: int
    mtime: float
    hash: Optional[str] = None

    @classmethod
    def from_path(cls, path: Path, compute_hash: bool = False) -> "FileSnapshot":
        """Create snapshot from a file path."""
        stat = path.stat()
        file_hash = None
        if compute_hash:
            with open(path, "rb") as f:
                file_hash = hashlib.sha256(f.read()).hexdigest()
        return cls(
            path=str(path),
            size=stat.st_size,
            mtime=stat.st_mtime,
            hash=file_hash,
        )

    def matches(self, other: "FileSnapshot", check_hash: bool = False) -> bool:
        """Check if this snapshot matches another."""
        if check_hash and self.hash is not None and other.hash is not None:
            # When hash checking is enabled, hash is authoritative
            return self.hash == other.hash
        # Without hash check, compare size and mtime
        return self.size == other.size and self.mtime == other.mtime


@dataclass
class ScanResult:
    """Result of a directory scan."""

    changed_files: list[Path] = field(default_factory=list)
    added_files: list[Path] = field(default_factory=list)
    removed_files: list[Path] = field(default_factory=list)
    unchanged_files: list[Path] = field(default_factory=list)

    @property
    def has_changes(self) -> bool:
        """Whether any changes were detected."""
        return bool(self.changed_files or self.added_files or self.removed_files)

    @property
    def total_changes(self) -> int:
        """Total number of file changes."""
        return len(self.changed_files) + len(self.added_files) + len(self.removed_files)


class FileScanner:
    """
    File system scanner with change detection.

    Invariant: An unchanged file set triggers no work, and a changed file triggers
    exactly one unit of work per change.
    """

    def __init__(
        self,
        root: Path,
        patterns: list[str] = None,
        ignore_patterns: list[str] = None,
        compute_hashes: bool = False,
    ):
        """
        Initialize the file scanner.

        Args:
            root: Root directory to scan.
            patterns: Glob patterns to include (default: ["**/*"]).
            ignore_patterns: Glob patterns to exclude.
            compute_hashes: Whether to compute file hashes for precise change detection.
        """
        self.root = Path(root).resolve()
        self.patterns = patterns or ["**/*"]
        self.ignore_patterns = ignore_patterns or []
        self.compute_hashes = compute_hashes

        self._snapshots: dict[str, FileSnapshot] = {}
        self._lock = threading.RLock()

    def _should_include(self, path: Path) -> bool:
        """Check if a file should be included based on patterns."""
        rel_path = path.relative_to(self.root)
        rel_str = str(rel_path)
        name = path.name

        # Check ignore patterns first
        for pattern in self.ignore_patterns:
            if fnmatch.fnmatch(rel_str, pattern) or fnmatch.fnmatch(name, pattern):
                return False
            # Also handle **/ prefix patterns for root-level files
            if pattern.startswith("**/") and fnmatch.fnmatch(name, pattern[3:]):
                return False

        # Check include patterns - match against both relative path and filename
        for pattern in self.patterns:
            if fnmatch.fnmatch(rel_str, pattern) or fnmatch.fnmatch(name, pattern):
                return True
            # Also handle **/ prefix patterns for root-level files
            if pattern.startswith("**/") and fnmatch.fnmatch(name, pattern[3:]):
                return True

        return False

    def scan(self) -> ScanResult:
        """
        Scan the directory and detect changes.

        Returns:
            ScanResult with lists of changed, added, removed, and unchanged files.
        """
        with self._lock:
            current_snapshots: dict[str, FileSnapshot] = {}
            result = ScanResult()

            # Scan current files
            for path in self.root.rglob("*"):
                if not path.is_file():
                    continue
                if not self._should_include(path):
                    continue

                rel_path = str(path.relative_to(self.root))
                snapshot = FileSnapshot.from_path(path, self.compute_hashes)
                current_snapshots[rel_path] = snapshot

                # Check against previous snapshot
                prev_snapshot = self._snapshots.get(rel_path)
                if prev_snapshot is None:
                    result.added_files.append(path)
                elif not prev_snapshot.matches(snapshot, self.compute_hashes):
                    result.changed_files.append(path)
                else:
                    result.unchanged_files.append(path)

            # Check for removed files
            for rel_path in self._snapshots:
                if rel_path not in current_snapshots:
                    result.removed_files.append(self.root / rel_path)

            # Update snapshots
            self._snapshots = current_snapshots

            return result

    def get_snapshot(self, rel_path: str) -> Optional[FileSnapshot]:
        """Get the current snapshot for a relative path."""
        with self._lock:
            return self._snapshots.get(rel_path)

    def force_rescan(self) -> None:
        """Force a full rescan on next scan by clearing snapshots."""
        with self._lock:
            self._snapshots.clear()


class FileScanScheduler:
    """
    Scheduler that runs file scans at a configurable interval.

    Invariant: An unchanged file set triggers no work, and a changed file triggers
    exactly one unit of work per change.
    """

    def __init__(
        self,
        scanner: FileScanner,
        work_fn: Callable[[ScanResult], None],
        interval_seconds: float = 60.0,
        run_on_start: bool = True,
    ):
        """
        Initialize the scheduler.

        Args:
            scanner: FileScanner instance to use.
            work_fn: Function to call with ScanResult when changes detected.
                     Called exactly once per changed/added/removed file.
            interval_seconds: Scan interval in seconds (default 60).
            run_on_start: Whether to run an initial scan immediately.
        """
        self.scanner = scanner
        self.work_fn = work_fn
        self.interval_seconds = interval_seconds
        self.run_on_start = run_on_start

        self._thread: Optional[threading.Thread] = None
        self._stop_event = threading.Event()
        self._lock = threading.Lock()
        self._stats = {
            "scans_run": 0,
            "changes_detected": 0,
            "work_units_executed": 0,
            "last_scan_time": None,
            "last_changes_time": None,
        }

    def start(self) -> None:
        """Start the scheduler."""
        with self._lock:
            if self._thread is not None and self._thread.is_alive():
                return

            self._stop_event.clear()
            self._thread = threading.Thread(target=self._run_loop, daemon=True)
            self._thread.start()

    def stop(self, timeout: float = 5.0) -> bool:
        """
        Stop the scheduler.

        Args:
            timeout: Maximum time to wait for thread to stop.

        Returns:
            True if stopped cleanly, False if timed out.
        """
        self._stop_event.set()
        if self._thread is not None:
            self._thread.join(timeout=timeout)
            if self._thread.is_alive():
                return False
            self._thread = None
        return True

    def _run_loop(self) -> None:
        """Main scheduler loop."""
        if self.run_on_start:
            self._run_scan()

        while not self._stop_event.is_set():
            # Wait for interval or stop event
            if self._stop_event.wait(timeout=self.interval_seconds):
                break
            self._run_scan()

    def _run_scan(self) -> None:
        """Run a single scan and process changes."""
        result = self.scanner.scan()

        with self._lock:
            self._stats["scans_run"] += 1
            self._stats["last_scan_time"] = time.time()

        if result.has_changes:
            with self._lock:
                self._stats["changes_detected"] += result.total_changes
                self._stats["last_changes_time"] = time.time()

            # Execute work for each change exactly once
            for file_path in result.added_files:
                self.work_fn(ScanResult(added_files=[file_path]))
                with self._lock:
                    self._stats["work_units_executed"] += 1

            for file_path in result.changed_files:
                self.work_fn(ScanResult(changed_files=[file_path]))
                with self._lock:
                    self._stats["work_units_executed"] += 1

            for file_path in result.removed_files:
                self.work_fn(ScanResult(removed_files=[file_path]))
                with self._lock:
                    self._stats["work_units_executed"] += 1

    def trigger_scan(self) -> ScanResult:
        """
        Trigger an immediate scan outside the regular interval.

        Returns:
            ScanResult from the scan.
        """
        result = self.scanner.scan()
        if result.has_changes:
            with self._lock:
                self._stats["changes_detected"] += result.total_changes
                self._stats["last_changes_time"] = time.time()

            for file_path in result.added_files:
                self.work_fn(ScanResult(added_files=[file_path]))
                with self._lock:
                    self._stats["work_units_executed"] += 1

            for file_path in result.changed_files:
                self.work_fn(ScanResult(changed_files=[file_path]))
                with self._lock:
                    self._stats["work_units_executed"] += 1

            for file_path in result.removed_files:
                self.work_fn(ScanResult(removed_files=[file_path]))
                with self._lock:
                    self._stats["work_units_executed"] += 1

        with self._lock:
            self._stats["scans_run"] += 1
            self._stats["last_scan_time"] = time.time()

        return result

    def get_stats(self) -> dict:
        """Get scheduler statistics."""
        with self._lock:
            return dict(self._stats)

    def is_running(self) -> bool:
        """Check if scheduler is running."""
        with self._lock:
            return self._thread is not None and self._thread.is_alive()


def create_default_scanner(root: Path, compute_hashes: bool = False) -> FileScanner:
    """Create a scanner with sensible defaults for code repositories."""
    return FileScanner(
        root=root,
        patterns=["**/*.py", "**/*.ts", "**/*.tsx", "**/*.json", "**/*.md", "**/*.yaml", "**/*.yml"],
        ignore_patterns=[
            "**/__pycache__/**",
            "**/.git/**",
            "**/.venv/**",
            "**/node_modules/**",
            "**/.pytest_cache/**",
            "**/dist/**",
            "**/build/**",
            "**/*.pyc",
            "**/*.log",
        ],
        compute_hashes=compute_hashes,
    )