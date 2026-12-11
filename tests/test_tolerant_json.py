"""
Tests for D17: tolerant_json.py - tolerant JSON reader.

Invariant: malformed JSON returns documented default + warning, never raises,
never silently rewrites.
"""

import json
import tempfile
from pathlib import Path

import pytest

from quant_nanggroe.utils.tolerant_json import (
    TolerantJSONError,
    TolerantJSONStore,
    tolerant_load_json_file,
    tolerant_read_json,
    tolerant_read_json_or_raise,
)


class TestTolerantReadJson:
    """Test tolerant_read_json function."""

    def test_valid_json_returns_parsed_data(self):
        """Valid JSON returns parsed data."""
        with tempfile.NamedTemporaryFile(mode='w', suffix='.json', delete=False) as f:
            json.dump({"key": "value", "num": 42}, f)
            f.flush()
            path = Path(f.name)

        try:
            result = tolerant_read_json(path, default={})
            assert result == {"key": "value", "num": 42}
        finally:
            path.unlink()

    def test_missing_file_returns_default(self):
        """Missing file returns default with warning."""
        warnings = []

        def log_warning(msg):
            warnings.append(msg)

        result = tolerant_read_json(Path("nonexistent.json"), default={"default": True}, log_warning=log_warning)

        assert result == {"default": True}
        assert len(warnings) == 1
        assert "not found" in warnings[0].lower()

    def test_empty_file_returns_default(self):
        """Empty file returns default with warning."""
        warnings = []

        def log_warning(msg):
            warnings.append(msg)

        with tempfile.NamedTemporaryFile(mode='w', suffix='.json', delete=False) as f:
            f.flush()
            path = Path(f.name)

        try:
            result = tolerant_read_json(path, default={"empty": True}, log_warning=log_warning)

            assert result == {"empty": True}
            assert len(warnings) == 1
            assert "empty" in warnings[0].lower()
        finally:
            path.unlink()

    def test_malformed_json_returns_default(self):
        """Malformed JSON returns default with warning."""
        warnings = []

        def log_warning(msg):
            warnings.append(msg)

        with tempfile.NamedTemporaryFile(mode='w', suffix='.json', delete=False) as f:
            f.write("{ invalid json }")
            f.flush()
            path = Path(f.name)

        try:
            result = tolerant_read_json(path, default={"malformed": True}, log_warning=log_warning)

            assert result == {"malformed": True}
            assert len(warnings) == 1
            assert "malformed" in warnings[0].lower()
        finally:
            path.unlink()

    def test_never_raises_on_malformed(self):
        """Malformed JSON never raises exception."""
        with tempfile.NamedTemporaryFile(mode='w', suffix='.json', delete=False) as f:
            f.write("{ invalid json }")
            f.flush()
            path = Path(f.name)

        try:
            # Should not raise
            result = tolerant_read_json(path, default="default")
            assert result == "default"
        finally:
            path.unlink()

    def test_never_rewrites_file(self):
        """Malformed file is never silently rewritten."""
        with tempfile.NamedTemporaryFile(mode='w', suffix='.json', delete=False) as f:
            f.write("{ invalid json }")
            f.flush()
            path = Path(f.name)

        try:
            original_content = path.read_text()
            tolerant_read_json(path, default="default")
            new_content = path.read_text()
            assert new_content == original_content
        finally:
            path.unlink()

    def test_custom_decoder(self):
        """Custom JSON decoder is used."""
        import json
        from datetime import datetime

        class CustomDecoder(json.JSONDecoder):
            def __init__(self, *args, **kwargs):
                super().__init__(object_hook=self._object_hook, *args, **kwargs)

            def _object_hook(self, obj):
                if "__datetime__" in obj:
                    return datetime.fromisoformat(obj["value"])
                return obj

        with tempfile.NamedTemporaryFile(mode='w', suffix='.json', delete=False) as f:
            json.dump({"dt": {"__datetime__": True, "value": "2024-01-01T12:00:00"}}, f)
            f.flush()
            path = Path(f.name)

        try:
            result = tolerant_read_json(path, default={}, decoder=CustomDecoder)
            assert isinstance(result["dt"], datetime)
            assert result["dt"] == datetime(2024, 1, 1, 12, 0, 0)
        finally:
            path.unlink()

    def test_different_default_types(self):
        """Works with various default types."""
        assert tolerant_read_json(Path("nonexistent.json"), default=[]) == []
        assert tolerant_read_json(Path("nonexistent.json"), default="") == ""
        assert tolerant_read_json(Path("nonexistent.json"), default=0) == 0
        assert tolerant_read_json(Path("nonexistent.json"), default=None) is None
        assert tolerant_read_json(Path("nonexistent.json"), default={"a": 1}) == {"a": 1}


