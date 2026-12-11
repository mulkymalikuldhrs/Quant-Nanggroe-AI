#!/usr/bin/env python3
"""Tests for permission_evidence_gate.py"""
from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path
from unittest.mock import MagicMock, patch

# Add scripts to path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from permission_evidence_gate import (
    Violation,
    compare_values,
    compute_sha256,
    find_evidence_file,
    run_gate,
    validate_strategy,
)


def make_mock_strategies_module(registered_strategies: dict | None = None):
    """Create a mock strategies module with list_strategies and create_strategy."""
    mock = MagicMock()
    if registered_strategies is None:
        registered_strategies = {}
    mock.list_strategies.return_value = registered_strategies
    def create_strategy(name, **kwargs):
        return registered_strategies.get(name)
    mock.create_strategy.side_effect = create_strategy
    return mock


def test_matching_ledger_and_evidence():
    """Test: matching ledger and evidence → 0 violations."""
    with tempfile.TemporaryDirectory() as tmpdir:
        tmp = Path(tmpdir)
        data_dir = tmp / "data"
        data_dir.mkdir()
        plan_reports = tmp / "plan" / "reports"
        plan_reports.mkdir(parents=True)

        ledger = {
            "version": 1,
            "strategies": {
                "test_strat": {
                    "oos_trades": 100,
                    "oos_profit_factor": 1.5,
                    "oos_profit_factor_gross": 1.6,
                    "wf_purge_bars": 10,
                    "wf_embargo_bars": 10,
                    "deflated_sharpe_ratio": 1.2,
                    "pbo": 0.1,
                    "trade_list_sha256": "abc123",
                    "evidence_path": "evidence.json",
                }
            },
        }
        (data_dir / "trading_permission.json").write_text(json.dumps(ledger))

        evidence = {
            "oos_trades": 100,
            "oos_profit_factor": 1.5,
            "oos_profit_factor_gross": 1.6,
            "wf_purge_bars": 10,
            "wf_embargo_bars": 10,
            "deflated_sharpe_ratio": 1.2,
            "pbo": 0.1,
            "trade_list_sha256": "abc123",
        }
        (data_dir / "evidence.json").write_text(json.dumps(evidence))

        import permission_evidence_gate as peg
        peg.DATA_DIR = data_dir
        peg.PLAN_REPORTS_DIR = plan_reports

        # Mock registry to return our test strategy as registered
        with patch("importlib.util.find_spec") as mock_find_spec:
            mock_spec = MagicMock()
            mock_module = make_mock_strategies_module({"test_strat": MagicMock()})
            mock_spec.loader.exec_module.return_value = None
            # When exec_module is called, set the module attributes
            def exec_module_side_effect(mod):
                mod.list_strategies = mock_module.list_strategies
                mod.create_strategy = mock_module.create_strategy
            mock_spec.loader.exec_module.side_effect = exec_module_side_effect
            mock_find_spec.return_value = mock_spec

            success, violations, _ = peg.run_gate()
            assert success, f"Expected PASS, got violations: {[v.message for v in violations]}"
            assert len(violations) == 0


def test_mismatched_trade_count():
    """Test: mismatched trade count → violation naming both numbers."""
    with tempfile.TemporaryDirectory() as tmpdir:
        tmp = Path(tmpdir)
        data_dir = tmp / "data"
        data_dir.mkdir()
        plan_reports = tmp / "plan" / "reports"
        plan_reports.mkdir(parents=True)

        ledger = {
            "version": 1,
            "strategies": {
                "test_strat": {
                    "oos_trades": 453,
                    "oos_profit_factor": 1.53,
                    "oos_profit_factor_gross": 1.54,
                    "wf_purge_bars": 50,
                    "wf_embargo_bars": 50,
                    "deflated_sharpe_ratio": 1.726,
                    "pbo": 0.0,
                    "trade_list_sha256": "f2d57ea7c1d4a551fc1f304762e5807e89e61ebddadb1ecdd30704bdb7e958df",
                    "evidence_path": "evidence.json",
                }
            },
        }
        (data_dir / "trading_permission.json").write_text(json.dumps(ledger))

        evidence = {
            "oos_trades": 111,
            "oos_profit_factor": 1.768,
            "oos_profit_factor_gross": 1.8,
            "wf_purge_bars": 50,
            "wf_embargo_bars": 50,
            "deflated_sharpe_ratio": -2.001,
            "pbo": 0.943,
            "trade_list_sha256": "f2d57ea7c1d4a551fc1f304762e5807e89e61ebddadb1ecdd30704bdb7e958df",
        }
        (data_dir / "evidence.json").write_text(json.dumps(evidence))

        import permission_evidence_gate as peg
        peg.DATA_DIR = data_dir
        peg.PLAN_REPORTS_DIR = plan_reports

        with patch("importlib.util.find_spec") as mock_find_spec:
            mock_spec = MagicMock()
            mock_module = make_mock_strategies_module({"test_strat": MagicMock()})
            def exec_module_side_effect(mod):
                mod.list_strategies = mock_module.list_strategies
                mod.create_strategy = mock_module.create_strategy
            mock_spec.loader.exec_module.side_effect = exec_module_side_effect
            mock_find_spec.return_value = mock_spec

            success, violations, report = peg.run_gate()
            assert not success, "Expected FAIL"
            assert len(violations) >= 1
            msg = violations[0].message
            assert "453" in msg and "111" in msg, f"Violation should name both numbers: {msg}"
            assert "trades" in msg.lower()


