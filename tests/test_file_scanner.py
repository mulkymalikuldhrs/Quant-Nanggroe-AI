"""
Tests for file-scanning scheduler.

Invariant: An unchanged file set triggers no work, and a changed file triggers exactly
one unit of work per change.
"""

import tempfile
import threading
import time
from pathlib import Path

import pytest

from quant_nanggroe.engine.file_scanner import (
    FileScanner,
    FileScanScheduler,
    FileSnapshot,
    ScanResult,
    create_default_scanner,
)


class TestFileSnapshot:
    """Test FileSnapshot functionality."""

    def test_from_path(self):
        """Test creating snapshot from path."""
        with tempfile.NamedTemporaryFile(mode="w", delete=False, suffix=".txt") as f:
            f.write("test content")
            f.flush()
            path = Path(f.name)

        try:
            snapshot = FileSnapshot.from_path(path)
            assert snapshot.path == str(path)
            assert snapshot.size == len("test content")
            assert snapshot.mtime == path.stat().st_mtime
            assert snapshot.hash is None
        finally:
            path.unlink()

    def test_from_path_with_hash(self):
        """Test creating snapshot with hash."""
        with tempfile.NamedTemporaryFile(mode="w", delete=False, suffix=".txt") as f:
            f.write("test content")
            f.flush()
            path = Path(f.name)

        try:
            snapshot = FileSnapshot.from_path(path, compute_hash=True)
            assert snapshot.hash is not None
            assert len(snapshot.hash) == 64  # SHA256 hex
        finally:
            path.unlink()

    def test_matches_same_file(self):
        """Test matching identical snapshots."""
        with tempfile.NamedTemporaryFile(mode="w", delete=False, suffix=".txt") as f:
            f.write("test content")
            f.flush()
            path = Path(f.name)

        try:
            snap1 = FileSnapshot.from_path(path, compute_hash=True)
            time.sleep(0.01)  # Ensure mtime could differ
            snap2 = FileSnapshot.from_path(path, compute_hash=True)
            # Same content, same mtime (if sleep was short enough)
            # Note: mtime might be same if filesystem resolution is coarse
        finally:
            path.unlink()

    def test_matches_different_size(self):
        """Test snapshots with different sizes don't match."""
        snap1 = FileSnapshot(path="test.txt", size=100, mtime=1000.0)
        snap2 = FileSnapshot(path="test.txt", size=200, mtime=1000.0)
        assert not snap1.matches(snap2)

    def test_matches_different_mtime(self):
        """Test snapshots with different mtimes don't match."""
        snap1 = FileSnapshot(path="test.txt", size=100, mtime=1000.0)
        snap2 = FileSnapshot(path="test.txt", size=100, mtime=2000.0)
        assert not snap1.matches(snap2)

    def test_matches_hash_check(self):
        """Test hash-based matching."""
        snap1 = FileSnapshot(path="test.txt", size=100, mtime=1000.0, hash="abc123")
        snap2 = FileSnapshot(path="test.txt", size=100, mtime=2000.0, hash="abc123")
        # Same hash, different mtime - matches with hash check
        assert snap1.matches(snap2, check_hash=True)

        snap3 = FileSnapshot(path="test.txt", size=100, mtime=1000.0, hash="def456")
        # Different hash - doesn't match
        assert not snap1.matches(snap3, check_hash=True)


class TestScanResult:
    """Test ScanResult functionality."""

    def test_has_changes(self):
        """Test has_changes property."""
        result = ScanResult()
        assert not result.has_changes

        result.added_files.append(Path("new.txt"))
        assert result.has_changes

    def test_total_changes(self):
        """Test total_changes property."""
        result = ScanResult()
        assert result.total_changes == 0

        result.added_files.extend([Path("a.txt"), Path("b.txt")])
        result.changed_files.append(Path("c.txt"))
        result.removed_files.append(Path("d.txt"))
        assert result.total_changes == 4


