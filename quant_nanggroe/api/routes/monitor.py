"""Monitor & Risk API routes — reads live-run disk artifacts."""

from __future__ import annotations

import csv
import json
import logging
import os
import re
from datetime import date, datetime, timedelta
from io import StringIO
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Query, Request

from quant_nanggroe.engine.monitoring import trade_monitor as tm
from quant_nanggroe.utils.process import pid_is_running

logger = logging.getLogger(__name__)
router = APIRouter()


def _state_dir() -> Path:
    """Where the daemon actually writes state.

    This used to read QNAI_STATE_DIR defaulting to the POSIX path
    "/root/qna-state". That variable is set nowhere in the repo, and on a
    Windows host the path resolves to a directory that does not exist, so
    every read below returned {} and the dashboard rendered a healthy
    zero-drawdown, kill-switch-off risk picture that was never measured.
    """
    override = os.environ.get("QNAI_STATE_DIR")
    if override:
        return Path(override)
    from quant_nanggroe.engine.state_writer import DEFAULT_STATE_DIR
    return DEFAULT_STATE_DIR


def _read_json(name: str) -> dict[str, Any]:
    p = _state_dir() / name
    if not p.exists():
        return {}
    try:
        return json.loads(p.read_text())
    except Exception as exc:
        logger.warning("read_json_failed name=%s error=%s", name, exc)
        return {}


def _read_csv(name: str) -> list[dict[str, Any]]:
    p = _state_dir() / name
    if not p.exists():
        return []
    try:
        text = p.read_text()
        reader = csv.DictReader(StringIO(text))
        return list(reader)
    except Exception as exc:
        logger.warning("read_csv_failed name=%s error=%s", name, exc)
        return []


def _read_jsonl_last(name: str) -> dict[str, Any] | None:
    p = _state_dir() / name
    if not p.exists():
        return None
    try:
        text = p.read_text().strip()
        if not text:
            return None
        last_line = text.splitlines()[-1]
        return json.loads(last_line)
    except Exception as exc:
        logger.warning("read_jsonl_last_failed name=%s error=%s", name, exc)
        return None


def _audit_entries_from(path: Path) -> list[dict[str, Any]]:
    """Read one audit file in either shape this repo writes.

    ``AuditLogger.save_to_file`` writes ``{"summary": ..., "entries": [...]}``;
    older/other producers wrote a bare list or a single object. Both are read,
    and an unreadable file is reported rather than treated as no audit trail.
    """
    try:
        data = json.loads(path.read_text())
    except Exception as exc:
        logger.warning("read_audit_failed name=%s error=%s", path.name, exc)
        return []
    if isinstance(data, dict):
        entries = data.get("entries")
        if isinstance(entries, list):
            return [e for e in entries if isinstance(e, dict)]
        return [data]
    if isinstance(data, list):
        return [e for e in data if isinstance(e, dict)]
    return []


def _audit_from_sqlite(severity: str | None, limit: int) -> list[dict[str, Any]]:
    """Read the durable sink ``AuditLogger`` auto-flushes to.

    ``audit.sqlite`` lives beside the JSON files when the logger was built
    with ``log_dir``. Returns an empty list when there is no database, which
    is a real "no durable entries" state, not an error.
    """
    import sqlite3

    db = _state_dir() / "audit.sqlite"
    if not db.exists():
        return []
    try:
        con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
        try:
            sql = (
                "SELECT layer, severity, message, details, timestamp"
                " FROM audit_entries"
            )
            args: list[Any] = []
            if severity:
                sql += " WHERE severity = ?"
                args.append(severity.upper())
            sql += " ORDER BY rowid DESC LIMIT ?"
            args.append(limit)
            rows = con.execute(sql, args).fetchall()
        finally:
            con.close()
    except Exception as exc:
        logger.warning("read_audit_sqlite_failed error=%s", exc)
        return []
    out: list[dict[str, Any]] = []
    for layer, sev, message, details, ts in reversed(rows):
        try:
            parsed = json.loads(details) if details else {}
        except Exception:
            parsed = {"raw": details}
        out.append({
            "layer": layer,
            "severity": sev,
            "message": message,
            "details": parsed,
            "timestamp": ts,
        })
    return out


