"""Individual health checks for the QNA Guardian.

Each check returns a CheckResult. Checks NEVER raise — they catch and
downgrade to a result so the guardian loop keeps running.
"""
from __future__ import annotations

import json
import logging
import os
import time
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import List, Optional

logger = logging.getLogger(__name__)

from .redaction import scrub


# ponytail: canonical surfaces
#
# 127.0.0.1, never "localhost". On Windows this host resolves localhost to ::1
# first; the API and dashboard bind IPv4 only, so every probe burned ~2.0 s on
# the dead IPv6 attempt before falling back. Ten checks made the guardian take
# 21 s for work that takes 1.4 s (measured 2026-12-05). The ports are loopback
# services by contract; an operator override still wins.
def _ipv4_loopback(url: str) -> str:
    return url.replace("://localhost", "://127.0.0.1")


API_BASE = _ipv4_loopback(os.environ.get("QNA_API_URL", "http://127.0.0.1:8000"))
UI_URL = _ipv4_loopback(os.environ.get("QNA_UI_URL", "http://127.0.0.1:3000"))
API_KEY = os.environ.get("QNA_API_KEY", os.environ.get("NEXT_PUBLIC_API_KEY", ""))


class Severity:
    INFO = "INFO"
    WARNING = "WARNING"
    CRITICAL = "CRITICAL"


@dataclass
class CheckResult:
    name: str
    ok: bool
    severity: str
    detail: str
    hint: str = ""  # suggested fix / agent instruction
    timestamp: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())

    def __post_init__(self) -> None:
        """Scrub credentials on the way IN, not on the way out.

        `detail` and `hint` are not internal strings. `run_once` appends them to
        `logs/guardian.log`, `/api/guardian` returns them in a JSON body, and
        `_write_issue` pastes them into a `.md` handed to a spawned coding
        agent. Sanitising at construction means a check written later cannot
        reintroduce the leak this class exists to end — the one that already
        happened at `check_mt5`'s `login={login}`.
        """
        self.detail = scrub(self.detail)
        self.hint = scrub(self.hint)

    def to_dict(self) -> dict:
        return {
            "name": self.name,
            "ok": self.ok,
            "severity": self.severity,
            "detail": self.detail,
            "hint": self.hint,
            "timestamp": self.timestamp,
        }


# ── low-level helpers ──────────────────────────────────────────────
def _http_get(url: str, timeout: int = 5, with_key: bool = False,
              max_bytes: int = 4000) -> tuple[int, str]:
    """Return (status, body). status 0 = connection failure.

    ``max_bytes`` caps how much of the body is read. The 4 KB default keeps
    health payloads and error pages bounded, but a list of 115 strategies is
    ~13 KB: truncating it produced invalid JSON and made the registry check
    report "0 strategies loaded" while the endpoint was healthy.
    """
    try:
        req = urllib.request.Request(url, method="GET")
        if with_key and API_KEY:
            req.add_header("Authorization", f"ApiKey {API_KEY}")
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, r.read(max_bytes).decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8", "replace")[:2000]
    except Exception as e:  # connection refused / timeout / etc.
        return 0, str(e)


def _safe_json(text: str) -> Optional[dict]:
    try:
        return json.loads(text)
    except Exception:
        return None


# ── checks ─────────────────────────────────────────────────────────
def check_api_health() -> CheckResult:
    st, body = _http_get(f"{API_BASE}/health", timeout=5)
    if st == 200:
        # A 200 alone is not proof of a live application: a proxy in front of
        # a dead upstream can serve an HTML error page with status 200. The
        # QNA /health endpoint answers with a JSON object (component health);
        # anything that does not parse as JSON with a dict body is treated as
        # the dead upstream it almost certainly is (T19.5).
        payload = _safe_json(body)
        if not isinstance(payload, dict):
            return CheckResult(
                "api_health", False, Severity.CRITICAL,
                f"API /health returned 200 but not a JSON health payload "
                f"({body[:120]!r})",
                "A proxy is answering for a dead upstream. Restart the QNA "
                "API (cli.py serve / uvicorn api.app:app), not the proxy.",
            )
        return CheckResult("api_health", True, Severity.INFO, "API /health OK", "")
    if st == 0:
        return CheckResult(
            "api_health", False, Severity.CRITICAL,
            f"API unreachable at {API_BASE} ({body})",
            "Restart the QNA API (cli.py serve / uvicorn api.app:app). The backend is down.",
        )
    return CheckResult(
        "api_health", False, Severity.WARNING,
        f"API /health returned {st}",
        f"Inspect {API_BASE}/health response: {body[:500]}",
    )


