"""
Independent implementation of tolerant JSON reader.

Based on published algorithm descriptions from TradeBobbyTerminal (MIT).
No source code copied; independent implementation from public documentation.
"""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any, Callable, TypeVar

logger = logging.getLogger(__name__)

T = TypeVar("T")


class TolerantJSONError(Exception):
    """Base exception for tolerant JSON operations."""
    pass


def tolerant_read_json(
    file_path: Path | str,
    default: T,
    *,
    decoder: type[json.JSONDecoder] | None = None,
    log_warning: Callable[[str], None] | None = None,
    max_retries: int = 0,
    retry_delay: float = 0.1
) -> T:
    """Read JSON with tolerance for malformed/missing files.

    Invariant: malformed JSON returns the documented default plus a warning,
    never raises in the caller's face, and never silently rewrites the file.

    Args:
        file_path: Path to JSON file
        default: Default value to return on any error
        decoder: Custom JSON decoder
        log_warning: Callback for warnings (receives warning message)
        max_retries: Maximum retries for transient errors (default 0)
        retry_delay: Delay between retries in seconds

    Returns:
        Parsed JSON data or default value
    """
    file_path = Path(file_path)

    def warn(msg: str):
        if log_warning:
            log_warning(msg)
        else:
            logger.warning(msg)

    # Check file existence
    if not file_path.exists():
        warn(f"File not found: {file_path}, returning default")
        return default

    # Check if file is empty
    try:
        if file_path.stat().st_size == 0:
            warn(f"File empty: {file_path}, returning default")
            return default
    except OSError as e:
        warn(f"Error checking file size: {e}, returning default")
        return default

    # Try to read with retries for transient errors
    last_error = None
    for attempt in range(max_retries + 1):
        try:
            with open(file_path, "r", encoding="utf-8") as f:
                content = f.read()

            if not content.strip():
                warn(f"File empty: {file_path}, returning default")
                return default

            return json.loads(content, cls=decoder)

        except json.JSONDecodeError as e:
            last_error = e
            warn(f"Malformed JSON in {file_path}: {e}, returning default")
            # Don't retry on JSON decode errors - they're not transient
            return default

        except OSError as e:
            last_error = e
            if attempt < max_retries:
                warn(f"Error reading {file_path} (attempt {attempt + 1}/{max_retries + 1}): {e}, retrying...")
                import time
                time.sleep(retry_delay)
            else:
                warn(f"Error reading {file_path} after {max_retries + 1} attempts: {e}, returning default")
                return default

    # Should not reach here, but just in case
    return default


def tolerant_read_json_or_raise(
    file_path: Path | str,
    *,
    decoder: type[json.JSONDecoder] | None = None,
    log_warning: Callable[[str], None] | None = None
) -> Any:
    """Read JSON, raising on error (for cases where failure is preferred).

    This is the strict counterpart to tolerant_read_json.
    """
    file_path = Path(file_path)

    def warn(msg: str):
        if log_warning:
            log_warning(msg)
        else:
            logger.warning(msg)

    if not file_path.exists():
        raise FileNotFoundError(f"File not found: {file_path}")

    try:
        if file_path.stat().st_size == 0:
            raise ValueError(f"File empty: {file_path}")
    except OSError as e:
        raise OSError(f"Error checking file size: {e}") from e

    with open(file_path, "r", encoding="utf-8") as f:
        content = f.read()

    if not content.strip():
        raise ValueError(f"File empty: {file_path}")

    try:
        return json.loads(content, cls=decoder)
    except json.JSONDecodeError as e:
        warn(f"Malformed JSON in {file_path}: {e}")
        raise


class TolerantJSONStore:
    """JSON store with tolerant reads and atomic writes."""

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

    def load(self, default: T | None = None) -> T | None:
        """Load data with tolerant read."""
        if default is None:
            default = self.default_factory()

        return tolerant_read_json(
            self.file_path,
            default=default,
            decoder=self.decoder,
            log_warning=lambda msg: logger.warning(msg)
        )

    def save(self, data: T) -> None:
        """Save data atomically."""
        # Import here to avoid circular dependency
        from quant_nanggroe.utils.atomic_json import atomic_write_json

        atomic_write_json(
            self.file_path,
            data,
            indent=self.indent,
            encoder=self.encoder
        )

    def get(self, default: T | None = None) -> T | None:
        """Get current data (loads if needed)."""
        return self.load(default)

    def update(self, updater: Callable[[T | None], T], default: T | None = None) -> T:
        """Update data using a function."""
        current = self.load(default)
        new_data = updater(current)
        self.save(new_data)
        return new_data


def tolerant_load_json_file(
    file_path: Path | str,
    default: T,
    *,
    log_warning: Callable[[str], None] | None = None
) -> T:
    """Convenience function for one-off tolerant JSON loading.

    This is the primary API for tolerant JSON reading.
    """
    return tolerant_read_json(
        file_path,
        default=default,
        log_warning=log_warning
    )