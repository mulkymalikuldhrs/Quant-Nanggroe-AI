"""Schema-v2 admission tests for the trading-permission gate (T1.3).

Every refusal below is produced by the real ``evaluate_permission`` gate, not by
a mock. The cases follow the gate's check order so a regression names the field
that broke instead of hiding behind a generic denial. The final case is the
positive control: a complete, fresh v2 entry is admitted.
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from quant_nanggroe.engine.risk.trading_permission import (
    MAX_EVIDENCE_AGE_DAYS,
    MAX_PBO,
    MAX_PLAUSIBLE_OOS_TRADES,
    MIN_OOS_PROFIT_FACTOR,
    MIN_OOS_TRADES,
    evaluate_permission,
    load_permission,
)


def _v2_entry(**overrides):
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
        "measured_at": "2026-11-20T00:00:00+00:00",
    }
    entry.update(overrides)
    return entry


def _write(tmp_path: Path, payload, name: str = "perm.json") -> Path:
    target = tmp_path / name
    target.write_text(json.dumps(payload), encoding="utf-8")
    return target


def _evaluate(tmp_path: Path, entry, strategy: str = "ensemble"):
    payload = {"version": 1, "strategies": {"ensemble": entry}}
    return evaluate_permission(load_permission(_write(tmp_path, payload)), strategy)


def test_missing_evidence_file_denies(tmp_path):
    got = evaluate_permission(load_permission(tmp_path / "absent.json"), "ensemble")
    assert (got.allowed, got.reason) == (False, "EVIDENCE_FILE_MISSING")


def test_unreadable_evidence_file_denies(tmp_path):
    target = tmp_path / "perm.json"
    target.write_text("{not json", encoding="utf-8")
    got = evaluate_permission(load_permission(target), "ensemble")
    assert (got.allowed, got.reason) == (False, "EVIDENCE_FILE_UNREADABLE")


@pytest.mark.parametrize(
    "payload",
    [
        [],
        {"version": True, "strategies": {"ensemble": {}}},
        {"version": 2, "strategies": {"ensemble": {}}},
        {"version": 1, "strategies": {}},
        {"version": 1, "strategies": None},
    ],
)
def test_invalid_payload_denies(tmp_path, payload):
    got = evaluate_permission(
        load_permission(_write(tmp_path, payload)), "ensemble"
    )
    assert got.allowed is False
    assert got.reason in {"EVIDENCE_FILE_INVALID", "NO_STRATEGY_VALIDATED"}


def test_empty_strategy_map_denies_as_not_validated(tmp_path):
    got = evaluate_permission(
        load_permission(_write(tmp_path, {"version": 1, "strategies": {}})), "ensemble"
    )
    assert (got.allowed, got.reason) == (False, "NO_STRATEGY_VALIDATED")


def test_no_strategy_named_denies(tmp_path):
    got = _evaluate(tmp_path, _v2_entry(), strategy="")
    assert (got.allowed, got.reason) == (False, "NO_STRATEGY_NAMED")


def test_unknown_strategy_denies(tmp_path):
    got = _evaluate(tmp_path, _v2_entry(), strategy="not-listed")
    assert (got.allowed, got.reason) == (False, "STRATEGY_NOT_IN_EVIDENCE")


def test_missing_profit_factor_denies(tmp_path):
    entry = _v2_entry()
    entry.pop("oos_profit_factor")
    got = _evaluate(tmp_path, entry)
    assert (got.allowed, got.reason) == (False, "OOS_PROFIT_FACTOR_MISSING")


def test_missing_trade_count_denies(tmp_path):
    entry = _v2_entry()
    entry.pop("oos_trades")
    got = _evaluate(tmp_path, entry)
    assert (got.allowed, got.reason) == (False, "OOS_SAMPLE_MISSING")


@pytest.mark.parametrize("bad", ["1.42", True, [], {}])
def test_non_numeric_profit_factor_is_malformed(tmp_path, bad):
    got = _evaluate(tmp_path, _v2_entry(oos_profit_factor=bad))
    assert (got.allowed, got.reason) == (False, "EVIDENCE_MALFORMED")


def test_non_finite_profit_factor_denies(tmp_path):
    got = _evaluate(tmp_path, _v2_entry(oos_profit_factor=float("nan")))
    assert (got.allowed, got.reason) == (False, "OOS_PROFIT_FACTOR_NOT_FINITE")


def test_fractional_trade_count_is_malformed(tmp_path):
    got = _evaluate(tmp_path, _v2_entry(oos_trades=250.5))
    assert (got.allowed, got.reason) == (False, "EVIDENCE_MALFORMED")


def test_implausible_sample_denies(tmp_path):
    got = _evaluate(tmp_path, _v2_entry(oos_trades=MAX_PLAUSIBLE_OOS_TRADES + 1))
    assert (got.allowed, got.reason) == (False, "OOS_SAMPLE_IMPLAUSIBLE")


def test_small_sample_denies(tmp_path):
    got = _evaluate(tmp_path, _v2_entry(oos_trades=MIN_OOS_TRADES - 1))
    assert (got.allowed, got.reason) == (False, "OOS_SAMPLE_TOO_SMALL")


def test_missing_basis_denies(tmp_path):
    entry = _v2_entry()
    entry.pop("oos_profit_factor_basis")
    got = _evaluate(tmp_path, entry)
    assert (got.allowed, got.reason) == (False, "OOS_BASIS_MISSING")


def test_gross_basis_denies(tmp_path):
    got = _evaluate(tmp_path, _v2_entry(oos_profit_factor_basis="gross"))
    assert (got.allowed, got.reason) == (False, "OOS_BASIS_NOT_NET")


def test_profit_factor_below_threshold_denies(tmp_path):
    got = _evaluate(tmp_path, _v2_entry(oos_profit_factor=MIN_OOS_PROFIT_FACTOR - 0.01))
    assert (got.allowed, got.reason) == (False, "OOS_PROFIT_FACTOR_BELOW_THRESHOLD")


def test_v1_shaped_entry_that_would_pass_v1_is_refused(tmp_path):
    v1 = {
        "oos_profit_factor": 1.75,
        "oos_trades": 900,
        "oos_profit_factor_basis": "net",
    }
    got = _evaluate(tmp_path, v1)
    assert (got.allowed, got.reason) == (False, "EVIDENCE_SCHEMA_V2_REQUIRED")


def test_refit_per_fold_must_be_true_not_truthy(tmp_path):
    got = _evaluate(tmp_path, _v2_entry(wf_refit_per_fold=1))
    assert (got.allowed, got.reason) == (False, "WF_REFIT_PER_FOLD_REQUIRED")


@pytest.mark.parametrize(
    "field",
    ["wf_warmup_bars", "wf_purge_bars", "wf_embargo_bars"],
)
def test_missing_split_fields_deny(tmp_path, field):
    entry = _v2_entry()
    entry.pop(field)
    got = _evaluate(tmp_path, entry)
    assert (got.allowed, got.reason) == (False, "WF_SPLIT_FIELDS_REQUIRED")


def test_non_finite_split_field_denies_without_crashing(tmp_path):
    got = _evaluate(tmp_path, _v2_entry(wf_purge_bars=float("nan")))
    assert (got.allowed, got.reason) == (False, "WF_SPLIT_FIELDS_REQUIRED")


@pytest.mark.parametrize(
    "overrides",
    [
        {"wf_warmup_bars": 0, "wf_purge_bars": 0, "wf_embargo_bars": 0},
        {"wf_warmup_bars": 50, "wf_purge_bars": 49},
        {"wf_warmup_bars": 50, "wf_embargo_bars": 49},
    ],
)
def test_insufficient_purge_or_embargo_denies(tmp_path, overrides):
    got = _evaluate(tmp_path, _v2_entry(**overrides))
    assert (got.allowed, got.reason) == (
        False,
        "WF_PURGE_EMBARGO_INSUFFICIENT",
    )


def test_missing_gross_factor_denies(tmp_path):
    entry = _v2_entry()
    entry.pop("oos_profit_factor_gross")
    got = _evaluate(tmp_path, entry)
    assert (got.allowed, got.reason) == (False, "GROSS_NET_BOTH_REQUIRED")


def test_missing_dsr_denies(tmp_path):
    entry = _v2_entry()
    entry.pop("deflated_sharpe_ratio")
    got = _evaluate(tmp_path, entry)
    assert (got.allowed, got.reason) == (False, "DSR_REQUIRED")


def test_non_positive_dsr_denies(tmp_path):
    got = _evaluate(tmp_path, _v2_entry(deflated_sharpe_ratio=0.0))
    assert (got.allowed, got.reason) == (False, "DSR_NOT_POSITIVE")


def test_missing_pbo_denies(tmp_path):
    entry = _v2_entry()
    entry.pop("pbo")
    got = _evaluate(tmp_path, entry)
    assert (got.allowed, got.reason) == (False, "PBO_REQUIRED")


def test_pbo_above_ceiling_denies(tmp_path):
    got = _evaluate(tmp_path, _v2_entry(pbo=MAX_PBO + 0.01))
    assert (got.allowed, got.reason) == (False, "PBO_TOO_HIGH")


def test_missing_trade_hash_denies(tmp_path):
    entry = _v2_entry()
    entry.pop("trade_list_sha256")
    got = _evaluate(tmp_path, entry)
    assert (got.allowed, got.reason) == (False, "TRADE_LIST_HASH_REQUIRED")


@pytest.mark.parametrize(
    "bad_hash",
    ["abc123", "A" * 64, "g" * 64, 12345],
)
def test_malformed_trade_hash_denies(tmp_path, bad_hash):
    got = _evaluate(tmp_path, _v2_entry(trade_list_sha256=bad_hash))
    assert (got.allowed, got.reason) == (False, "TRADE_LIST_HASH_MALFORMED")


def test_missing_measurement_timestamp_denies(tmp_path):
    entry = _v2_entry()
    entry.pop("measured_at")
    got = _evaluate(tmp_path, entry)
    assert (got.allowed, got.reason) == (False, "EVIDENCE_TIMESTAMP_REQUIRED")


def test_malformed_measurement_timestamp_denies(tmp_path):
    got = _evaluate(tmp_path, _v2_entry(measured_at="last tuesday"))
    assert (got.allowed, got.reason) == (False, "EVIDENCE_TIMESTAMP_MALFORMED")


def test_stale_evidence_denies(tmp_path):
    stale = "2020-01-01T00:00:00+00:00"
    got = _evaluate(tmp_path, _v2_entry(measured_at=stale))
    assert (got.allowed, got.reason) == (False, "EVIDENCE_STALE")
    assert MAX_EVIDENCE_AGE_DAYS == 90


def test_complete_fresh_v2_entry_is_admitted(tmp_path):
    got = _evaluate(
        tmp_path,
        _v2_entry(
            oos_profit_factor=MIN_OOS_PROFIT_FACTOR,
            oos_trades=MIN_OOS_TRADES,
            pbo=MAX_PBO,
        ),
    )
    assert got.allowed is True
    assert got.reason == "OOS_VALIDATED"
    assert got.strategy == "ensemble"
    assert got.oos_profit_factor == MIN_OOS_PROFIT_FACTOR
    assert got.oos_trades == MIN_OOS_TRADES