def _read_audit(severity: str | None, limit: int) -> list[dict[str, Any]]:
    # Durable sink first: it is the only source the running API writes.
    entries: list[dict[str, Any]] = _audit_from_sqlite(severity, limit)
    if len(entries) >= limit:
        return entries[:limit]
    sdir = _state_dir()
    today = date.today()
    # AuditLogger.save_to_file names files audit_%Y%m%d_%H%M%S.json. The old
    # reader looked only for audit_%Y%m%d.json and therefore never matched a
    # file the logger wrote. Glob the whole day and accept both names.
    for i in range(7):
        day = today - timedelta(days=i)
        for p in sorted(sdir.glob(f"audit_{day.strftime('%Y%m%d')}*.json"), reverse=True):
            for e in _audit_entries_from(p):
                if severity and str(e.get("severity", "")).upper() != severity.upper():
                    continue
                entries.append(e)
                if len(entries) >= limit:
                    return entries
    # Fallback used when the logger had no log_dir: the CWD audit_trail.json.
    # It carries no date beyond entry timestamps, so it is read last and only
    # for the current window.
    root = Path(__file__).resolve().parents[3] / "audit_trail.json"
    state_trail = sdir / "audit_trail.json"
    for p in (state_trail, root):
        if not p.exists():
            continue
        for e in _audit_entries_from(p):
            if severity and str(e.get("severity", "")).upper() != severity.upper():
                continue
            entries.append(e)
            if len(entries) >= limit:
                return entries
    return entries[:limit]


@router.get("/health")
async def health() -> dict[str, Any]:
    """Daemon health — reads state.json and checks daemon.pid."""
    state = _read_json("state.json")
    pid_path = _state_dir() / "daemon.pid"

    # A PID file's mere existence says the daemon was started once. It is never
    # deleted on an unclean exit, so `pid_path.exists()` was True for a process
    # that died days ago — reporting "healthy" for a dead daemon. Ask the OS
    # whether the PID is actually running.
    pid_alive = False
    pid_value: int | None = None
    if pid_path.exists():
        try:
            pid_value = int(pid_path.read_text().strip())
            if pid_value > 0:
                pid_alive = pid_is_running(pid_value)
        except ValueError:
            pid_alive = False          # the file does not contain a PID
        except OSError:
            pid_alive = False

    return {
        "status": "healthy" if state and pid_alive else "degraded",
        "daemon_pid": pid_value if pid_alive else None,
        "pid_file_present": pid_path.exists(),
        "state": state,
        "timestamp": datetime.now().isoformat(),
    }


@router.get("/metrics")
async def metrics() -> dict[str, Any]:
    """Latest MonitorHub metrics from metrics.jsonl (last line)."""
    last = _read_jsonl_last("metrics.jsonl")
    if last is None:
        return {"metrics": None, "timestamp": datetime.now().isoformat()}
    return {"metrics": last, "timestamp": datetime.now().isoformat()}


@router.get("/pnl")
async def pnl() -> dict[str, Any]:
    """P&L summary from pnl.csv — last 24h, last 7 days, total."""
    rows = _read_csv("pnl.csv")
    now = datetime.now()
    total = 0.0
    last_24h = 0.0
    last_7d = 0.0
    count = len(rows)
    for r in rows:
        try:
            val = float(r.get("pnl", r.get("value", 0)))
        except (ValueError, TypeError):
            continue
        total += val
        ts_str = r.get("timestamp", r.get("time", ""))
        if ts_str:
            try:
                ts = datetime.fromisoformat(ts_str)
                if ts >= now - timedelta(hours=24):
                    last_24h += val
                if ts >= now - timedelta(days=7):
                    last_7d += val
            except (ValueError, TypeError):
                pass
    return {
        "total_pnl": round(total, 4),
        "last_24h": round(last_24h, 4),
        "last_7d": round(last_7d, 4),
        "total_cycles": count,
        "timestamp": now.isoformat(),
    }


@router.get("/pnl/attribution")
async def pnl_attribution(
    limit: int = Query(100, ge=1, le=10000),
) -> list[dict[str, Any]]:
    """Per-symbol P&L from pnl_attribution.csv (last N rows)."""
    rows = _read_csv("pnl_attribution.csv")
    return rows[-limit:] if limit < len(rows) else rows


@router.get("/regime")
async def regime() -> dict[str, Any]:
    """Current regime from regime_state.json."""
    data = _read_json("regime_state.json")
    if not data:
        return {"regime": None, "timestamp": datetime.now().isoformat()}
    return {**data, "timestamp": datetime.now().isoformat()}


@router.get("/risk")
async def risk() -> dict[str, Any]:
    """Risk status from state.json — drawdown and kill switch state.

    When no state file exists the metrics are reported as null and the status
    as "state_unavailable". Reporting 0.0 drawdown and kill_switch_active=false
    from a missing file is a fail-open: it is the exact shape of a healthy,
    flat account.
    """
    state = _read_json("state.json")
    if not state:
        return {
            "drawdown": {"current": None, "max": None},
            "kill_switch_active": None,
            "overall_status": "state_unavailable",
            "state_file": str(_state_dir() / "state.json"),
            "timestamp": datetime.now().isoformat(),
        }
    return {
        "drawdown": {
            "current": state.get("drawdown", state.get("current_drawdown", 0.0)),
            "max": state.get("max_drawdown", 0.0),
        },
        "kill_switch_active": state.get("kill_switch", state.get("kill_switch_active", False)),
        "overall_status": state.get("status", state.get("overall_status", "unknown")),
        "state_file": str(_state_dir() / "state.json"),
        "timestamp": datetime.now().isoformat(),
    }


