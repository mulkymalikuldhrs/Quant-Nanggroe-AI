"""Provenance of strategy backtest metadata.

The strategies list used to read an absolute path on a retired external volume
and, when that dead path was absent, silently serve a hand-written 2026-07-14
table as if it were backtest output. These tests pin the two properties that
made that misleading: the path is repo-relative, and every block says where it
came from.
"""

from __future__ import annotations

from pathlib import Path

from quant_nanggroe.api.routes.strategies import (
    _BACKTEST_RESULTS_PATH,
    _backtest_payload,
    get_strategy_metadata,
)

REPO_ROOT = Path(__file__).resolve().parents[1]


def test_backtest_results_path_is_repo_relative():
    assert _BACKTEST_RESULTS_PATH.is_absolute()
    assert _BACKTEST_RESULTS_PATH.is_relative_to(REPO_ROOT)
    assert _BACKTEST_RESULTS_PATH.drive.lower() != "d:"


def test_static_metadata_is_served_as_unverified():
    meta = get_strategy_metadata("mean_reversion")
    bt = _backtest_payload("mean_reversion", meta, {})

    assert bt["verdict"] == "ELIMINATE"
    assert bt["provenance"]["source"] == "static_metadata"
    assert bt["provenance"]["verified"] is False
    assert bt["provenance"]["as_of"]


def test_unlisted_strategy_is_untested_not_invented():
    meta = get_strategy_metadata("no_such_strategy_xyz")
    assert "backtest" not in meta
    assert _backtest_payload("no_such_strategy_xyz", meta, {}) == {
        "verdict": "UNTESTED",
        "provenance": {"source": "none", "verified": False},
    }


def test_file_results_take_precedence_and_are_labelled():
    meta = get_strategy_metadata("mean_reversion")
    bt = _backtest_payload("mean_reversion", meta, {"mean_reversion": {"verdict": "KEEP"}})

    assert bt["verdict"] == "KEEP"
    assert bt["provenance"]["source"] == "file"
    assert bt["provenance"]["path"] == str(_BACKTEST_RESULTS_PATH)
