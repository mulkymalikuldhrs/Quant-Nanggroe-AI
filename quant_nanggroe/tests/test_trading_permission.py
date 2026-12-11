"""Fail-closed trading permission gate."""
import json

import pytest

from quant_nanggroe.engine.risk.trading_permission import (
    TradingPermission,
    evaluate_permission,
    load_permission,
)


def _write(tmp_path, payload):
    f = tmp_path / "perm.json"
    f.write_text(json.dumps(payload), encoding="utf-8")
    return f


def test_missing_file_denies(tmp_path):
    perm = load_permission(tmp_path / "does-not-exist.json")
    assert perm.allowed is False
    assert perm.reason == "EVIDENCE_FILE_MISSING"


def test_malformed_json_denies(tmp_path):
    f = tmp_path / "perm.json"
    f.write_text("{not json", encoding="utf-8")
    perm = load_permission(f)
    assert perm.allowed is False
    assert perm.reason == "EVIDENCE_FILE_UNREADABLE"


def test_empty_strategy_list_denies(tmp_path):
    perm = load_permission(_write(tmp_path, {"version": 1, "strategies": {}}))
    assert perm.allowed is False
    assert perm.reason == "NO_STRATEGY_VALIDATED"


def test_wrong_version_denies(tmp_path):
    perm = load_permission(_write(tmp_path, {"version": 2, "strategies": {"x": {}}}))
    assert perm.allowed is False
    assert perm.reason == "EVIDENCE_FILE_INVALID"


def test_strategy_without_oos_pf_is_denied(tmp_path):
    perm = load_permission(
        _write(
            tmp_path,
            {"version": 1, "strategies": {"ensemble": {"oos_profit_factor": None, "oos_trades": 0}}},
        )
    )
    assert evaluate_permission(perm, "ensemble").reason == "OOS_PROFIT_FACTOR_MISSING"


def test_strategy_under_sample_size_is_denied(tmp_path):
    perm = load_permission(
        _write(
            tmp_path,
            {"version": 1, "strategies": {"ensemble": {"oos_profit_factor": 1.8, "oos_trades": 12}}},
        )
    )
    got = evaluate_permission(perm, "ensemble")
    assert got.allowed is False
    assert got.reason == "OOS_SAMPLE_TOO_SMALL"


def test_pf_below_threshold_is_denied(tmp_path):
    perm = load_permission(
        _write(
            tmp_path,
            {"version": 1, "strategies": {"ensemble": {"oos_profit_factor": 0.999, "oos_trades": 260,
                                                        "oos_profit_factor_basis": "net"}}},
        )
    )
    got = evaluate_permission(perm, "ensemble")
    assert got.allowed is False
    assert got.reason == "OOS_PROFIT_FACTOR_BELOW_THRESHOLD"


def test_malformed_numeric_field_denies(tmp_path):
    perm = load_permission(
        _write(
            tmp_path,
            {"version": 1, "strategies": {"ensemble": {"oos_profit_factor": "high", "oos_trades": 260}}},
        )
    )
    assert evaluate_permission(perm, "ensemble").reason == "EVIDENCE_MALFORMED"


def _v2_entry(**overrides):
    """A complete schema-v2 entry — every proof field the gate now demands.

    CORRECTION 2026-10-23 (T1.3): v1 entries (bare net PF + trades + basis) are
    no longer admissible; the audit found every v1 admission invalid. Fields
    that were optional yesterday are now the evidence itself.
    """
    entry = {
        "oos_profit_factor": 1.42,
        "oos_trades": 260,
        "oos_profit_factor_basis": "net",
        "oos_profit_factor_gross": 1.61,
        "evidence_schema": "v2",
        "wf_refit_per_fold": True,
        "wf_warmup_bars": 50,
        "wf_purge_bars": 50,
        "wf_embargo_bars": 50,
        "deflated_sharpe_ratio": 0.83,
        "pbo": 0.22,
        "trade_list_sha256": "a" * 64,
        "measured_at": "2026-11-14T00:00:00+00:00",
    }
    entry.update(overrides)
    return entry


def test_passing_strategy_is_allowed(tmp_path):
    perm = load_permission(
        _write(tmp_path, {"version": 1, "strategies": {"ensemble": _v2_entry()}})
    )
    got = evaluate_permission(perm, "ensemble")
    assert got.allowed is True
    assert got.reason == "OOS_VALIDATED"
    assert got.oos_profit_factor == 1.42
    assert got.oos_trades == 260


def test_v1_shaped_entry_that_would_have_passed_is_now_denied(tmp_path):
    """A v1 entry with a passing net PF is refused wholesale: without the v2
    proof fields it is indistinguishable from the in-sample admissions the
    2026-10-23 audit invalidated."""
    perm = load_permission(
        _write(
            tmp_path,
            {"version": 1, "strategies": {"ensemble": {"oos_profit_factor": 1.42, "oos_trades": 260,
                                                        "oos_profit_factor_basis": "net"}}},
        )
    )
    got = evaluate_permission(perm, "ensemble")
    assert got.allowed is False
    assert got.reason == "EVIDENCE_SCHEMA_V2_REQUIRED"


def test_unknown_strategy_is_denied(tmp_path):
    """A strategy absent from the evidence must never be permitted."""
    perm = load_permission(
        _write(
            tmp_path,
            {"version": 1, "strategies": {"ensemble": {"oos_profit_factor": 1.42, "oos_trades": 260}}},
        )
    )
    got = evaluate_permission(perm, "never_seen_strategy")
    assert got.allowed is False
    assert got.reason == "STRATEGY_NOT_IN_EVIDENCE"


def test_load_denial_survives_evaluate_even_with_passing_evidence(tmp_path):
    """A file-level denial must NOT be laundered into a pass by evaluate().

    Regression guard found by mutation testing: replacing
    `if not perm.allowed:` with `if False:` left every other test green, because
    a denied load carries no evidence and therefore still lands on
    STRATEGY_NOT_IN_EVIDENCE. This test forces the case where a denied
    permission carries evidence that WOULD otherwise qualify.
    """
    del tmp_path
    perm = TradingPermission(
        False,
        "EVIDENCE_FILE_MISSING",
        evidence={
            "version": 1,
            "strategies": {
                "ensemble": {"oos_profit_factor": 9.99, "oos_trades": 9999},
            },
        },
    )
    got = evaluate_permission(perm, "ensemble")
    assert got.allowed is False
    assert got.reason == "EVIDENCE_FILE_MISSING"


def test_denial_names_the_strategy_that_was_refused():
    """The denial must name its subject, not just the file-level reason."""
    perm = TradingPermission(False, "NO_STRATEGY_VALIDATED")
    got = evaluate_permission(perm, "ensemble")
    assert got.allowed is False
    assert got.strategy == "ensemble"
    assert got.reason == "NO_STRATEGY_VALIDATED"


def test_enforce_raises_with_reason_and_strategy():
    perm = evaluate_permission(TradingPermission(False, "NO_STRATEGY_VALIDATED"), "ensemble")
    with pytest.raises(Exception) as exc:
        perm.enforce()
    assert "NO_STRATEGY_VALIDATED" in str(exc.value)
    assert "ensemble" in str(exc.value)


def test_no_strategy_named_denies(tmp_path):
    perm = load_permission(
        _write(
            tmp_path,
            {"version": 1, "strategies": {"ensemble": {"oos_profit_factor": 1.42, "oos_trades": 260}}},
        )
    )
    assert evaluate_permission(perm, None).reason == "NO_STRATEGY_NAMED"