@router.get("/audit")
async def audit(
    severity: str | None = Query(None),
    limit: int = Query(10, ge=1, le=1000),
) -> list[dict[str, Any]]:
    """Filtered audit entries from daily audit_YYYYMMDD.json files."""
    return _read_audit(severity, limit)


@router.get("/summary")
async def summary() -> dict[str, Any]:
    """All monitor/risk data combined."""
    return {
        "health": await health(),
        "metrics": await metrics(),
        "pnl": await pnl(),
        "regime": await regime(),
        "risk": await risk(),
        "timestamp": datetime.now().isoformat(),
    }


# Free-form diagnostic text inside the snapshot (a kill-switch `reason`, a
# broker-probe error) is authored by operators and broker libraries, and this
# repo demonstrably writes account logins into exactly such a string
# (engine/guardian/checks.py:191-193). The monitor module echoes that text
# verbatim because it is an observer, not a redaction layer — so keeping
# credentials off this wire is the ROUTE's duty.
_CREDENTIAL_KEY = re.compile(
    r"(?i)\b(login|password|passwd|pwd|secret|token|api[_-]?key|account"
    r"|server|host)\b\s*[:=]\s*(\"[^\"]*\"|'[^']*'|[^\s,;)\]}]+)"
)

# Values are matched literally, so a bare secret with no key next to it
# (a login printed on its own line) is still caught.
_CREDENTIAL_ENV_SUFFIXES = (
    "SECRET", "KEY", "LOGIN", "PASSWORD", "SERVER", "TOKEN",
)

# A field whose NAME is credential-shaped is redacted wholesale, whatever it
# holds. Matching on name is the only defence for a value that looks like
# ordinary data — a strategy named after a broker config, an account map.
_CREDENTIAL_NAME = re.compile(
    r"(?i)(login|password|passwd|secret|token|api[_-]?key|credential"
    r"|account|server|broker|host|endpoint|connection|credential|level)"
)


def _known_credential_values() -> tuple[str, ...]:
    """Every credential-shaped value this process can know about, longest
    first so the fullest match wins.

    Two sources. The environment is the obvious one. The state files matter
    as much: a kill-switch `current_level` may hold a broker server name and
    nothing about the string says so, so the values under credential-named
    keys are read straight out of the files the snapshot itself reads.
    """
    values = {
        v.strip().strip("\"'")
        for k, v in os.environ.items()
        if k.upper().endswith(_CREDENTIAL_ENV_SUFFIXES) and len(v.strip()) >= 6
    }
    paths = (
        tuple(tm.KILL_SWITCH_CANDIDATES)
        + tuple(tm.TRADING_PERMISSION_CANDIDATES)
    )
    for path in paths:
        try:
            payload = json.loads(Path(path).read_text(encoding="utf-8"))
        except Exception:
            continue
        if isinstance(payload, dict):
            for key, item in payload.items():
                if isinstance(key, str) and _CREDENTIAL_NAME.search(key) and isinstance(item, str):
                    values.add(item.strip().strip("\"'"))
    return tuple(sorted(values, key=len, reverse=True))


def _redact(value: Any, secrets: tuple[str, ...]) -> Any:
    """Strip credential-shaped content from the snapshot before it goes out.

    Three mechanisms, because any one of them alone leaks:

    * keys and values are both traversed — a map keyed by an account
      identifier speaks as loudly as one whose values do;
    * a credential-NAMED field is replaced wholesale, because "account" is
      exactly where a broker config is parked and that name may hold a value
      no pattern would recognise;
    * a credential-named entry inside a list — a strategy allowance map
      renders as `["998877665"]` with nothing around it to match on — is
      dropped, since a bare identifier in a name-shaped list carries no
      operator-facing meaning.
    """
    if isinstance(value, str):
        out = value
        for secret in secrets:
            if secret in out:
                out = out.replace(secret, "[redacted]")
        return _CREDENTIAL_KEY.sub(lambda m: f"{m.group(1)}=[redacted]", out)
    if isinstance(value, dict):
        out = {}
        for k, v in value.items():
            if isinstance(k, str) and _CREDENTIAL_NAME.search(k):
                out[k] = "[redacted]"
            else:
                out[_redact(k, secrets)] = _redact(v, secrets)
        return out
    if isinstance(value, list):
        # Position symbols, strategy names, tickets and statuses are what a
        # caller reads here. A credential-shaped identifier is not.
        return [
            "[redacted]" if isinstance(v, str) and _CREDENTIAL_NAME.search(v) else _redact(v, secrets)
            for v in value
        ]
    return value


