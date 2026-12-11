"""The audit trail must survive the process without waiting for 100 rows.

The dashboard reads ``paper_state/audit.sqlite``. A logger that only writes
on a batch threshold can serve an empty trail for a whole session, which is
indistinguishable from "nothing happened".
"""

from __future__ import annotations

import sqlite3

from quant_nanggroe.engine.audit import AuditLogger


def _rows(db):
    con = sqlite3.connect(db)
    try:
        return con.execute(
            "SELECT layer, severity, message FROM audit_entries ORDER BY rowid"
        ).fetchall()
    finally:
        con.close()


def test_flush_pending_writes_sparse_entries_immediately(tmp_path):
    logger = AuditLogger(log_dir=str(tmp_path), flush_every=100)
    logger.log("SYSTEM", "INFO", "service started")

    # The batch threshold must not be what makes the first entry readable.
    assert not (tmp_path / "audit.sqlite").exists()
    assert logger.flush_pending() == 1
    assert _rows(tmp_path / "audit.sqlite") == [
        ("SYSTEM", "INFO", "service started")
    ]
    # Idempotent: a second flush has nothing pending.
    assert logger.flush_pending() == 0


def test_error_and_critical_are_durable_without_manual_flush(tmp_path):
    logger = AuditLogger(log_dir=str(tmp_path), flush_every=100)
    logger.log("RISK", "WARNING", "position near limit")
    assert not (tmp_path / "audit.sqlite").exists()

    logger.log("RISK", "CRITICAL", "kill switch tripped")
    rows = _rows(tmp_path / "audit.sqlite")
    assert ("RISK", "CRITICAL", "kill switch tripped") in rows
    assert ("RISK", "WARNING", "position near limit") in rows


def test_trim_does_not_stall_the_durable_sink(tmp_path):
    """After the in-memory ring trims, new rows must still reach SQLite.

    `_flushed_upto` indexes `entries`; subtracting the trimmed prefix is what
    keeps `entries[flushed:]` non-empty once the buffer is full.
    """
    logger = AuditLogger(log_dir=str(tmp_path), flush_every=100, max_entries=5)
    for i in range(10):
        logger.log("SYSTEM", "INFO", f"row-{i}")
    assert logger.flush_pending() == 5

    logger.log("RISK", "WARNING", "after-trim")
    assert logger.flush_pending() == 1
    assert ("RISK", "WARNING", "after-trim") in _rows(tmp_path / "audit.sqlite")


def test_monitor_reads_the_durable_sink_newest_first(monkeypatch, tmp_path):
    logger = AuditLogger(log_dir=str(tmp_path), flush_every=1)
    logger.log("SYSTEM", "INFO", "first")
    logger.log("RISK", "WARNING", "second")
    logger.flush_pending()

    monkeypatch.setenv("QNAI_STATE_DIR", str(tmp_path))
    from quant_nanggroe.api.routes.monitor import _audit_from_sqlite

    entries = _audit_from_sqlite(None, limit=10)
    assert [e["message"] for e in entries] == ["first", "second"]

    warnings = _audit_from_sqlite("WARNING", limit=10)
    assert [e["message"] for e in warnings] == ["second"]


def test_operator_action_reaches_shared_sink_without_batching(monkeypatch, tmp_path):
    from types import SimpleNamespace

    from quant_nanggroe.api import audit_sink

    monkeypatch.setenv("QNAI_STATE_DIR", str(tmp_path))
    app = SimpleNamespace(state=SimpleNamespace())
    audit_sink.record(
        app,
        "EXECUTION",
        "WARNING",
        "account tradable set to True",
        {"login": 1, "enabled": True},
    )

    db = tmp_path / "audit.sqlite"
    assert db.exists()
    assert _rows(db) == [("EXECUTION", "WARNING", "account tradable set to True")]