def test_duplicate_sha_across_two_ids():
    """Test: duplicate sha256 across two strategy IDs → violation."""
    with tempfile.TemporaryDirectory() as tmpdir:
        tmp = Path(tmpdir)
        data_dir = tmp / "data"
        data_dir.mkdir()
        plan_reports = tmp / "plan" / "reports"
        plan_reports.mkdir(parents=True)

        shared_sha = "f2d57ea7c1d4a551fc1f304762e5807e89e61ebddadb1ecdd30704bdb7e958df"

        ledger = {
            "version": 1,
            "strategies": {
                "strat_a": {
                    "oos_trades": 100,
                    "oos_profit_factor": 1.5,
                    "oos_profit_factor_gross": 1.6,
                    "wf_purge_bars": 10,
                    "wf_embargo_bars": 10,
                    "deflated_sharpe_ratio": 1.2,
                    "pbo": 0.1,
                    "trade_list_sha256": shared_sha,
                    "evidence_path": "evidence_a.json",
                },
                "strat_b": {
                    "oos_trades": 100,
                    "oos_profit_factor": 1.5,
                    "oos_profit_factor_gross": 1.6,
                    "wf_purge_bars": 10,
                    "wf_embargo_bars": 10,
                    "deflated_sharpe_ratio": 1.2,
                    "pbo": 0.1,
                    "trade_list_sha256": shared_sha,
                    "evidence_path": "evidence_b.json",
                },
            },
        }
        (data_dir / "trading_permission.json").write_text(json.dumps(ledger))

        evidence = {
            "oos_trades": 100,
            "oos_profit_factor": 1.5,
            "oos_profit_factor_gross": 1.6,
            "wf_purge_bars": 10,
            "wf_embargo_bars": 10,
            "deflated_sharpe_ratio": 1.2,
            "pbo": 0.1,
            "trade_list_sha256": shared_sha,
        }
        (data_dir / "evidence_a.json").write_text(json.dumps(evidence))
        (data_dir / "evidence_b.json").write_text(json.dumps(evidence))

        import permission_evidence_gate as peg
        peg.DATA_DIR = data_dir
        peg.PLAN_REPORTS_DIR = plan_reports

        with patch("importlib.util.find_spec") as mock_find_spec:
            mock_spec = MagicMock()
            mock_module = make_mock_strategies_module({"strat_a": MagicMock(), "strat_b": MagicMock()})
            def exec_module_side_effect(mod):
                mod.list_strategies = mock_module.list_strategies
                mod.create_strategy = mock_module.create_strategy
            mock_spec.loader.exec_module.side_effect = exec_module_side_effect
            mock_find_spec.return_value = mock_spec

            success, violations, report = peg.run_gate()
            assert not success, "Expected FAIL"
            dup_violations = [v for v in violations if v.code == "DUPLICATE_SHA256"]
            assert len(dup_violations) >= 1, f"Expected DUPLICATE_SHA256 violation, got: {[v.code for v in violations]}"
            assert "strat_a" in dup_violations[0].message or "strat_b" in dup_violations[0].message