def check_ui_canonical() -> CheckResult:
    """The single canonical UI must be alive on :3000."""
    st, body = _http_get(UI_URL, timeout=5)
    if st in (200, 301, 302, 307):
        return CheckResult("ui_canonical", True, Severity.INFO, "UI :3000 reachable", "")
    if st == 0:
        return CheckResult(
            "ui_canonical", False, Severity.CRITICAL,
            f"Canonical UI unreachable at {UI_URL} ({body})",
            "Start the Next.js dashboard: cd dashboard && npm run dev (or next start). "
            "This is the ONLY UI now that :8000 static dashboards were removed.",
        )
    return CheckResult(
        "ui_canonical", False, Severity.WARNING,
        f"Canonical UI returned {st}", f"Investigate {UI_URL} response.",
    )


def check_heartbeat(root: str) -> CheckResult:
    """Engine liveness, measured from the heartbeat's age — T19.5.

    The engine's cycle loop persists `paper_state/state.json` (with an ISO
    UTC `timestamp`) via `state_writer.write_engine_snapshot`. A Guardian
    process being alive says nothing about the engine: the 2026-11-27
    inspection found HTTP 200 everywhere over a heartbeat ~24 minutes stale.
    Freshness is therefore MEASURED here, and an absent/unparsable heartbeat
    is a critical unknown — never a healthy default.
    """
    import os

    override = os.environ.get("QNAI_STATE_DIR")
    state_dir = Path(override) if override else Path(root) / "paper_state"
    state_path = state_dir / "state.json"
    if not state_path.exists():
        return CheckResult(
            "heartbeat", False, Severity.CRITICAL,
            "No engine heartbeat: paper_state/state.json does not exist",
            "The engine has never written state (or was wiped). Start the "
            "engine and verify state_writer.write_engine_snapshot runs per "
            "cycle. A missing heartbeat must never read as healthy.",
        )
    try:
        payload = json.loads(state_path.read_text(encoding="utf-8"))
    except Exception as exc:  # noqa: BLE001 — unreadable state is unknown
        return CheckResult(
            "heartbeat", False, Severity.CRITICAL,
            f"Engine heartbeat unreadable at {state_path}: {exc}",
            "state.json exists but cannot be parsed; check writer integrity.",
        )
    ts_raw = payload.get("timestamp")
    if not ts_raw:
        return CheckResult(
            "heartbeat", False, Severity.CRITICAL,
            f"Engine heartbeat at {state_path} carries no timestamp",
            "state_writer must stamp every snapshot; a timestamp-less state "
            "file cannot prove liveness.",
        )
    try:
        ts = datetime.fromisoformat(str(ts_raw).replace("Z", "+00:00"))
        if ts.tzinfo is None:
            ts = ts.replace(tzinfo=timezone.utc)
        age_sec = (datetime.now(timezone.utc) - ts).total_seconds()
    except Exception as exc:  # noqa: BLE001
        return CheckResult(
            "heartbeat", False, Severity.CRITICAL,
            f"Engine heartbeat timestamp unparsable ({ts_raw!r}): {exc}",
            "state.json timestamp must be ISO-8601.",
        )
    try:
        max_age = float(os.environ.get("QNA_HEARTBEAT_MAX_AGE_SEC", "300"))
    except ValueError:
        max_age = 300.0
    if age_sec > max_age:
        return CheckResult(
            "heartbeat", False, Severity.CRITICAL,
            f"Engine heartbeat is STALE: {age_sec / 60:.1f} min old "
            f"(max {max_age:.0f} s) at {state_path}",
            "The engine process may be hung or dead while its HTTP surfaces "
            "still answer. Investigate the engine cycle loop, not the API.",
        )
    return CheckResult(
        "heartbeat", True, Severity.INFO,
        f"Engine heartbeat fresh: {age_sec:.0f} s old (max {max_age:.0f} s)",
        "",
    )