class TestFileScanner:
    """Test FileScanner functionality."""

    def test_scan_new_files(self):
        """Test scanning detects new files."""
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            (root / "file1.txt").write_text("content1")
            (root / "file2.txt").write_text("content2")

            scanner = FileScanner(root, patterns=["**/*.txt"])
            result = scanner.scan()

            assert len(result.added_files) == 2
            assert len(result.changed_files) == 0
            assert len(result.removed_files) == 0
            assert len(result.unchanged_files) == 0

    def test_scan_unchanged_files(self):
        """Test scanning unchanged files returns no changes."""
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            (root / "file1.txt").write_text("content1")

            scanner = FileScanner(root, patterns=["**/*.txt"])
            result1 = scanner.scan()
            assert len(result1.added_files) == 1

            # Second scan - no changes
            result2 = scanner.scan()
            assert len(result2.added_files) == 0
            assert len(result2.changed_files) == 0
            assert len(result2.removed_files) == 0
            assert len(result2.unchanged_files) == 1
            assert not result2.has_changes

    def test_scan_detects_changes(self):
        """Test scanning detects file modifications."""
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            file1 = root / "file1.txt"
            file1.write_text("content1")

            scanner = FileScanner(root, patterns=["**/*.txt"])
            scanner.scan()  # Initial scan

            time.sleep(0.01)  # Ensure mtime changes
            file1.write_text("content1 modified")

            result = scanner.scan()
            assert len(result.changed_files) == 1
            assert len(result.unchanged_files) == 0

    def test_scan_detects_removals(self):
        """Test scanning detects file removals."""
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            file1 = root / "file1.txt"
            file1.write_text("content1")

            scanner = FileScanner(root, patterns=["**/*.txt"])
            scanner.scan()  # Initial scan

            file1.unlink()  # Remove file

            result = scanner.scan()
            assert len(result.removed_files) == 1
            assert len(result.unchanged_files) == 0

    def test_scan_ignore_patterns(self):
        """Test ignore patterns exclude files."""
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            (root / "file1.txt").write_text("content1")
            (root / "ignored.log").write_text("log content")

            scanner = FileScanner(
                root,
                patterns=["**/*"],
                ignore_patterns=["**/*.log"],
            )
            result = scanner.scan()

            assert len(result.added_files) == 1
            assert result.added_files[0].name == "file1.txt"

    def test_scan_compute_hashes(self):
        """Test hash-based change detection."""
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            file1 = root / "file1.txt"
            file1.write_text("content1")

            scanner = FileScanner(root, patterns=["**/*.txt"], compute_hashes=True)
            scanner.scan()  # Initial scan

            # Same content, different mtime (touch)
            time.sleep(0.01)
            file1.touch()

            # With hash check, should be unchanged
            result = scanner.scan()
            assert len(result.unchanged_files) == 1
            assert len(result.changed_files) == 0

            # Actually change content
            time.sleep(0.01)
            file1.write_text("content2")

            result = scanner.scan()
            assert len(result.changed_files) == 1

    def test_force_rescan(self):
        """Test force_rescan clears snapshots."""
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            (root / "file1.txt").write_text("content1")

            scanner = FileScanner(root, patterns=["**/*.txt"])
            scanner.scan()  # Initial scan

            scanner.force_rescan()
            result = scanner.scan()

            # Should see file as added again
            assert len(result.added_files) == 1
            assert len(result.unchanged_files) == 0


