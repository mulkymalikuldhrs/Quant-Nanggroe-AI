"""A journal row's primary key must not change when the close arrives.

`journal_sync.py` derived the row key as

    ticket = close_deal.ticket if close_deal else open_deal.ticket

so the key CHANGED when the close arrived. The `WHERE ticket=?` lookup then
missed the row written by the open deal, the code fell through to the INSERT
branch, and a second row was created for the same position. The original open
row kept `close_time = NULL` forever.

Measured against the real journal, that produced:
  * 201 groups sharing (symbol, side, entry, open_time)
  * 197 of them with the never-closed ticket strictly BELOW the closed twin,
    and ZERO exceptions in the other direction
  * 212 of the 225 never-closed rows inside such a group
  * on 2026-09-04 the close/never pattern is `NCNCNCNC...`, longest run of 1 --
    positions opened at the identical second, one closing and one not

This is not 225 individually-bad trades; it is one key-change bug producing 225
immortal rows.

The tests below drive the real sync path with fake deals, so the behaviour is
exercised rather than asserted about the source text alone.
"""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from pathlib import Path

import pytest

from quant_nanggroe.engine import journal_sync as JS


@dataclass
class FakeDeal:
    """The minimum surface `journal_sync` reads off a deal."""

    ticket: int
    position_id: int
    symbol: str = "EURUSD.vx"
    type: int = 0          # _DEAL_TYPE_BUY
    price: float = 1.1000
    time: float = 1_700_000_000.0
    entry: int = 0         # _DEAL_ENTRY_IN
    profit: float = 0.0
    commission: float = 0.0
    swap: float = 0.0
    comment: str = ""
    magic: int = 888888


@pytest.fixture()
def journal(tmp_path, monkeypatch):
    """A fresh journal, isolated from the canonical one.

    `sync_mt5_deals` resolves its path through the module-level `_get_db()`,
    so that is redirected at a tmp file. The canonical journal is never opened,
    let alone written -- the whole point of this suite is that the real
    723-row journal must not be mutated.
    """
    db = tmp_path / "journal.db"
    JS._ensure_schema(db)
    monkeypatch.setattr(JS, "_get_db", lambda: db)
    return db


def _sync(journal, deals):
    """Call the real sync entry point."""
    return JS.sync_mt5_deals(deals=deals)


def _rows(db):
    con = sqlite3.connect(db)
    con.row_factory = sqlite3.Row
    try:
        return [dict(r) for r in con.execute(
            "SELECT ticket, symbol, side, entry, open_time, close_time,"
            " exit_price, pnl, outcome FROM trades ORDER BY ticket"
        )]
    finally:
        con.close()


def test_open_then_close_produces_exactly_one_row(journal):
    """The core invariant: a position synced before and after its close is ONE
    row that becomes closed, never two rows with one orphaned."""
    open_deal = FakeDeal(ticket=1001, position_id=77, price=1.1000)

    _sync(journal, deals=[open_deal])
    after_open = _rows(journal)
    assert len(after_open) == 1, f"expected 1 row after the open, got {len(after_open)}"
    assert after_open[0]["close_time"] is None, "an unclosed position has no close_time"

    close_deal = FakeDeal(
        ticket=2002,
        position_id=77,
        price=1.1050,
        time=1_700_003_600.0,
        entry=JS._DEAL_ENTRY_OUT,
        profit=50.0,
        comment="[tp 1.10500]",
    )
    _sync(journal, deals=[open_deal, close_deal])

    rows = _rows(journal)
    assert len(rows) == 1, (
        f"expected 1 row after the close, got {len(rows)}: "
        f"{[(r['ticket'], r['close_time']) for r in rows]}"
    )
    assert rows[0]["close_time"] is not None, "the row must be closed"
    assert rows[0]["pnl"] == pytest.approx(50.0)


def test_the_open_row_is_the_one_that_survives(journal):
    """The surviving row keeps the OPEN deal's ticket. The close deal's ticket
    is a different deal, not a different trade, and must not become the key."""
    open_deal = FakeDeal(ticket=1001, position_id=77)
    close_deal = FakeDeal(
        ticket=2002, position_id=77, price=1.1050,
        time=1_700_003_600.0, entry=JS._DEAL_ENTRY_OUT, profit=50.0,
    )
    _sync(journal, deals=[open_deal])
    _sync(journal, deals=[open_deal, close_deal])

    rows = _rows(journal)
    assert [r["ticket"] for r in rows] == [1001], (
        f"the row must keep the open deal's ticket 1001, got "
        f"{[r['ticket'] for r in rows]}"
    )