def test_unregistered_strategy():
    """Test: unregistered strategy ID → violation."""
    with tempfile.TemporaryDirectory() as tmpdir:
        tmp = Path(tmpdir)
        data_dir = tmp / "data"
        data_dir.mkdir()
        plan_reports = tmp / "plan" / "reports"
        plan_reports.mkdir(parents=True)

        ledger = {
            "version": 1,
            "strategies": {
                "nonexistent_strategy": {
                    "oos_trades": 100,
                    "oos_profit_factor": 1.5,
                    "oos_profit_factor_gross": 1.6,
                    "wf_purge_bars": 10,
                    "wf_embargo_bars": 10,
                    "deflated_sharpe_ratio": 1.2,
                    "pbo": 0.1,
                    "trade_list_sha256": "abc123",
                    "evidence_path": "evidence.json",
                }
            },
        }
        (data_dir / "trading_permission.json").write_text(json.dumps(ledger))

        evidence = {
            "oos_trades": 100,
            "oos_profit_factor": 1.5,
            "oos_profit_factor_gross": 1.6,
            "wf_purge_bars": 10,
            "wf_embargo_bars": 10,
            "deflated_sharpe_ratio": 1.2,
            "pbo": 0.1,
            "trade_list_sha256": "abc123",
        }
        (data_dir / "evidence.json").write_text(json.dumps(evidence))

        import permission_evidence_gate as peg
        peg.DATA_DIR = data_dir
        peg.PLAN_REPORTS_DIR = plan_reports

        with patch("importlib.util.find_spec") as mock_find_spec:
            mock_spec = MagicMock()
            mock_module = make_mock_strategies_module({})  # Empty - no strategies registered
            def exec_module_side_effect(mod):
                mod.list_strategies = mock_module.list_strategies
                mod.create_strategy = mock_module.create_strategy
            mock_spec.loader.exec_module.side_effect = exec_module_side_effect
            mock_find_spec.return_value = mock_spec

            success, violations, report = peg.run_gate()
            assert not success, "Expected FAIL for unregistered strategy"
            unreg_violations = [v for v in violations if v.code == "UNREGISTERED_STRATEGY"]
            assert len(unreg_violations) >= 1, f"Expected UNREGISTERED_STRATEGY, got: {[v.code for v in violations]}"
            assert "nonexistent_strategy" in unreg_violations[0].message


def test_evidence_file_not_found():
    """Test: missing evidence file → violation."""
    with tempfile.TemporaryDirectory() as tmpdir:
        tmp = Path(tmpdir)
        data_dir = tmp / "data"
        data_dir.mkdir()
        plan_reports = tmp / "plan" / "reports"
        plan_reports.mkdir(parents=True)

        ledger = {
            "version": 1,
            "strategies": {
                "test_strat": {
                    "oos_trades": 100,
                    "oos_profit_factor": 1.5,
                    "evidence_path": "nonexistent.json",
                }
            },
        }
        (data_dir / "trading_permission.json").write_text(json.dumps(ledger))

        import permission_evidence_gate as peg
        peg.DATA_DIR = data_dir
        peg.PLAN_REPORTS_DIR = plan_reports

        with patch("importlib.util.find_spec") as mock_find_spec:
            mock_spec = MagicMock()
            mock_module = make_mock_strategies_module({"test_strat": MagicMock()})
            def exec_module_side_effect(mod):
                mod.list_strategies = mock_module.list_strategies
                mod.create_strategy = mock_module.create_strategy
            mock_spec.loader.exec_module.side_effect = exec_module_side_effect
            mock_find_spec.return_value = mock_spec

            success, violations, report = peg.run_gate()
            assert not success, "Expected FAIL for missing evidence"
            not_found = [v for v in violations if v.code == "EVIDENCE_NOT_FOUND"]
            assert len(not_found) >= 1


def test_registry_import_broken():
    """Test: registry import fails → violation (gate fails closed)."""
    with tempfile.TemporaryDirectory() as tmpdir:
        tmp = Path(tmpdir)
        data_dir = tmp / "data"
        data_dir.mkdir()
        plan_reports = tmp / "plan" / "reports"
        plan_reports.mkdir(parents=True)

        ledger = {
            "version": 1,
            "strategies": {
                "test_strat": {
                    "oos_trades": 100,
                    "oos_profit_factor": 1.5,
                    "evidence_path": "evidence.json",
                }
            },
        }
        (data_dir / "trading_permission.json").write_text(json.dumps(ledger))

        evidence = {
            "oos_trades": 100,
            "oos_profit_factor": 1.5,
        }
        (data_dir / "evidence.json").write_text(json.dumps(evidence))

        import permission_evidence_gate as peg
        peg.DATA_DIR = data_dir
        peg.PLAN_REPORTS_DIR = plan_reports

        with patch("importlib.util.find_spec") as mock_find_spec:
            mock_find_spec.return_value = None  # Simulate import failure

            success, violations, report = peg.run_gate()
            assert not success, "Expected FAIL when registry import broken"
            reg_fail = [v for v in violations if v.code == "REGISTRY_IMPORT_FAILED"]
            assert len(reg_fail) >= 1, f"Expected REGISTRY_IMPORT_FAILED, got: {[v.code for v in violations]}"


if __name__ == "__main__":
    # Run tests
    test_matching_ledger_and_evidence()
    print("✓ test_matching_ledger_and_evidence passed")

    test_mismatched_trade_count()
    print("✓ test_mismatched_trade_count passed")

    test_duplicate_sha_across_two_ids()
    print("✓ test_duplicate_sha_across_two_ids passed")

    test_unregistered_strategy()
    print("✓ test_unregistered_strategy passed")

    test_evidence_file_not_found()
    print("✓ test_evidence_file_not_found passed")

    test_registry_import_broken()
    print("✓ test_registry_import_broken passed")

    print("\nAll 6 tests passed!")