def check_kill_switch() -> CheckResult:
    """Detects the silent AUTO_DAILY_LIMIT veto: looks healthy, trades nothing."""
    st, body = _http_get(f"{API_BASE}/api/agents/kill-switch/status", timeout=5, with_key=True)
    if st == 0:
        return CheckResult("kill_switch", False, Severity.WARNING,
                           f"Kill-switch status endpoint unreachable ({body})",
                           "API may be down; restart and re-check /api/agents/kill-switch/status.")
    if st in (401, 403):
        return CheckResult("kill_switch", False, Severity.WARNING,
                           f"Kill-switch auth required (HTTP {st}) — set QNA_API_KEY",
                           "Provide QNA_API_KEY env so the guardian can read kill-switch state.")
    data = _safe_json(body)
    if data is None:
        return CheckResult("kill_switch", False, Severity.WARNING,
                           f"Kill-switch returned non-JSON ({body[:300]})", "Inspect endpoint.")
    active = bool(data.get("active", False))
    reason = data.get("reason", "") or ""
    if active:
        # CRITICAL: the known footgun is AUTO_DAILY_LIMIT firing silently after restart
        is_silent_veto = "AUTO_DAILY_LIMIT" in reason or not reason
        sev = Severity.CRITICAL if is_silent_veto else Severity.WARNING
        return CheckResult(
            "kill_switch", False, sev,
            f"Kill-switch ACTIVE (reason={reason!r}) — all trading vetoed",
            "This is likely the silent AUTO_DAILY_LIMIT bug. Reset via "
            "/api/agents/kill-switch/reset with admin key, or investigate why it fired.",
        )
    return CheckResult("kill_switch", True, Severity.INFO, "Kill-switch inactive (trading enabled)", "")


def check_strategy_registry() -> CheckResult:
    """Strategy registry liveness — must expose >0 strategies via the decorator API."""
    st, body = _http_get(f"{API_BASE}/api/backtest/strategies", timeout=8,
                         with_key=True, max_bytes=500_000)
    if st != 200:
        return CheckResult("strategy_registry", False, Severity.WARNING,
                           f"/api/backtest/strategies -> {st}",
                           "Verify StrategyRegistry is populated and the route is wired.")
    data = _safe_json(body)
    if data is None:
        return CheckResult(
            "strategy_registry", False, Severity.WARNING,
            f"/api/backtest/strategies returned non-JSON ({body[:200]!r})",
            "The registry cannot be counted from an unparseable payload.",
        )
    count = 0
    if isinstance(data, dict):
        count = len(data.get("strategies", data.get("data", [])))
    elif isinstance(data, list):
        count = len(data)
    if count == 0:
        return CheckResult("strategy_registry", False, Severity.CRITICAL,
                           "Strategy registry EMPTY (0 strategies loaded)",
                           "Run AutoRegistry scan; ensure all strategy modules are imported by "
                           "engine/strategies/__init__.py and QNA_USE_ADAPTIVE_PIPELINE=1.")
    return CheckResult("strategy_registry", True, Severity.INFO,
                       f"Strategy registry live: {count} strategies", "")


def check_mt5() -> CheckResult:
    """MT5 connectivity. Paper mode -> INFO (no broker needed). Live -> CRITICAL if down."""
    paper = os.environ.get("PAPER_TRADE", "true").lower() in ("1", "true", "yes")
    try:
        import MetaTrader5 as mt5  # type: ignore
    except Exception:
        if paper:
            return CheckResult("mt5", True, Severity.INFO,
                               "MT5 lib not installed but PAPER_TRADE=true (acceptable)", "")
        return CheckResult("mt5", False, Severity.CRITICAL,
                           "MetaTrader5 not installed and PAPER_TRADE != true",
                           "Install MetaTrader5 or set PAPER_TRADE=true for paper mode.")
    try:
        # READ-ONLY PROBE. This check used to call `mt5.initialize()` first.
        # MetaTrader5 is a process-global singleton (see the war-time note at
        # `candle_scheduler.py:222-241` and `api/health.py:664-676`), so
        # initializing it here re-runs the login handshake on a session the
        # trading engine owns. It is also the call that made the guardian a
        # *writer* of trading state. `terminal_info()` returns None when no
        # session exists, which is the same fact `initialize()` was being asked
        # for — measured from the live session instead of creating one.
        ti = mt5.terminal_info()
        if ti is None:
            if paper:
                return CheckResult("mt5", True, Severity.WARNING,
                                   "MT5 terminal not connected (paper mode tolerant)",
                                   "Relaunch the MT5 terminal if live trading is intended.")
            return CheckResult("mt5", False, Severity.CRITICAL,
                               "No live MT5 terminal session (not running / not logged in)",
                               "Relaunch MetaTrader5 terminal, enable AutoTrading, then re-run the "
                               "trading engine. The guardian cannot trade without a live terminal.")
        # `mt5.account_info()` is deliberately NOT called. This check needs to
        # know whether the terminal may trade, which `terminal_info()` answers
        # on its own; the account object was read only to print a login, and a
        # broker account number has no business in a log line.
        trade_allowed = getattr(ti, "trade_allowed", False)
        if not trade_allowed:
            return CheckResult("mt5", False, Severity.CRITICAL,
                               "MT5 terminal connected but trade_allowed=False (AutoTrading OFF)",
                               "Enable AutoTrading in the MT5 terminal (Ctrl+E).")
        # No account identity of any kind: not the login, not the server.
        # `CheckResult.__post_init__` scrubs as a backstop, but the right fix
        # for a secret is not to interpolate it in the first place.
        return CheckResult("mt5", True, Severity.INFO,
                           "MT5 connected (trade_allowed=True)", "")
    except Exception as e:
        return CheckResult("mt5", False, Severity.CRITICAL,
                           f"MT5 probe error: {e}",
                           "Restart the trading engine and re-initialize MT5.")


