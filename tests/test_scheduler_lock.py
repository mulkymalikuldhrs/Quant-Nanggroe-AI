"""Behavioral tests for the cross-process scheduler lock (fail-closed)."""
from __future__ import annotations

import os
from pathlib import Path

import pytest

from quant_nanggroe.utils.scheduler_lock import (
    _lock_path,
    acquire_scheduler_lock,
    release_scheduler_lock,
)


@pytest.fixture(autouse=True)
def _clean_lock():
    """Ensure a clean lock file for each test."""
    p = _lock_path()
    try:
        p.unlink(missing_ok=True)
    except OSError:
        pass
    yield
    release_scheduler_lock()
    try:
        p.unlink(missing_ok=True)
    except OSError:
        pass


def test_acquire_returns_true_first_time():
    assert acquire_scheduler_lock() is True


def test_acquire_idempotent_in_same_process():
    assert acquire_scheduler_lock() is True
    assert acquire_scheduler_lock() is True  # already held


def test_release_then_reacquire():
    assert acquire_scheduler_lock() is True
    release_scheduler_lock()
    assert acquire_scheduler_lock() is True


def test_lock_file_contains_pid():
    assert acquire_scheduler_lock() is True
    p = _lock_path()
    assert p.exists()
    content = p.read_text().strip()
    assert content == str(os.getpid())


def test_release_is_noop_when_not_held():
    # Should not raise
    release_scheduler_lock()
    release_scheduler_lock()