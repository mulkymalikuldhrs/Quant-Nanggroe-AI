"""Regression tests for five fail-opens found by adversarial fuzzing.

scripts/fuzz_trading_permission.py found these on 2026-09-28. Each one
granted trading permission from evidence that should have been rejected.

Root causes:
  - float("nan") and float("inf") are valid Python floats, and EVERY ordered
    comparison against NaN is False -- so `nan < MIN_OOS_PROFIT_FACTOR` is
    False and the threshold check passes.
  - In Python `True == 1`, so `payload.get("version") != 1` does NOT reject
    `{"version": true}`.
  - int(1e300) is a valid huge int and trivially clears the sample floor.
  - float(" 1.4 ") silently strips whitespace, so untrusted strings are
    accepted where a number is required.
"""
import json

import pytest

from quant_nanggroe.engine.risk.trading_permission import (
    evaluate_permission,
    load_permission,
)


def _perm(tmp_path, payload):
    f = tmp_path / "perm.json"
    f.write_text(json.dumps(payload), encoding="utf-8")
    return evaluate_permission(load_permission(f), "ensemble")


def _perm_raw(tmp_path, raw_text):
    """Write RAW text so bare JSON NaN/Infinity literals survive.

    Python's json module accepts `NaN` and `Infinity` as extensions and turns
    them into real floats, so these are reachable from a file on disk -- this
    is the genuine vector, not a hypothetical one.
    """
    f = tmp_path / "perm.json"
    f.write_text(raw_text, encoding="utf-8")
    return evaluate_permission(load_permission(f), "ensemble")


def test_bare_nan_literal_is_rejected(tmp_path):
    got = _perm_raw(tmp_path, '{"version": 1, "strategies": {"ensemble": '
                             '{"oos_profit_factor": NaN, "oos_trades": 500}}}')
    assert got.allowed is False
    assert got.reason == "OOS_PROFIT_FACTOR_NOT_FINITE"


def test_bare_infinity_literal_is_rejected(tmp_path):
    got = _perm_raw(tmp_path, '{"version": 1, "strategies": {"ensemble": '
                             '{"oos_profit_factor": Infinity, "oos_trades": 500}}}')
    assert got.allowed is False
    assert got.reason == "OOS_PROFIT_FACTOR_NOT_FINITE"


def test_bare_negative_infinity_literal_is_rejected(tmp_path):
    got = _perm_raw(tmp_path, '{"version": 1, "strategies": {"ensemble": '
                             '{"oos_profit_factor": -Infinity, "oos_trades": 500}}}')
    assert got.allowed is False
    assert got.reason == "OOS_PROFIT_FACTOR_NOT_FINITE"


def test_nan_sample_size_is_rejected(tmp_path):
    got = _perm_raw(tmp_path, '{"version": 1, "strategies": {"ensemble": '
                             '{"oos_profit_factor": 1.4, "oos_trades": NaN}}}')
    assert got.allowed is False
    assert got.reason == "EVIDENCE_MALFORMED"


def test_nan_as_a_string_is_rejected_as_malformed(tmp_path):
    """A quoted "nan" never becomes a float, so it fails the type check first."""
    got = _perm(tmp_path, {"version": 1, "strategies": {
        "ensemble": {"oos_profit_factor": "nan", "oos_trades": 500}}})
    assert got.allowed is False
    assert got.reason == "EVIDENCE_MALFORMED"


def test_boolean_version_is_rejected(tmp_path):
    """True == 1 in Python, so the version guard must exclude bool explicitly."""
    got = _perm(tmp_path, {"version": True, "strategies": {
        "ensemble": {"oos_profit_factor": 1.4, "oos_trades": 500}}})
    assert got.allowed is False
    assert got.reason == "EVIDENCE_FILE_INVALID"


def test_absurd_sample_size_is_rejected(tmp_path):
    got = _perm(tmp_path, {"version": 1, "strategies": {
        "ensemble": {"oos_profit_factor": 1.4, "oos_trades": 1e300}}})
    assert got.allowed is False
    assert got.reason == "OOS_SAMPLE_IMPLAUSIBLE"


def test_padded_numeric_string_is_rejected(tmp_path):
    """float(' 1.4 ') == 1.4, so untrusted strings must not be coerced."""
    got = _perm(tmp_path, {"version": 1, "strategies": {
        "ensemble": {"oos_profit_factor": " 1.4 ", "oos_trades": 500}}})
    assert got.allowed is False
    assert got.reason == "EVIDENCE_MALFORMED"


def test_infinity_as_a_string_is_rejected_as_malformed(tmp_path):
    got = _perm(tmp_path, {"version": 1, "strategies": {
        "ensemble": {"oos_profit_factor": "Infinity", "oos_trades": 500}}})
    assert got.allowed is False
    assert got.reason == "EVIDENCE_MALFORMED"


def test_numeric_string_profit_factor_is_rejected(tmp_path):
    got = _perm(tmp_path, {"version": 1, "strategies": {
        "ensemble": {"oos_profit_factor": "1.4", "oos_trades": 500}}})
    assert got.allowed is False
    assert got.reason == "EVIDENCE_MALFORMED"


def test_boolean_profit_factor_is_rejected(tmp_path):
    got = _perm(tmp_path, {"version": 1, "strategies": {
        "ensemble": {"oos_profit_factor": True, "oos_trades": 500}}})
    assert got.allowed is False


def test_genuine_numbers_still_pass(tmp_path):
    """The fix must not break the legitimate allow path."""
    got = _perm(tmp_path, {"version": 1, "strategies": {
        "ensemble": {"oos_profit_factor": 1.42, "oos_trades": 260,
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
                     "measured_at": "2026-11-14T00:00:00+00:00"}}})
    assert got.allowed is True
    assert got.reason == "OOS_VALIDATED"


def test_float_sample_size_that_is_whole_is_accepted(tmp_path):
    got = _perm(tmp_path, {"version": 1, "strategies": {
        "ensemble": {"oos_profit_factor": 1.42, "oos_trades": 260.0,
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
                     "measured_at": "2026-11-14T00:00:00+00:00"}}})
    assert got.allowed is True


def test_gross_profit_factor_filed_against_net_threshold_is_rejected(tmp_path):
    """The failure this basis gate exists to stop.

    `oos_profit_factor` was GROSS on the backtest path (portfolio.py computes
    unrealised P&L as direction*size*(price-entry) with no cost term). A gross
    1.4 clears MIN_OOS_PROFIT_FACTOR=1.30 while the net figure may sit below
    it -- so comparing gross against a net threshold launders the cost of
    trading into a permission to trade. Declaring "gross" must be refused by
    name, not quietly allowed.
    """
    got = _perm(tmp_path, {"version": 1, "strategies": {
        "ensemble": {"oos_profit_factor": 1.4, "oos_trades": 500,
                     "oos_profit_factor_basis": "gross"}}})
    assert got.allowed is False
    assert got.reason == "OOS_BASIS_NOT_NET"


def test_undeclared_profit_factor_basis_is_rejected(tmp_path):
    """An absent basis leaves the number undefined, so it cannot be priced.

    PF and sample size both clear the bar here; only the missing declaration
    stops it. Without this the gate could be deleted wholesale and every other
    test in this file would still pass, because they either declare a valid
    "net" basis or short-circuit on a malformed field long before :170.
    """
    got = _perm(tmp_path, {"version": 1, "strategies": {
        "ensemble": {"oos_profit_factor": 1.4, "oos_trades": 500}}})
    assert got.allowed is False
    assert got.reason == "OOS_BASIS_MISSING"