def check_wiring() -> CheckResult:
    """Sample critical API endpoints — a 500/404 here means broken wiring."""
    # /api/agents/status imports the agent registry, which pulls the Anthropic
    # SDK on first call: 9.5 s cold on this host, 0.04 s warm (measured
    # 2026-12-07). A 5 s probe therefore reported a false "broken wiring"
    # immediately after every API restart. The longer budget covers the
    # one-time import; a genuinely broken route still returns 4xx/5xx fast.
    critical = [
        ("/api/version", 5),
        ("/api/backtest/engines", 5),
        ("/api/trading/positions", 5),
        ("/api/agents/status", 20),
    ]
    failures = []
    for ep, timeout in critical:
        st, _ = _http_get(f"{API_BASE}{ep}", timeout=timeout, with_key=True)
        if st not in (200, 401, 403):  # 401/403 = wired but needs auth
            failures.append(f"{ep}:{st}")
    if failures:
        return CheckResult("wiring", False, Severity.CRITICAL,
                           f"Broken endpoints: {', '.join(failures)}",
                           "Run a full wiring audit; these routes returned non-2xx/non-auth.")
    return CheckResult("wiring", True, Severity.INFO, "Critical API endpoints wired (200/auth)", "")


def check_error_logs(root: str, max_age_min: int = 30) -> CheckResult:
    """Scan recent stderr/error logs for fresh Tracebacks / ERROR lines."""
    now = time.time()
    patterns = ("Traceback (most recent call last)", "Error:", "Exception:", "FATAL")
    hits = []
    candidates = [
        os.path.join(root, "api_stderr.log"),
        os.path.join(root, "api_stdout.log"),
        os.path.join(root, "dashboard", "dash_err.log"),
        os.path.join(root, "quant_nanggroe", "logs", "guardian.log"),
    ]
    for path in candidates:
        if not os.path.exists(path):
            continue
        try:
            mtime = os.path.getmtime(path)
            if now - mtime > max_age_min * 60:
                continue  # stale, skip
            with open(path, "r", encoding="utf-8", errors="replace") as f:
                lines = f.readlines()[-200:]
            for ln in lines:
                if any(p in ln for p in patterns):
                    hits.append(ln.strip()[:160])
        except Exception:
            continue
    if hits:
        uniq = list(dict.fromkeys(hits))[:5]
        return CheckResult("error_logs", False, Severity.WARNING,
                           f"{len(hits)} error markers in recent logs: " + " | ".join(uniq),
                           "Investigate the most recent traceback in the logs. "
                           "Dispatch a coding agent to root-cause and patch.")
    return CheckResult("error_logs", True, Severity.INFO, "No fresh error markers in logs", "")


def check_disk(root: str, min_free_mb: int = 500) -> CheckResult:
    try:
        import shutil
        free = shutil.disk_usage(root).free / (1024 * 1024)
        if free < min_free_mb:
            return CheckResult("disk", False, Severity.WARNING,
                               f"Low disk: {free:.0f} MB free (< {min_free_mb} MB)",
                               "Free disk space; clean logs/archive or expand volume.")
        return CheckResult("disk", True, Severity.INFO, f"Disk OK: {free:.0f} MB free", "")
    except Exception as e:
        return CheckResult("disk", False, Severity.INFO, f"Disk check skipped: {e}", "")


