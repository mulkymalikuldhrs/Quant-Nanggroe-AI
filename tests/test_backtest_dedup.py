"""Canonical trade-list hashing used by the promote writer's dedup check.

The hash must be order-insensitive (same set of trades, any read order) and
change on any trade mutation. A second, subtly different hash definition would
make two identical lists compare unequal, silently disabling dedup.
"""
from __future__ import annotations

import hashlib
import json

import pytest

from quant_nanggroe.engine.risk.trading_permission import trade_list_sha256

TRADES = [{"id": 1, "pnl": 2.5}, {"id": 2, "pnl": -1.0}]


def test_known_fixture_hash_is_stable():
    # Recomputed independently from the documented canonicalisation: sorted
    # per-row JSON with sorted keys, then a JSON array of those rows.
    rows = sorted(
        json.dumps(t, sort_keys=True, separators=(",", ":")) for t in TRADES
    )
    expected = hashlib.sha256(
        json.dumps(rows, separators=(",", ":")).encode("utf-8")
    ).hexdigest()
    assert trade_list_sha256(TRADES) == expected
    assert trade_list_sha256(TRADES) == (
        "0091edfbd98d1a191c992784b97536d577e3b011b40f8734530748210288871d"
    )


def test_order_does_not_change_hash():
    assert trade_list_sha256(TRADES) == trade_list_sha256(list(reversed(TRADES)))


def test_any_trade_mutation_changes_hash():
    mutated = [dict(TRADES[0]), dict(TRADES[1])]
    mutated[1]["pnl"] = -1.01
    assert trade_list_sha256(mutated) != trade_list_sha256(TRADES)


def test_duplicate_row_changes_hash():
    assert trade_list_sha256(TRADES + [TRADES[0]]) != trade_list_sha256(TRADES)


def test_hash_is_lowercase_sha256():
    digest = trade_list_sha256(TRADES)
    assert len(digest) == 64
    assert digest == digest.lower()
    assert all(c in "0123456789abcdef" for c in digest)


def test_empty_list_has_a_defined_hash():
    assert trade_list_sha256([]) == hashlib.sha256(b"[]").hexdigest()


def test_non_list_input_is_rejected():
    with pytest.raises(TypeError):
        trade_list_sha256({"id": 1})