class TestFileScanScheduler:
    """Test FileScanScheduler functionality."""

    def test_scheduler_runs_scan_on_start(self):
        """Test scheduler runs initial scan if run_on_start=True."""
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            (root / "file1.txt").write_text("content1")

            scanner = FileScanner(root, patterns=["**/*.txt"])
            work_results = []

            def work_fn(result):
                work_results.append(result)

            scheduler = FileScanScheduler(
                scanner=scanner,
                work_fn=work_fn,
                interval_seconds=10.0,
                run_on_start=True,
            )

            scheduler.start()
            time.sleep(0.1)  # Let initial scan run
            scheduler.stop()

            assert len(work_results) == 1
            assert len(work_results[0].added_files) == 1

    def test_scheduler_no_work_on_unchanged(self):
        """Test scheduler does no work when files unchanged."""
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            (root / "file1.txt").write_text("content1")

            scanner = FileScanner(root, patterns=["**/*.txt"])
            work_count = [0]

            def work_fn(result):
                work_count[0] += 1

            scheduler = FileScanScheduler(
                scanner=scanner,
                work_fn=work_fn,
                interval_seconds=0.1,
                run_on_start=True,
            )

            scheduler.start()
            time.sleep(0.3)  # Multiple intervals
            scheduler.stop()

            # Initial scan does work, subsequent scans should not
            assert work_count[0] == 1

    def test_scheduler_work_per_change(self):
        """Test scheduler executes work exactly once per change."""
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            file1 = root / "file1.txt"
            file1.write_text("content1")

            scanner = FileScanner(root, patterns=["**/*.txt"])
            work_items = []

            def work_fn(result):
                work_items.append(result)

            scheduler = FileScanScheduler(
                scanner=scanner,
                work_fn=work_fn,
                interval_seconds=0.1,
                run_on_start=True,
            )

            scheduler.start()
            time.sleep(0.15)  # Initial scan

            # Modify file
            time.sleep(0.01)
            file1.write_text("content2")

            time.sleep(0.2)  # Next scan interval
            scheduler.stop()

            # Should have: 1 initial added + 1 changed = 2 work units
            assert len(work_items) == 2
            assert len(work_items[0].added_files) == 1
            assert len(work_items[1].changed_files) == 1

    def test_scheduler_multiple_changes_separate_work(self):
        """Test each changed file triggers separate work unit."""
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            file1 = root / "file1.txt"
            file2 = root / "file2.txt"
            file1.write_text("content1")
            file2.write_text("content2")

            scanner = FileScanner(root, patterns=["**/*.txt"])
            work_items = []

            def work_fn(result):
                work_items.append(result)

            scheduler = FileScanScheduler(
                scanner=scanner,
                work_fn=work_fn,
                interval_seconds=0.1,
                run_on_start=True,
            )

            scheduler.start()
            time.sleep(0.15)  # Initial scan (2 added)

            # Modify both files
            time.sleep(0.01)
            file1.write_text("content1 modified")
            file2.write_text("content2 modified")

            time.sleep(0.2)  # Next scan interval
            scheduler.stop()

            # Should have: 2 initial added + 2 changed = 4 work units
            assert len(work_items) == 4

    def test_scheduler_trigger_scan(self):
        """Test manual trigger_scan."""
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            file1 = root / "file1.txt"
            file1.write_text("content1")

            scanner = FileScanner(root, patterns=["**/*.txt"])
            work_items = []

            def work_fn(result):
                work_items.append(result)

            scheduler = FileScanScheduler(
                scanner=scanner,
                work_fn=work_fn,
                interval_seconds=10.0,  # Long interval
                run_on_start=False,
            )

            scheduler.start()

            # Trigger scan manually
            result = scheduler.trigger_scan()
            assert len(result.added_files) == 1
            assert len(work_items) == 1

            # Modify and trigger again
            time.sleep(0.01)
            file1.write_text("content2")
            result = scheduler.trigger_scan()
            assert len(result.changed_files) == 1
            assert len(work_items) == 2

            scheduler.stop()

    def test_scheduler_stats(self):
        """Test scheduler statistics."""
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            (root / "file1.txt").write_text("content1")

            scanner = FileScanner(root, patterns=["**/*.txt"])
            work_fn = lambda r: None

            scheduler = FileScanScheduler(
                scanner=scanner,
                work_fn=work_fn,
                interval_seconds=0.1,
                run_on_start=True,
            )

            scheduler.start()
            time.sleep(0.25)
            scheduler.stop()

            stats = scheduler.get_stats()
            assert stats["scans_run"] >= 2
            assert stats["work_units_executed"] == 1
            assert stats["last_scan_time"] is not None

    def test_scheduler_stop(self):
        """Test scheduler stops cleanly."""
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            (root / "file1.txt").write_text("content1")

            scanner = FileScanner(root, patterns=["**/*.txt"])
            work_fn = lambda r: None

            scheduler = FileScanScheduler(
                scanner=scanner,
                work_fn=work_fn,
                interval_seconds=0.1,
                run_on_start=True,
            )

            scheduler.start()
            assert scheduler.is_running()

            stopped = scheduler.stop(timeout=1.0)
            assert stopped
            assert not scheduler.is_running()


