#!/usr/bin/env python3
"""QNA journal DB analysis: attribution gap, per-strategy metrics, data integrity.

Opened a hardcoded, machine-specific absolute mount path, and reported
aggregates over `pnl` with no
distinction between a measured 0.0 and an exit the broker never reported.
Both are now resolved from the canonical `JOURNAL_DB` handle, and every
aggregate is computed over MEASURED exits only with the unresolved count
reported alongside it.
"""
import os
import sqlite3
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from quant_nanggroe.engine.journal_sync import JOURNAL_DB  # noqa: E402

DB = str(JOURNAL_DB)
print("DB path:", DB, "exists:", os.path.exists(DB),
      "size:", os.path.getsize(DB) if os.path.exists(DB) else "n/a")
if not os.path.exists(DB):
    # A missing journal is a missing journal. Refusing to print a zero-result
    # is the whole point: "0 rows" and "no rows" are different facts.
    raise SystemExit("canonical journal missing - no statistics reported")

conn = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
conn.row_factory = sqlite3.Row
cur = conn.cursor()


def scalar(sql, params=()):
    return cur.execute(sql, params).fetchone()[0]


# Column inventory
trade_cols = [r[1] for r in cur.execute("PRAGMA table_info(trades)")]
sc_cols = [r[1] for r in cur.execute("PRAGMA table_info(signal_context)")]
print("\nTrades columns:", trade_cols)
print("Signal_context columns:", sc_cols)

# Row counts
for t in ["trades", "signal_context", "_sync_meta"]:
    print(f"\n{t} rows:", scalar(f"SELECT COUNT(*) FROM {t}"))

# 1) DATA INTEGRITY: measured 0.0 vs never-measured are different states.
print("\n=== OUTCOME BUCKETS ===")
for outcome, n, nulls in cur.execute(
    "SELECT COALESCE(outcome,'(null)'), COUNT(*), SUM(pnl IS NULL) "
    "FROM trades GROUP BY outcome ORDER BY COUNT(*) DESC"
):
    print(f"  {outcome!r}: {n} rows, {nulls or 0} with NULL pnl")

measured_n = scalar("SELECT COUNT(*) FROM trades WHERE pnl IS NOT NULL")
unresolved_n = scalar(
    "SELECT COUNT(*) FROM trades WHERE pnl IS NULL "
    "AND COALESCE(outcome,'') != 'open'")
print(f"\nmeasured exits: {measured_n}")
print(f"unresolved exits (excluded from every aggregate): {unresolved_n}")

# 2) Closed trades & strategy attribution gap
print("\n=== STRATEGY ATTRIBUTION GAP ===")
closed_total = scalar("SELECT COUNT(*) FROM trades WHERE close_time IS NOT NULL")
unknown_closed = scalar(
    "SELECT COUNT(*) FROM trades WHERE close_time IS NOT NULL"
    " AND (strategy IS NULL OR strategy = '' OR LOWER(strategy) = 'unknown')")
print(f"Closed trades total: {closed_total}")
print(f"Closed trades with strategy NULL/empty/unknown: {unknown_closed} "
      f"({unknown_closed / closed_total * 100:.1f}%)")

print("\nTop strategy values (closed):")
for r in cur.execute(
    "SELECT strategy, COUNT(*) c FROM trades WHERE close_time IS NOT NULL"
    " GROUP BY strategy ORDER BY c DESC LIMIT 20"
):
    print(f"  {str(r['strategy'])!r}: {r['c']}")

# 3) Per-strategy P&L over MEASURED exits only. A 0.0 that was never observed
# is excluded and counted, not averaged in.
print("\n=== PER-STRATEGY P&L (measured exits only) ===")
print(f"{'strategy':<14}{'n':>6}{'unres':>7}{'net pnl':>12}{'win%':>8}"
      f"{'profit_factor':>15}")
for r in cur.execute(
    "SELECT COALESCE(strategy,'(null)') s,"
    "  SUM(pnl IS NOT NULL) n,"
    "  SUM(pnl IS NULL) unres,"
    "  ROUND(COALESCE(SUM(pnl),0.0),2) net,"
    "  SUM(pnl > 0) w,"
    "  SUM(CASE WHEN pnl > 0 THEN pnl ELSE 0 END) gp,"
    "  SUM(CASE WHEN pnl < 0 THEN -pnl ELSE 0 END) gl "
    "FROM trades GROUP BY COALESCE(strategy,'(null)') ORDER BY 3 DESC"
):
    n, w, gp, gl = r["n"], r["w"], r["gp"] or 0.0, r["gl"] or 0.0
    pf = f"{gp / gl:.3f}" if gl > 0 else "n/a"
    wr = f"{w / n * 100:.1f}%" if n else "n/a"
    print(f"{r['s']:<14}{n:>6}{r['unres'] or 0:>7}{r['net']:>12.2f}"
          f"{wr:>8}{pf:>15}")

# 4) signal_context linkage
print("\n=== signal_context linkage ===")
link_cols = [c for c in sc_cols
             if c in ("ticket", "strategy", "strategy_name", "signal",
                      "comment", "hypothesis")]
print("Candidate link columns:", link_cols)

conn.close()