def test_no_orphan_row_survives(journal):
    """Explicitly assert the absence of the immortal row.

    TWO PHASES ARE ESSENTIAL. Syncing the open and close deals in a single
    call lets the row be born already closed, so the key-change bug never has
    a chance to fire and the test passes against the defect. The real failure
    needs the open to be journalled first and the close to arrive on a LATER
    sync -- which is exactly what the observed journal shows (two rows
    sharing symbol/side/entry/open_time, the older one never closing).
    """
    open_deal = FakeDeal(ticket=1001, position_id=77)
    close_deal = FakeDeal(
        ticket=2002, position_id=77, price=1.1050,
        time=1_700_003_600.0, entry=JS._DEAL_ENTRY_OUT, profit=50.0,
    )
    _sync(journal, deals=[open_deal])
    _sync(journal, deals=[open_deal, close_deal])

    con = sqlite3.connect(journal)
    try:
        orphans = con.execute(
            "SELECT COUNT(*) FROM trades WHERE close_time IS NULL"
        ).fetchone()[0]
    finally:
        con.close()
    assert orphans == 0, (
        f"{orphans} row(s) left with close_time IS NULL -- the close matched "
        f"a different row than the open did"
    )


def test_two_positions_opened_at_the_same_instant_both_close(journal):
    """The observed data signature: positions opened at the IDENTICAL second,
    where only one of each pair closed. Two same-instant positions must both
    resolve."""
    a_open = FakeDeal(ticket=1001, position_id=77, price=1.1000)
    b_open = FakeDeal(ticket=1002, position_id=78, price=1.1000)
    _sync(journal, deals=[a_open, b_open])

    a_close = FakeDeal(
        ticket=2001, position_id=77, price=1.1050,
        time=1_700_003_600.0, entry=JS._DEAL_ENTRY_OUT, profit=50.0,
    )
    b_close = FakeDeal(
        ticket=2002, position_id=78, price=1.1050,
        time=1_700_003_600.0, entry=JS._DEAL_ENTRY_OUT, profit=-20.0,
    )
    _sync(journal, deals=[a_open, b_open, a_close, b_close])

    rows = _rows(journal)
    assert len(rows) == 2, f"expected 2 rows, got {len(rows)}"
    assert all(r["close_time"] is not None for r in rows), (
        f"one of the same-instant pair failed to close: {rows}"
    )
    assert sorted(r["pnl"] for r in rows) == pytest.approx([-20.0, 50.0])


def test_resync_is_idempotent(journal):
    """Re-syncing must converge to ONE row.

    The sync runs on a cadence against MT5 history that does not change, so a
    position is seen at open, then again at open+close, then again and again.
    Each later sync re-processes the same open deal, which is exactly where a
    changing key does damage: each pass looks up a key that no longer matches
    and inserts another row.
    """
    open_deal = FakeDeal(ticket=1001, position_id=77)
    close_deal = FakeDeal(
        ticket=2002, position_id=77, price=1.1050,
        time=1_700_003_600.0, entry=JS._DEAL_ENTRY_OUT, profit=50.0,
    )
    _sync(journal, deals=[open_deal])
    for _ in range(4):
        _sync(journal, deals=[open_deal, close_deal])
    rows = _rows(journal)
    assert len(rows) == 1, (
        f"repeated syncs produced {len(rows)} rows; the journal must converge"
    )


def test_a_deal_missing_a_ticket_does_not_abort_the_batch(journal):
    """A malformed deal must degrade, not raise.

    Keying on the open ticket means `open_deal.ticket` is now read on a path
    where it previously was not (the old expression short-circuited to the
    close deal). A bare attribute access would raise and abort the WHOLE sync,
    discarding every other deal in the batch -- a far worse failure than the
    one being fixed. The sibling reads (`magic`, `comment`) are all `getattr`
    with a default for exactly this reason.
    """
    good = FakeDeal(ticket=1001, position_id=77)
    # `delattr` after construction: a deal object genuinely lacking the field.
    malformed = FakeDeal(ticket=1002, position_id=78)
    del malformed.ticket

    _sync(journal, deals=[good, malformed])

    con = sqlite3.connect(journal)
    try:
        n = con.execute("SELECT COUNT(*) FROM trades").fetchone()[0]
    finally:
        con.close()
    assert n == 2, (
        f"expected both deals journalled, got {n} -- a malformed deal "
        f"aborting the batch loses every other position in the same sync"
    )

def test_broker_deal_truth_corrects_a_nonzero_estimate(journal):
    """A stored estimate must never outrank the broker's realized profit.

    The sync used to update only rows whose pnl was NULL or 0.0, so once an
    estimate was written the broker's deal could never correct it and no
    conflict was reported.
    """
    open_deal = FakeDeal(ticket=1001, position_id=77)
    _sync(journal, deals=[open_deal])

    con = sqlite3.connect(journal)
    try:
        con.execute(
            "UPDATE trades SET pnl=?, outcome=? WHERE ticket=?",
            (13.0, "win", 1001),
        )
        con.commit()
    finally:
        con.close()

    close_deal = FakeDeal(
        ticket=2002, position_id=77, price=1.1050,
        time=1_700_003_600.0, entry=JS._DEAL_ENTRY_OUT,
        profit=50.0, commission=-2.0, swap=-1.0,
    )
    _sync(journal, deals=[open_deal, close_deal])

    rows = _rows(journal)
    assert len(rows) == 1
    assert rows[0]["pnl"] == pytest.approx(47.0), (
        "broker profit+commission+swap must overwrite the stale estimate"
    )
    assert rows[0]["close_time"] is not None
