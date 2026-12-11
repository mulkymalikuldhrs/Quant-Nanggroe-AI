"""Negative controls for stop-loss deletion on the broker modify route.

MT5 reports "no stop" as ``0.0``. A stop that moves from a live level to
``0.0`` is a deletion — the maximal widen — and must classify as
risk-increasing so the live-exposure gate cannot be skipped.
"""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from quant_nanggroe.api.routes.brokers import (
    _is_risk_increasing_stop_modification,
)


@pytest.mark.parametrize(
    ("side", "current"),
    [("buy", 1.05), ("sell", 1.20)],
)
def test_zero_stop_on_a_protected_position_is_risk_increasing(side, current):
    position = SimpleNamespace(side=side, stop_loss=current)
    assert _is_risk_increasing_stop_modification(position, 0.0) is True


@pytest.mark.parametrize(
    ("side", "current", "new_stop", "expected"),
    [
        # Adding protection where none exists reduces risk.
        ("buy", 0.0, 1.00, False),
        ("sell", 0.0, 1.30, False),
        # Long: lower stop widens, higher tightens.
        ("buy", 1.05, 1.00, True),
        ("buy", 1.05, 1.10, False),
        # Short: higher stop widens, lower tightens.
        ("sell", 1.20, 1.25, True),
        ("sell", 1.20, 1.15, False),
    ],
)
def test_stop_direction_classification(side, current, new_stop, expected):
    position = SimpleNamespace(side=side, stop_loss=current)
    assert _is_risk_increasing_stop_modification(position, new_stop) is expected
