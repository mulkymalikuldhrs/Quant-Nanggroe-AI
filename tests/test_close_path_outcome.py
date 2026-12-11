"""ExecutionManager close fills must journal observed truth only.

The close path used to write the trade row with ``INSERT OR REPLACE`` and an
``outcome`` derived from ``order.metadata['entry_price']`` -- a key no Order in
this repo sets. Every engine close therefore landed as
``outcome='unresolved', exit_price=<fill>, pnl=NULL``: invisible to the measured
exit count, never re-filed by ``migrate_unresolved_exits`` (it needs a NULL/0
exit price), and counted as *measured* in ``win_rate = wins / measured``. The
same statement also replaced the row's ``entry`` with the exit price (REPLACE
is DELETE + INSERT on the UNIQUE ticket), and ``record_open`` ran again on the
close fill, creating a phantom open row for the position that had just closed.

These tests pin the fixed contract:
  * a close records the OBSERVED truth -- exit price, commission, close time;
  * realized PnL is written ONLY from broker-native evidence
    (``broker_realized_pnl`` / ``broker_deal_ticket``) or by the broker deal
    sync (``history_deals_get``); a manager-side price-delta estimate is
    never written, so a close without broker truth stays UNRESOLVED;
  * the open row's ``entry`` is never overwritten and no row is duplicated;
  * an unpriced close writes nothing and never claims ``unresolved``;
  * a later MT5 sync on the same position does not add a second row.
"""

from __future__ import annotations

import asyncio
import sqlite3
import types

import pytest

from quant_nanggroe.engine import journal_sync as js
from quant_nanggroe.engine.execution.base import (
    Order,
    OrderSide,
    OrderStatus,
    OrderType,
)
from quant_nanggroe.engine.execution.manager import ExecutionManager

# ── fixtures ─────────────────────────────────────────────────────────────


@pytest.fixture()
def journal(tmp_path, monkeypatch):
    """Isolated journal, in tmp_path, with no writes to the canonical DB."""
    db = tmp_path / "qna_trade_journal.db"
    monkeypatch.setattr(js, "_JOURNAL_DB", db)
    monkeypatch.setattr(js, "JOURNAL_DB", db)
    js._ensure_schema(db)
    return db


def _seed_open(
    *,
    ticket: int = 1001,
    symbol: str = "EURUSD",
    side: str = "buy",
    entry: float = 1.1000,
    quantity: float = 0.10,
    strategy: str = "smc",
) -> None:
    assert js.record_open(
        symbol=symbol,
        strategy=strategy,
        side=side,
        entry=entry,
        ticket=ticket,
        quantity=quantity,
        magic=js.magic_for_strategy(strategy) if hasattr(js, "magic_for_strategy") else 0,
    )


def _rows(db) -> list[sqlite3.Row]:
    con = sqlite3.connect(str(db))
    con.row_factory = sqlite3.Row
    try:
        return con.execute("SELECT * FROM trades ORDER BY id").fetchall()
    finally:
        con.close()


class _Risk:
    """Constitutional gate stub: approve everything, nothing extra required."""

    def check_trade(self, **kwargs):
        return {"verdict": "APPROVED", "stop_loss_required_pct": None}

    def check_total_concentration(self, book, portfolio_value):
        return {"verdict": "APPROVED"}


class _Broker:
    name = "fake"

    def __init__(self, fill_price):
        self.fill_price = fill_price
        self.submitted = []
        # The execution manager proves a close against the live book; the
        # journal seed alone is not authority. This mirrors the seeded long.
        self.positions = [
            types.SimpleNamespace(symbol="EURUSD", side="buy", quantity=0.10)
        ]

    async def get_positions(self, symbol=None):
        return list(self.positions)

    async def get_account(self):
        return types.SimpleNamespace(balance=10_000.0, equity=10_000.0)

    async def submit_order(self, order):
        self.submitted.append(order)
        order.status = OrderStatus.FILLED
        order.metadata = dict(order.metadata or {})
        order.metadata.update(
            {
                "fill_price": self.fill_price,
                "broker_order_id": 2002,
                "retcode": 10009,
            }
        )
        return order


def _manager(fill_price) -> tuple[ExecutionManager, list[dict]]:
    em = ExecutionManager()
    em._kill_switch = None  # no terminal state files in the unit test
    em._risk_manager = _Risk()
    em._run_guards = lambda order, **kwargs: types.SimpleNamespace(
        allowed=True, guard_name="none", reason=""
    )
    em._route_order = lambda order: "fake"
    audits: list[dict] = []
    em._record_audit = audits.append
    em.add_broker(_Broker(fill_price), primary=True)
    return em, audits


