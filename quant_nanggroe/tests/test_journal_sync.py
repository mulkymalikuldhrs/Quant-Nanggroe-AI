"""Tests for journal_sync module."""
import os
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import tempfile

from quant_nanggroe.engine.journal_sync import _ensure_schema, _get_db, get_journal_stats


class TestJournalSync:
    def test_journal_stats_no_db(self, tmp_path):
        """Test journal stats when database doesn't exist."""
        # Create a temporary database path
        db_path = tmp_path / "test_journal.db"

        # get_journal_stats() is a READER: it resolves through `_read_db()`, not
        # `_get_db()`. Patching the write helper here proved nothing — the test
        # passed only because the real journal happened to be absent.
        import quant_nanggroe.engine.journal_sync as js
        original_read_db = js._read_db
        js._read_db = lambda: db_path

        try:
            stats = get_journal_stats()
            # When DB doesn't exist, returns {"exists": False}
            assert stats["exists"] == False
        finally:
            js._read_db = original_read_db

    def test_ensure_schema_creates_tables(self, tmp_path):
        """Test schema creation."""
        db_path = tmp_path / "test_schema.db"
        
        import quant_nanggroe.engine.journal_sync as js
        original_get_db = js._get_db
        js._get_db = lambda: db_path
        
        try:
            _ensure_schema(db_path)
            
            import sqlite3
            con = sqlite3.connect(str(db_path))
            cursor = con.cursor()
            
            # Check tables exist
            cursor.execute("SELECT name FROM sqlite_master WHERE type='table'")
            tables = [row[0] for row in cursor.fetchall()]
            
            assert "trades" in tables
            assert "signal_context" in tables
            assert "_sync_meta" in tables
            
            # Check indexes exist
            cursor.execute("SELECT name FROM sqlite_master WHERE type='index'")
            indexes = [row[0] for row in cursor.fetchall()]
            
            assert "idx_trades_ticket" in indexes
            assert "idx_trades_symbol" in indexes
            assert "idx_trades_strategy" in indexes
            assert "idx_sigctx_symbol" in indexes
            
            con.close()
        finally:
            js._get_db = original_get_db


if __name__ == "__main__":
    pytest.main([__file__, "-v"])