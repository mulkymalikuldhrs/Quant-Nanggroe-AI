"""
Tests for D15: bounded logger + atomic JSON write + safe read.
"""

import json
import os
import tempfile
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from quant_nanggroe.utils.atomic_json import (
    AtomicWriteError,
    BoundedLogger,
    JSONStore,
    LogEntry,
    SafeReadError,
    atomic_write_json,
    get_bounded_logger,
    safe_read_json,
)


class TestBoundedLogger:
    """Test BoundedLogger invariants."""

    def test_buffer_bounded(self):
        """Invariant: buffer never exceeds max_size."""
        logger = BoundedLogger("test", max_size=5)

        for i in range(10):
            logger.info(f"Message {i}")

        assert len(logger) == 5
        recent = logger.get_recent()
        assert len(recent) == 5
        # Should have last 5 messages
        assert recent[0].message == "Message 5"
        assert recent[-1].message == "Message 9"

    def test_log_levels(self):
        """Test all log levels work."""
        logger = BoundedLogger("test")

        logger.debug("debug")
        logger.info("info")
        logger.warning("warning")
        logger.error("error")
        logger.critical("critical")

        recent = logger.get_recent()
        levels = [e.level for e in recent]
        assert "DEBUG" in levels
        assert "INFO" in levels
        assert "WARNING" in levels
        assert "ERROR" in levels
        assert "CRITICAL" in levels

    def test_get_recent_with_n(self):
        """Test get_recent(n) returns last n entries."""
        logger = BoundedLogger("test", max_size=100)
        for i in range(10):
            logger.info(f"Msg {i}")

        recent = logger.get_recent(3)
        assert len(recent) == 3
        assert recent[0].message == "Msg 7"
        assert recent[-1].message == "Msg 9"

    def test_clear(self):
        """Test clear empties buffer."""
        logger = BoundedLogger("test")
        logger.info("msg1")
        logger.info("msg2")
        logger.clear()
        assert len(logger) == 0

    def test_thread_safety(self):
        """Test logger is thread-safe."""
        logger = BoundedLogger("test", max_size=1000)
        errors = []

        def writer(i):
            try:
                for _ in range(100):
                    logger.info(f"Thread {i}")
            except Exception as e:
                errors.append(e)

        import threading
        threads = [threading.Thread(target=writer, args=(i,)) for i in range(10)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

        assert len(errors) == 0
        assert len(logger) <= 1000


class TestAtomicWriteJSON:
    """Test atomic_write_json invariants."""

    def test_basic_write(self):
        """Test basic atomic write."""
        with tempfile.TemporaryDirectory() as tmpdir:
            file_path = Path(tmpdir) / "test.json"
            data = {"key": "value", "number": 42}

            atomic_write_json(file_path, data)

            assert file_path.exists()
            with open(file_path) as f:
                loaded = json.load(f)
            assert loaded == data

    def test_write_creates_parent_dirs(self):
        """Test write creates parent directories."""
        with tempfile.TemporaryDirectory() as tmpdir:
            file_path = Path(tmpdir) / "subdir" / "nested" / "test.json"
            data = {"test": 1}

            atomic_write_json(file_path, data)

            assert file_path.exists()

    def test_atomic_write_leaves_old_or_new(self):
        """Invariant: atomic write leaves either old or new, never truncated."""
        with tempfile.TemporaryDirectory() as tmpdir:
            file_path = Path(tmpdir) / "test.json"

            # Write initial data
            atomic_write_json(file_path, {"version": 1})

            # Verify initial
            with open(file_path) as f:
                assert json.load(f) == {"version": 1}

            # Write new data
            atomic_write_json(file_path, {"version": 2})

            # Should have new data
            with open(file_path) as f:
                assert json.load(f) == {"version": 2}

    def test_atomic_write_on_replace_failure(self):
        """Test that failure during replace doesn't leave corrupted file."""
        with tempfile.TemporaryDirectory() as tmpdir:
            file_path = Path(tmpdir) / "test.json"
            atomic_write_json(file_path, {"version": 1})

            # Mock os.replace to fail
            with patch("os.replace", side_effect=OSError("Replace failed")):
                with pytest.raises(AtomicWriteError):
                    atomic_write_json(file_path, {"version": 2})

            # Original file should still exist and be valid
            assert file_path.exists()
            with open(file_path) as f:
                assert json.load(f) == {"version": 1}

    def test_custom_encoder(self):
        """Test custom JSON encoder."""
        import datetime

        class CustomEncoder(json.JSONEncoder):
            def default(self, obj):
                if isinstance(obj, datetime.datetime):
                    return obj.isoformat()
                return super().default(obj)

        with tempfile.TemporaryDirectory() as tmpdir:
            file_path = Path(tmpdir) / "test.json"
            data = {"time": datetime.datetime(2024, 1, 1, 12, 0, 0)}

            atomic_write_json(file_path, data, encoder=CustomEncoder)

            with open(file_path) as f:
                loaded = json.load(f)
            assert loaded["time"] == "2024-01-01T12:00:00"


class TestSafeReadJSON:
    """Test safe_read_json invariants."""

    def test_read_valid_json(self):
        """Test reading valid JSON."""
        with tempfile.TemporaryDirectory() as tmpdir:
            file_path = Path(tmpdir) / "test.json"
            data = {"key": "value"}
            with open(file_path, "w") as f:
                json.dump(data, f)

            result = safe_read_json(file_path)
            assert result == data

    def test_read_missing_file_returns_default(self):
        """Test missing file returns default."""
        with tempfile.TemporaryDirectory() as tmpdir:
            file_path = Path(tmpdir) / "missing.json"

            result = safe_read_json(file_path, default={"default": True})
            assert result == {"default": True}

    def test_read_empty_file_returns_default(self):
        """Test empty file returns default."""
        with tempfile.TemporaryDirectory() as tmpdir:
            file_path = Path(tmpdir) / "empty.json"
            file_path.touch()

            result = safe_read_json(file_path, default={"default": True})
            assert result == {"default": True}

    def test_malformed_json_returns_default(self):
        """Invariant: malformed JSON returns default plus warning, never raises."""
        with tempfile.TemporaryDirectory() as tmpdir:
            file_path = Path(tmpdir) / "bad.json"
            with open(file_path, "w") as f:
                f.write("{ invalid json }")

            warnings = []
            def log_warning(msg):
                warnings.append(msg)

            result = safe_read_json(file_path, default={"default": True}, log_warning=log_warning)

            assert result == {"default": True}
            assert len(warnings) == 1
            assert "Malformed JSON" in warnings[0]

    def test_malformed_json_no_warning_callback(self):
        """Test malformed JSON without warning callback doesn't raise."""
        with tempfile.TemporaryDirectory() as tmpdir:
            file_path = Path(tmpdir) / "bad.json"
            with open(file_path, "w") as f:
                f.write("{ invalid json }")

            # Should not raise
            result = safe_read_json(file_path, default={"default": True})
            assert result == {"default": True}

    def test_os_error_returns_default(self):
        """Test OS error returns default."""
        with tempfile.TemporaryDirectory() as tmpdir:
            file_path = Path(tmpdir) / "test.json"
            with open(file_path, "w") as f:
                json.dump({"valid": True}, f)

            # Mock open to raise OSError
            with patch("builtins.open", side_effect=OSError("Permission denied")):
                warnings = []
                result = safe_read_json(file_path, default={"default": True}, log_warning=warnings.append)

                assert result == {"default": True}
                assert len(warnings) == 1
                assert "Error reading" in warnings[0]

    def test_custom_decoder(self):
        """Test custom JSON decoder."""
        class CustomDecoder(json.JSONDecoder):
            def decode(self, s):
                obj = super().decode(s)
                if isinstance(obj, dict) and "special" in obj:
                    obj["special"] = "decoded_" + obj["special"]
                return obj

        with tempfile.TemporaryDirectory() as tmpdir:
            file_path = Path(tmpdir) / "test.json"
            with open(file_path, "w") as f:
                json.dump({"special": "value"}, f)

            result = safe_read_json(file_path, decoder=CustomDecoder)
            assert result["special"] == "decoded_value"


class TestJSONStore:
    """Test JSONStore."""

    def test_load_save(self):
        """Test load and save."""
        with tempfile.TemporaryDirectory() as tmpdir:
            file_path = Path(tmpdir) / "store.json"
            store = JSONStore(file_path, default_factory=lambda: {"count": 0})

            # Initial load returns default
            data = store.load()
            assert data == {"count": 0}

            # Modify and save
            data["count"] = 5
            store.save(data)

            # Reload
            store2 = JSONStore(file_path, default_factory=lambda: {"count": 0})
            loaded = store2.load()
            assert loaded == {"count": 5}

    def test_update_atomic(self):
        """Test atomic update."""
        with tempfile.TemporaryDirectory() as tmpdir:
            file_path = Path(tmpdir) / "store.json"
            store = JSONStore(file_path, default_factory=lambda: {"count": 0})

            new_data = store.update(lambda d: {"count": d["count"] + 1})
            assert new_data == {"count": 1}

            new_data = store.update(lambda d: {"count": d["count"] + 1})
            assert new_data == {"count": 2}

    def test_set(self):
        """Test set."""
        with tempfile.TemporaryDirectory() as tmpdir:
            file_path = Path(tmpdir) / "store.json"
            store = JSONStore(file_path, default_factory=lambda: {})

            store.set({"key": "value"})
            assert store.get() == {"key": "value"}

    def test_caching(self):
        """Test that load caches data."""
        with tempfile.TemporaryDirectory() as tmpdir:
            file_path = Path(tmpdir) / "store.json"
            store = JSONStore(file_path, default_factory=lambda: {"count": 0})

            store.load()
            # Modify file directly
            with open(file_path, "w") as f:
                json.dump({"count": 999}, f)

            # Should return cached
            assert store.get() == {"count": 0}

            # Force reload
            assert store.load(force=True) == {"count": 999}


class TestInvariantBreakingMutations:
    """Tests that demonstrate failure when invariants are broken."""

    def test_atomic_write_no_truncation_on_failure(self):
        """If atomic write leaves truncated file on failure, this test fails."""
        with tempfile.TemporaryDirectory() as tmpdir:
            file_path = Path(tmpdir) / "test.json"
            atomic_write_json(file_path, {"version": 1})

            # Simulate failure during write by making temp file write fail
            original_open = open

            def failing_open(path, *args, **kwargs):
                if ".tmp" in str(path):
                    raise OSError("Disk full")
                return original_open(path, *args, **kwargs)

            with patch("builtins.open", side_effect=failing_open):
                with pytest.raises(AtomicWriteError):
                    atomic_write_json(file_path, {"version": 2})

            # Original must be intact
            assert file_path.exists()
            with open(file_path) as f:
                data = json.load(f)
            assert data == {"version": 1}, f"File corrupted: {data}"

    def test_safe_read_never_raises_on_malformed(self):
        """If safe_read_json raises on malformed JSON, this test fails."""
        with tempfile.TemporaryDirectory() as tmpdir:
            file_path = Path(tmpdir) / "bad.json"
            with open(file_path, "w") as f:
                f.write("not valid json at all")

            # Must not raise
            try:
                result = safe_read_json(file_path, default={"safe": True})
                assert result == {"safe": True}
            except Exception as e:
                pytest.fail(f"safe_read_json raised on malformed JSON: {e}")

    def test_safe_read_never_rewrites_file(self):
        """If safe_read_json rewrites the file, this test fails."""
        with tempfile.TemporaryDirectory() as tmpdir:
            file_path = Path(tmpdir) / "bad.json"
            with open(file_path, "w") as f:
                f.write("{ invalid }")

            original_mtime = file_path.stat().st_mtime

            safe_read_json(file_path, default={"default": True})

            # File should not be modified
            new_mtime = file_path.stat().st_mtime
            assert new_mtime == original_mtime, "File was rewritten!"


if __name__ == "__main__":
    pytest.main([__file__, "-v"])