"""Closing orders must target a broker position ticket when it is unambiguous.

``connectors/mt5_broker.py`` forwards ``metadata['position_ticket']`` as the
MT5 request's ``position`` field. Nothing produced that key before, so a close
could only rely on the terminal's FIFO default.
"""
from __future__ import annotations

from quant_nanggroe.engine.execution.risk_reduction import reducing_position_ticket


def _pos(symbol="EURUSD", side="long", qty=1.0, ticket=11):
    return {"symbol": symbol, "type": side, "volume": qty, "ticket": ticket}


def test_unique_opposite_position_yields_its_ticket():
    assert reducing_position_ticket("sell", 1.0, "EURUSD", [_pos()]) == 11


def test_ambiguous_book_omits_the_ticket():
    book = [_pos(ticket=11), _pos(ticket=12)]

    assert reducing_position_ticket("sell", 1.0, "EURUSD", book) is None


def test_same_side_position_is_not_a_close_target():
    assert reducing_position_ticket("sell", 1.0, "EURUSD", [_pos(side="short")]) is None


def test_oversized_order_is_not_a_close_target():
    assert reducing_position_ticket("sell", 5.0, "EURUSD", [_pos(qty=1.0)]) is None


def test_symbol_suffix_and_case_do_not_hide_the_position():
    assert reducing_position_ticket("sell", 1.0, "eurusd", [_pos(symbol="EURUSD.a")]) == 11