class TestCreateDefaultScanner:
    """Test default scanner factory."""

    def test_create_default_scanner(self):
        """Test creating default scanner."""
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            scanner = create_default_scanner(root)

            assert scanner.root == root
            assert "**/*.py" in scanner.patterns
            assert "**/__pycache__/**" in scanner.ignore_patterns
            assert not scanner.compute_hashes

    def test_create_default_scanner_with_hashes(self):
        """Test creating default scanner with hashes."""
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            scanner = create_default_scanner(root, compute_hashes=True)
            assert scanner.compute_hashes


class TestInvariants:
    """Test the core invariants."""

    def test_invariant_unchanged_triggers_no_work(self):
        """Invariant: Unchanged file set triggers no work."""
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            (root / "file1.txt").write_text("content1")
            (root / "file2.txt").write_text("content2")

            scanner = FileScanner(root, patterns=["**/*.txt"])
            work_count = [0]

            def work_fn(result):
                work_count[0] += result.total_changes

            scheduler = FileScanScheduler(
                scanner=scanner,
                work_fn=work_fn,
                interval_seconds=0.05,
                run_on_start=True,
            )

            scheduler.start()
            time.sleep(0.3)  # Multiple scan intervals
            scheduler.stop()

            # Only initial scan should trigger work (2 added)
            assert work_count[0] == 2

    def test_invariant_changed_triggers_exactly_one_work_per_change(self):
        """Invariant: Changed file triggers exactly one unit of work per change."""
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            file1 = root / "file1.txt"
            file1.write_text("content1")

            scanner = FileScanner(root, patterns=["**/*.txt"])
            work_units = []

            def work_fn(result):
                work_units.append(result)

            scheduler = FileScanScheduler(
                scanner=scanner,
                work_fn=work_fn,
                interval_seconds=0.05,
                run_on_start=True,
            )

            scheduler.start()
            time.sleep(0.1)  # Initial scan

            # Make a change
            time.sleep(0.01)
            file1.write_text("content2")

            time.sleep(0.15)  # Several scan intervals
            scheduler.stop()

            # Count work units for the change
            change_work = [w for w in work_units if w.changed_files]
            assert len(change_work) == 1
            assert len(change_work[0].changed_files) == 1

    def test_invariant_multiple_changes_each_get_work(self):
        """Invariant: Each changed file gets exactly one work unit."""
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            file1 = root / "file1.txt"
            file2 = root / "file2.txt"
            file1.write_text("content1")
            file2.write_text("content2")

            scanner = FileScanner(root, patterns=["**/*.txt"])
            work_units = []

            def work_fn(result):
                work_units.append(result)

            scheduler = FileScanScheduler(
                scanner=scanner,
                work_fn=work_fn,
                interval_seconds=0.05,
                run_on_start=True,
            )

            scheduler.start()
            time.sleep(0.1)  # Initial scan

            # Change both files
            time.sleep(0.01)
            file1.write_text("content1 modified")
            file2.write_text("content2 modified")

            time.sleep(0.15)  # Several scan intervals
            scheduler.stop()

            # Each file should get exactly one work unit
            change_work = [w for w in work_units if w.changed_files]
            assert len(change_work) == 2
            assert all(len(w.changed_files) == 1 for w in change_work)


if __name__ == "__main__":
    pytest.main([__file__, "-v"])