def canonical_journal() -> tuple[Optional[str], Optional[str]]:
    """(path, error) for the ONE canonical trade journal.

    Resolved through `trade_journal_source.canonical_journal_path`, which takes
    the path from its single owner (`journal_sync.JOURNAL_DB`) and then
    verifies it structurally. This check previously looked for
    `<root>/data/qna_live.db` — a filename nothing in this repo writes — so it
    reported "journal db not yet created" forever while 723 real trades sat
    unread next to it. Re-deriving the path from `root` is what produced that
    bug, so it is not re-derived here.

    Returns an error instead of raising: a check that raises is a check that
    takes the whole guardian pass with it.
    """
    try:
        from quant_nanggroe.engine.evolution.trade_journal_source import (
            TradeJournalPathError,
            canonical_journal_path,
        )

        return str(canonical_journal_path()), None
    except Exception as exc:  # noqa: BLE001 — includes TradeJournalPathError
        return None, str(exc)


def check_journal(root: str) -> CheckResult:
    """Trade observability guard — reads the REAL journal, never writes it.

    The canonical journal is `<package>/data/qna_trade_journal.db`, opened
    `mode=ro`. A 0-row, DIFFERENT-SCHEMA decoy also exists at repo-root
    `data/qna_trade_journal.db`; reading that renders every count as zero and is
    indistinguishable from "no trades yet", so the path is verified rather than
    trusted and the row count is reported in the detail. An operator reading
    "journal OK" must be able to see WHICH journal was read and how much it
    holds.
    """
    import sqlite3

    path, error = canonical_journal()
    if path is None:
        return CheckResult("journal", False, Severity.CRITICAL,
                           f"Canonical trade journal could not be resolved: {error}",
                           "Resolve quant_nanggroe/data/qna_trade_journal.db; the "
                           "repo-root data/ copy is a 0-row decoy and is refused.")

    try:
        # `mode=ro`: a watchdog that can write the thing it watches is not a
        # watchdog. The old `sqlite3.connect(path)` could create the file.
        uri = f"{Path(path).as_uri()}?mode=ro"
        c = sqlite3.connect(uri, uri=True)
        try:
            tables = [r[0] for r in c.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            )]
            if "trades" not in tables:
                return CheckResult("journal", False, Severity.CRITICAL,
                                   f"Journal db at {path} exists but 'trades' table MISSING",
                                   "Restore the trades table; the journal cannot record "
                                   "anything in this state.")
            # The count is the whole reason this check is worth running: a
            # 0-row db at a plausible-looking path is the silent failure the
            # path verification exists to prevent, so surface it as a fact
            # rather than letting it read as healthy.
            (rows,) = c.execute("SELECT COUNT(*) FROM trades").fetchone()
        finally:
            c.close()
        return CheckResult("journal", True, Severity.INFO,
                           f"Journal OK: {rows} trades in {path}", "")
    except Exception as e:
        return CheckResult("journal", False, Severity.WARNING,
                           f"Journal db unreadable at {path}: {e}",
                           "Check file permissions / sqlite integrity.")


def _check_plan(root: str):
    """(name, callable) pairs in execution order. One definition, so the timed
    and untimed paths can never drift apart."""
    return [
        ("api_health", check_api_health),
        ("ui_canonical", check_ui_canonical),
        ("heartbeat", lambda: check_heartbeat(root)),
        ("kill_switch", check_kill_switch),
        ("strategy_registry", check_strategy_registry),
        ("mt5", check_mt5),
        ("wiring", check_wiring),
        ("journal", lambda: check_journal(root)),
        ("error_logs", lambda: check_error_logs(root)),
        ("disk", lambda: check_disk(root)),
    ]


def all_checks(root: str) -> List[CheckResult]:
    return [fn() for _, fn in _check_plan(root)]


def all_checks_timed(root: str) -> tuple[List[CheckResult], dict[str, float]]:
    """Run every check and report milliseconds per check.

    A 28 s guardian response with no per-check breakdown is undiagnosable from
    the outside: the endpoint runs in a worker thread, so a slow probe looks
    exactly like a slow check. The timing is part of the response now.
    """
    results: List[CheckResult] = []
    timings: dict[str, float] = {}
    for name, fn in _check_plan(root):
        started = time.perf_counter()
        try:
            results.append(fn())
        finally:
            timings[name] = round((time.perf_counter() - started) * 1000.0, 1)
    return results, timings