class TestTolerantReadJsonOrRaise:
    """Test strict tolerant_read_json_or_raise function."""

    def test_valid_json_returns_parsed_data_or_raise(self):
        """Valid JSON returns parsed data."""
        with tempfile.NamedTemporaryFile(mode='w', suffix='.json', delete=False) as f:
            json.dump({"key": "value"}, f)
            f.flush()
            path = Path(f.name)

        try:
            result = tolerant_read_json_or_raise(path)
            assert result == {"key": "value"}
        finally:
            path.unlink()

    def test_missing_file_raises(self):
        """Missing file raises FileNotFoundError."""
        with pytest.raises(FileNotFoundError):
            tolerant_read_json_or_raise(Path("nonexistent.json"))

    def test_empty_file_raises(self):
        """Empty file raises ValueError."""
        with tempfile.NamedTemporaryFile(mode='w', suffix='.json', delete=False) as f:
            f.flush()
            path = Path(f.name)

        try:
            with pytest.raises(ValueError):
                tolerant_read_json_or_raise(path)
        finally:
            path.unlink()

    def test_malformed_json_raises(self):
        """Malformed JSON raises JSONDecodeError."""
        with tempfile.NamedTemporaryFile(mode='w', suffix='.json', delete=False) as f:
            f.write("{ invalid }")
            f.flush()
            path = Path(f.name)

        try:
            with pytest.raises(json.JSONDecodeError):
                tolerant_read_json_or_raise(path)
        finally:
            path.unlink()


class TestTolerantJSONStore:
    """Test TolerantJSONStore class."""

    def test_load_missing_returns_default(self):
        """Missing file returns default from factory."""
        store = TolerantJSONStore(Path("nonexistent.json"), default_factory=lambda: {"created": True})
        result = store.load()
        assert result == {"created": True}

    def test_load_with_explicit_default(self):
        """Load accepts explicit default overriding factory."""
        store = TolerantJSONStore(Path("nonexistent.json"), default_factory=lambda: {"factory": True})
        result = store.load(default={"explicit": True})
        assert result == {"explicit": True}

    def test_save_and_load(self):
        """Save and load round-trip."""
        with tempfile.NamedTemporaryFile(suffix='.json', delete=False) as f:
            path = Path(f.name)

        try:
            store = TolerantJSONStore(path, default_factory=lambda: {})
            store.save({"saved": True})
            result = store.load()
            assert result == {"saved": True}
        finally:
            path.unlink()

    def test_update(self):
        """Update modifies and saves."""
        with tempfile.NamedTemporaryFile(suffix='.json', delete=False) as f:
            path = Path(f.name)

        try:
            store = TolerantJSONStore(path, default_factory=lambda: {"count": 0})
            new_data = store.update(lambda d: {"count": d["count"] + 1})
            assert new_data == {"count": 1}

            # Verify persisted
            result = store.load()
            assert result == {"count": 1}
        finally:
            path.unlink()


class TestTolerantLoadJsonFile:
    """Test convenience function."""

    def test_convenience_function(self):
        """tolerant_load_json_file works as convenience wrapper."""
        warnings = []

        def log_warning(msg):
            warnings.append(msg)

        result = tolerant_load_json_file(Path("nonexistent.json"), default={"convenience": True}, log_warning=log_warning)

        assert result == {"convenience": True}
        assert len(warnings) == 1


class TestInvariantBreakingMutations:
    """Tests that demonstrate failure when invariants are broken."""

    def test_malformed_returns_default_not_raises(self):
        """If malformed JSON raises instead of returning default, this fails."""
        # This is the core invariant test
        warnings = []
        def log_warning(msg):
            warnings.append(msg)

        with tempfile.NamedTemporaryFile(mode='w', suffix='.json', delete=False) as f:
            f.write("{ not valid json")
            f.flush()
            path = Path(f.name)

        try:
            result = tolerant_read_json(path, default="SAFE_DEFAULT", log_warning=log_warning)
            # If we get here without exception and result is default, invariant holds
            assert result == "SAFE_DEFAULT"
            assert len(warnings) == 1
            assert "malformed" in warnings[0].lower()
        finally:
            path.unlink()

    def test_malformed_never_rewrites_file(self):
        """If malformed file gets rewritten, this fails."""
        with tempfile.NamedTemporaryFile(mode='w', suffix='.json', delete=False) as f:
            f.write("{ invalid json }")
            f.flush()
            path = Path(f.name)

        try:
            original = path.read_text()
            tolerant_read_json(path, default={})
            after = path.read_text()
            # File must remain unchanged
            assert after == original
        finally:
            path.unlink()

    def test_missing_file_never_creates_file(self):
        """If missing file gets created, this fails."""
        missing_path = Path("definitely_does_not_exist_12345.json")
        assert not missing_path.exists()

        tolerant_read_json(missing_path, default={})

        assert not missing_path.exists()

    def test_default_logs_warning(self):
        """If no warning is logged on error, this fails."""
        warnings = []
        def log_warning(msg):
            warnings.append(msg)

        tolerant_read_json(Path("nonexistent.json"), default={}, log_warning=log_warning)

        assert len(warnings) >= 1


if __name__ == "__main__":
    pytest.main([__file__, "-v"])