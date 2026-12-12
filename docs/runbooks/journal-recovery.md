# JOURNAL RECOVERY RUNBOOK

## Symptom
- Journal DB missing, corrupted, or out of sync with MT5.
- `get_journal_stats()` returns 0 trades while MT5 has history.
- Unresolved exits accumulate (`pnl IS NULL`, `exit_price IS NULL`).
- Backfill needed after a fresh deploy or database migration.

## Canonical path

The journal lives at:

```text
quant_nanggroe/data/qna_trade_journal.db
```

`quant_nanggroe.engine.journal_sync.JOURNAL_DB` is the single owner of this
path. Do **not** use `data/qna_trade_journal.db`; the repo-root copy is stale
and reads as zero rows.

## Checks (exact commands)

```bash
# 1. Resolve and inspect the canonical journal
python - <<'PY'
import sqlite3
from pathlib import Path
from quant_nanggroe.engine.journal_sync import JOURNAL_DB

path = Path(JOURNAL_DB)
print("journal:", path.resolve())
print("exists:", path.exists())
if path.exists():
    con = sqlite3.connect(str(path))
    print("tables:", [r[0] for r in con.execute(
        "SELECT name FROM sqlite_master WHERE type='table'")])
    print("trades:", con.execute("SELECT COUNT(*) FROM trades").fetchone()[0])
    print("unresolved:", con.execute(
        "SELECT COUNT(*) FROM trades WHERE pnl IS NULL OR exit_price IS NULL"
    ).fetchone()[0])
    con.close()
PY

# 2. Verify the configured MT5 connector can be read before syncing
python - <<'PY'
from quant_nanggroe.engine.journal_sync import get_journal_stats

print("journal stats:", get_journal_stats())
# MT5 availability is environment-specific. If the connector is absent,
# sync/backfill will fail closed instead of fabricating rows.
PY
```

An unreadable or absent journal is **UNKNOWN**, not "zero trades".

## Decision matrix

| Situation | Action |
|-----------|--------|
| DB missing / 0 rows, MT5 has history | Full backfill (90 days). |
| DB exists, unresolved exits high | Incremental sync, then migrate unresolved exits. |
| DB corrupted (SQLite error) | Preserve the file, restore a verified backup, or rebuild from MT5. |
| Schema mismatch | Re-run the schema initializer in `journal_sync`; do not delete the journal. |

## Recovery commands

### Full backfill (fresh DB or major gap)

```bash
python scripts/backfill_journal.py
# Prints before/after stats, synced/inserted/updated counts, and warnings.
# Verify total trades and unresolved count against the MT5 deal history.
```

### Incremental sync (routine catch-up)

```bash
python - <<'PY'
from quant_nanggroe.engine.journal_sync import get_journal_stats, sync_mt5_deals

print("before:", get_journal_stats())
result = sync_mt5_deals(backfill_days=7)
print("sync:", result)
print("after:", get_journal_stats())
PY
```

### Migrate unresolved exits (after a sync gap)

```bash
python - <<'PY'
import sqlite3
from quant_nanggroe.engine.journal_sync import (
    _get_db,
    migrate_unresolved_exits,
)

con = sqlite3.connect(str(_get_db()))
try:
    print("migrated:", migrate_unresolved_exits(con))
finally:
    con.close()
PY
```

### Schema initialization

`journal_sync` creates the `trades` schema with `CREATE TABLE IF NOT EXISTS`.
There is no Alembic migration tree for this database in the current checkout;
do not run `alembic upgrade head` against it.

## Rollback

Back up before any recovery write. Never delete the only journal copy.

```bash
python - <<'PY'
import shutil
from datetime import datetime, timezone
from pathlib import Path
from quant_nanggroe.engine.journal_sync import JOURNAL_DB

src = Path(JOURNAL_DB)
dst = src.with_name(
    src.name + ".backup-" + datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
)
shutil.copy2(src, dst)
print("backup:", dst.resolve())
PY
```

If a backfill produced wrong data, stop the writer, restore the verified backup,
and reconcile against MT5. MT5 is the source of truth for deals; the journal is
a derived record and must not be hand-edited to match a desired P&L.

## Verification post-recovery

```bash
python - <<'PY'
from quant_nanggroe.engine.journal_sync import (
    get_journal_stats,
    journal_row_count,
)

stats = get_journal_stats()
print("total_trades:", stats.get("total_trades"))
print("net_pnl:", stats.get("net_pnl"))
print("win_rate:", stats.get("win_rate"))
print("unknown_attribution:", stats.get("unknown_attribution"))
print("row_count:", journal_row_count())
PY
```

Accept only when:

- the row count and trade count are internally consistent;
- unresolved exits are reported as unresolved, not as zero P&L;
- strategy attribution is either known or explicitly unknown;
- any MT5 comparison is stated as approximate where the broker history is
  incomplete.