# ── trade lifecycle (read-only) ─────────────────────────────────────
# The snapshot is served straight from the monitor module, which OBSERVES:
# it never trades, never gates, and never mutates trading state. This route
# adds no behaviour of its own beyond sourcing live positions and refusing
# to render an unmeasured book as an empty one.

# Ceiling on `recent_limit`. A journal holds every trade since the system
# began, so an unbounded limit would let a single GET stream the entire
# table. 500 rows is far past any useful dashboard window.
_MAX_RECENT_LIMIT = 500


def _broker_reachable(em: Any) -> bool:
    """True when at least one exchange is actually connected to its broker.

    This is the signal that separates "the account is flat" from "nothing
    could reach the broker". `get_aggregated_portfolio` skips disconnected
    registrations (exchange/manager.py:676-678) and swallows per-exchange
    failures (:708-713), so it returns an empty book in BOTH cases. Refusing
    to answer on an unreachable book is the whole point: a flat book read
    during a broker outage renders as the exact shape of a safe account.

    Only `connected` is consulted. `healthy` is also False before the first
    health check runs, so treating it as a requirement would report every
    freshly-booted backend as unreachable.
    """
    try:
        return any(st.get("connected") for st in em.get_status().values())
    except Exception:
        return False


async def _live_positions(request: Request) -> tuple[list[Any] | None, str | None]:
    """Real positions from the same aggregated-portfolio call GET /positions
    uses, plus the reason the book is unusable.

    The first element is None whenever the book cannot be trusted, and that
    None is load-bearing: it tells `collect_snapshot` to report protection as
    NOT ASSESSED. Returning [] would render as "zero open positions", which is
    a claim about live exposure this endpoint cannot support when the backend
    never reached a broker.
    """
    services = getattr(getattr(request, "app", None), "state", None)
    services = getattr(services, "_services", None)
    em = (services or {}).get("exchange_manager")
    if em is None:
        return None, "no exchange manager is wired into the backend"
    if not _broker_reachable(em):
        return None, "no exchange is connected to a broker; the book is unreachable"
    try:
        portfolio = await em.get_aggregated_portfolio()
    except Exception as exc:
        return None, f"broker read failed: {type(exc).__name__}"
    # The aggregated portfolio yields real Positions carrying stop_loss /
    # take_profit / trailing_stop / ticket / side. The API PositionResponse
    # schema is deliberately NOT used — it discards sl/tp, which is the
    # whole subject of this endpoint.
    return list(portfolio.positions.values()), None


@router.get("/trade-monitor")
async def trade_monitor_snapshot(
    request: Request,
    recent_limit: int = Query(
        50,
        description=(
            "Recent journal rows to return. Clamped to "
            f"[1, {_MAX_RECENT_LIMIT}]; the effective value is echoed back as "
            "`recent_limit_applied`."
        ),
    ),
) -> dict[str, Any]:
    """Read-only trade-lifecycle snapshot: positions, SL/TP protection,
    recent trades, strategy attribution, journal health, gate state.

    Never 500s on an absent backend or an absent journal: both degrade to
    an explicit status. A field that was not measured is null with a
    `status`, never 0.

    `recent_limit` is clamped rather than rejected: a dashboard asking for
    the whole journal gets the capped window instead of an error, and the
    cap is echoed back so the caller can see what was actually applied.

    Credential-shaped content is stripped from every string on the way out
    (see `_redact`). A journal `comment` and a kill-switch `reason` are
    free-form and operator-authored, and this repo already writes account
    logins into exactly such a string.
    """
    from quant_nanggroe.engine.monitoring.trade_monitor import collect_snapshot

    applied = max(1, min(int(recent_limit), _MAX_RECENT_LIMIT))
    positions, unavailable_reason = await _live_positions(request)
    snapshot = collect_snapshot(positions=positions, recent_limit=applied)
    snapshot["recent_limit_applied"] = applied
    # Tell the caller which book these positions came from. An absent
    # portfolio source must read as "not assessed", not as an empty book.
    snapshot["position_source"] = {
        "available": positions is not None,
        "status": "live_portfolio" if positions is not None else "unavailable",
        "position_count": len(positions) if positions is not None else None,
        "detail": unavailable_reason,
    }
    return _redact(snapshot, _known_credential_values())