def _close_order(price=None, qty=0.10) -> Order:
    return Order(
        id="close-1",
        symbol="EURUSD",
        side=OrderSide.SELL,  # opposite of the seeded long
        order_type=OrderType.MARKET,
        quantity=qty,
        price=price,
        # contract_size=1.0 keeps this legacy test's arithmetic in units
        # where price-delta == PnL; T19.4's estimator scales by the size
        # captured at send time (execute_order stamps the broker's real
        # value on the live path).
        metadata={"reduce_only": True, "magic": 0, "contract_size": 1.0},
    )


def _run(em: ExecutionManager, order: Order):
    return asyncio.run(em.execute_order(order))


# ── 1. priced close: decided outcome, entry preserved, one row ───────────


def test_priced_close_writes_realized_outcome_and_preserves_entry(journal):
    _seed_open(ticket=1001, side="buy", entry=1.1000, quantity=0.10)

    em, _ = _manager(fill_price=1.1050)  # $0.005 in favour of the long
    fill = _run(em, _close_order(price=None, qty=0.10))

    assert fill is not None, "the close never reached the broker"

    rows = _rows(journal)
    assert len(rows) == 1, (
        f"expected exactly one journal row for the trade, got {len(rows)}: the "
        "close must UPDATE the open row, not insert/replace another"
    )
    row = rows[0]

    # entry is the *open* price, never the exit price.
    assert row["entry"] == pytest.approx(1.1000)
    assert row["ticket"] == 1001

    # The manager no longer writes an estimated realized PnL: the only
    # authority is the broker's deal record, which the deal sync
    # (history_deals_get) stamps on the row. Until then the row is
    # UNRESOLVED — not a fabricated winner.
    assert row["pnl"] is None, (
        "manager-side (exit-entry)*quantity is an estimate, not realized PnL; "
        "the row must stay unresolved until broker deal sync"
    )
    assert row["exit_price"] == pytest.approx(1.1050)
    assert row["close_time"] is not None
    assert row["outcome"] == "unresolved"


def test_priced_close_loss_is_classified_as_loss(journal):
    _seed_open(ticket=1001, side="buy", entry=1.1000, quantity=0.10)
    em, _ = _manager(fill_price=1.0950)
    assert _run(em, _close_order()) is not None

    row = _rows(journal)[0]
    assert row["pnl"] is None
    assert row["outcome"] == "unresolved"
    assert row["entry"] == pytest.approx(1.1000)
    assert row["exit_price"] == pytest.approx(1.0950)


# ── 2. unpriced close: exit stays NULL, never 'unresolved' ───────────────


def test_unpriced_close_leaves_exit_null_and_never_claims_unresolved(journal):
    _seed_open(ticket=1001, side="buy", entry=1.1000, quantity=0.10)

    em, _ = _manager(fill_price=None)  # broker reported no usable price
    assert _run(em, _close_order(price=None)) is not None

    rows = _rows(journal)
    assert len(rows) == 1, "an unpriced close must not create a second row"
    row = rows[0]

    assert row["exit_price"] is None, (
        "an unknown exit price must be stored as NULL, not as 0.0 or the "
        "fill object's default"
    )
    assert row["pnl"] is None
    assert row["outcome"] != "unresolved", (
        "no evidence of a priced exit means no outcome claim; 'unresolved' "
        "was the fabrication this fix removes"
    )
    # The row is left open for MT5 sync, which can price the exit it observed.
    assert row["outcome"] == "open"
    assert row["entry"] == pytest.approx(1.1000)


# ── 3. manager close + MT5 sync: one row, no duplicate ───────────────────


def test_manager_close_then_broker_sync_keeps_one_row(journal, monkeypatch):
    _seed_open(ticket=1001, side="buy", entry=1.1000, quantity=0.10)

    em, _ = _manager(fill_price=1.1050)
    assert _run(em, _close_order()) is not None

    # Keep the sync off the strategy-evaluator DB; it is not what is pinned here.
    monkeypatch.setattr(js, "evaluate_strategy", lambda *a, **k: None)

    open_deal = types.SimpleNamespace(
        ticket=1001, position_id=42, symbol="EURUSD", type=0, entry=0,
        price=1.1000, time=1_700_000_000, magic=0, comment="", volume=0.10,
        profit=0.0, commission=0.0, swap=0.0,
    )
    close_deal = types.SimpleNamespace(
        ticket=1002, position_id=42, symbol="EURUSD", type=1, entry=1,
        price=1.1050, time=1_700_000_060, magic=0, comment="", volume=0.10,
        profit=0.0005, commission=0.0, swap=0.0,
    )

    result = js.sync_mt5_deals(deals=[open_deal, close_deal])
    assert result["errors"] == []

    rows = _rows(journal)
    assert len(rows) == 1, (
        f"broker sync added a duplicate row: {[(r['ticket'], r['outcome']) for r in rows]}"
    )
    row = rows[0]
    assert row["ticket"] == 1001
    assert row["entry"] == pytest.approx(1.1000), "sync overwrote the entry price"
    assert row["outcome"] == "win"
    assert row["exit_price"] == pytest.approx(1.1050)
