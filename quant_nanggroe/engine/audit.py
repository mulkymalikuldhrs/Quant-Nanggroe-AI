#!/usr/bin/env python3
"""
Audit Logger (from Quant-Nanggroe-AI)
=======================================
Full traceability across all decision layers.
Layers: MARKET → SENSOR → PRESSURE → DECISION → RISK → EXECUTION → SYSTEM
"""

import json
import logging
import sqlite3
from datetime import datetime
from pathlib import Path
from typing import Dict, List

logger = logging.getLogger("HermesQuantOS.AuditLogger")


class AuditEntry:
    """Audit entry with both attribute and dict-style access."""

    def __init__(self, **kwargs):
        self.__dict__.update(kwargs)

    def __getitem__(self, key):
        return getattr(self, key)

    def __contains__(self, key):
        return key in self.__dict__

    def keys(self):
        return self.__dict__.keys()

    def __repr__(self):
        return repr(self.__dict__)


class AuditLogger:
    """
    Comprehensive audit trail across all decision layers.

    Source: Quant-Nanggroe-AI v5.1.0 Audit Logger
    Max 1000 entries per session, filterable by layer and severity.
    """

    LAYERS = ["MARKET", "SENSOR", "PRESSURE", "DECISION", "RISK", "EXECUTION", "SYSTEM"]
    SEVERITIES = ["INFO", "WARNING", "ERROR", "CRITICAL"]

    def __init__(self, max_entries: int = 1000, log_dir: str = None,
                 flush_every: int = 100, db_path: str = None):
        self.entries: List[AuditEntry] = []
        self.max_entries = max_entries
        self.log_dir = Path(log_dir) if log_dir else None
        self.counts = {layer: 0 for layer in self.LAYERS}
        self.flush_every = max(1, flush_every)
        if db_path:
            self.db_path = str(db_path)
        elif self.log_dir:
            self.db_path = str(self.log_dir / "audit.sqlite")
        else:
            self.db_path = None
        self._flushed_upto = 0

    def log(self, layer: str, severity: str, message: str, details: Dict = None):
        """Log an audit entry"""
        if layer not in self.LAYERS:
            layer = "SYSTEM"
        if severity not in self.SEVERITIES:
            severity = "INFO"

        entry = AuditEntry(
            id=len(self.entries) + 1,
            layer=layer,
            severity=severity,
            message=message,
            details=details or {},
            timestamp=datetime.now().isoformat()
        )

        self.entries.append(entry)
        self.counts[layer] = self.counts.get(layer, 0) + 1

        # Trim if over max
        if len(self.entries) > self.max_entries:
            trimmed = len(self.entries) - self.max_entries
            self.entries = self.entries[-self.max_entries:]
            # `_flushed_upto` indexes into `entries`; dropping the oldest rows
            # must shift it by the same amount or future slices stay empty and
            # the SQLite sink stalls forever at the first trim.
            self._flushed_upto = max(0, self._flushed_upto - trimmed)

        # Also log to Python logger
        log_method = getattr(logger, severity.lower(), logger.info)
        log_method(f"[{layer}] {message}")

        self._maybe_auto_flush()
        # A security-relevant event must not wait for 100 INFO rows to become
        # durable; severe events are rare enough to write one at a time.
        if severity in ("ERROR", "CRITICAL"):
            self.flush_pending()

        return entry

    def _maybe_auto_flush(self) -> None:
        """Auto-flush new entries to SQLite every flush_every entries."""
        if not self.db_path:
            return
        if (len(self.entries) - self._flushed_upto) < self.flush_every:
            return
        self.flush_pending()

    def flush_pending(self) -> int:
        """Write every not-yet-durable entry to SQLite now.

        ``flush_every`` batches normal writes, but sparse audit events can
        leave the durable sink empty for a whole session. Shutdown and any
        caller that needs an immediately readable trail call this. Returns
        the number of entries written; 0 when there is no sink or nothing new.
        """
        if not self.db_path:
            return 0
        pending = self.entries[self._flushed_upto:]
        if not pending:
            return 0
        try:
            Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)
            con = sqlite3.connect(self.db_path)
            try:
                con.execute(
                    "CREATE TABLE IF NOT EXISTS audit_entries"
                    " (id INTEGER, layer TEXT, severity TEXT,"
                    " message TEXT, details TEXT, timestamp TEXT)"
                )
                rows = [
                    (e.__dict__.get("id"), e.__dict__.get("layer"),
                     e.__dict__.get("severity"), e.__dict__.get("message"),
                     json.dumps(e.__dict__.get("details", {})),
                     e.__dict__.get("timestamp"))
                    for e in pending
                ]
                con.executemany(
                    "INSERT INTO audit_entries"
                    " (id, layer, severity, message, details, timestamp)"
                    " VALUES (?,?,?,?,?,?)", rows)
                con.commit()
                self._flushed_upto = len(self.entries)
                return len(rows)
            finally:
                con.close()
        except Exception:
            logger.exception("AuditLogger flush to SQLite failed")
            return 0

    def get_entries(self, layer: str = None, severity: str = None,
                     limit: int = 50) -> List[AuditEntry]:
        """Get filtered audit entries"""
        filtered = self.entries

        if layer:
            filtered = [e for e in filtered if e.layer == layer]
        if severity:
            filtered = [e for e in filtered if e.severity == severity]

        return filtered[-limit:]

    def get_summary(self) -> dict:
        """Get audit trail summary"""
        severity_counts = {}
        for s in self.SEVERITIES:
            severity_counts[s] = len([e for e in self.entries if e.severity == s])

        return {
            "total_entries": len(self.entries),
            "by_layer": self.counts,
            "by_severity": severity_counts,
            "recent_critical": [e for e in self.entries if e.severity == "CRITICAL"][-5:],
            "timestamp": datetime.now().isoformat()
        }

    def flush(self) -> str:
        """Flush audit trail to disk. Alias for save_to_file() for compatibility."""
        return self.save_to_file()

    def save_to_file(self, filepath: str = None) -> str:
        """Save audit trail to JSON file."""
        if filepath is None:
            if self.log_dir:
                self.log_dir.mkdir(parents=True, exist_ok=True)
                filepath = str(self.log_dir / f"audit_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json")
            else:
                filepath = "audit_trail.json"

        with open(filepath, 'w') as f:
            json.dump({
                "summary": self.get_summary(),
                "entries": [dict(e.__dict__) for e in self.entries]
            }, f, indent=2)

        return filepath
