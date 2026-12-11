"""GET /api/monitor/trade-monitor — the read-only monitor over HTTP.

THE INVARIANT
  This endpoint OBSERVES. It renders the trade-lifecycle snapshot and does
  nothing else: no order, no gate, no write. Every failure mode it can have
  is a lie about live risk, so the tests below are written against what a
  CALLER SEES on the wire, not against the route's internals.

  A 200 is never sufficient on its own. "There are no open positions",
  "the kill switch is off", and "that trade had a stop loss" are all
  statements about a LIVE account, and each has a specific way of being
  silently wrong — an unreachable broker rendering as a flat book, a
  COOLDOWN status rendering as `false`, an sl=0.0 sentinel rendering as
  protection. Those renderings pass a 200 check and are exactly what these
  tests exist to prevent.

ISOLATION
  The real journal, the real kill-switch files, and the real account are
  never read here. Every test redirects the monitor's candidate paths at
  tmp_path so the assertions are knowable in advance and this file cannot
  become sensitive to whatever state the workstation happens to be in.
"""
from __future__ import annotations

import hashlib
import json
import sqlite3
import time
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from quant_nanggroe.api.routes import monitor as monitor_routes
from quant_nanggroe.engine.monitoring import trade_monitor as tm
from quant_nanggroe.types.positions import Position, PositionSide

# What a caller is entitled to see in every response, whatever degraded.
SNAPSHOT_KEYS = {
    "open_positions",
    "protection_audit",
    "recent_trades",
    "signal_attribution",
    "journal_health",
    "gate_state",
    "generated_at",
}

# The fake broker identities planted below. If ANY of these strings ever
# reaches a response body, the endpoint has started publishing credentials.
FAKE_LOGIN = "998877665"
FAKE_PASSWORD = "s3cr3t-broker-pw"
FAKE_SERVER = "BrokerServer-DemoNo"


# ── fixtures ────────────────────────────────────────────────────────
def _make_journal(path: Path, trades: list[dict]) -> Path:
    """A journal matching the real schema, written once by the TEST."""
    con = sqlite3.connect(path)
    con.execute(
        """CREATE TABLE trades (
            ticket INTEGER PRIMARY KEY,
            strategy TEXT NOT NULL,
            symbol TEXT NOT NULL,
            side TEXT NOT NULL,
            entry REAL NOT NULL,
            sl REAL,
            tp REAL,
            open_time REAL NOT NULL,
            close_time REAL,
            exit_price REAL,
            pnl REAL,
            outcome TEXT,
            comment TEXT,
            magic INTEGER DEFAULT 888888
        )"""
    )
    con.execute("CREATE TABLE _sync_meta (key TEXT PRIMARY KEY, value TEXT)")
    con.execute(
        "CREATE TABLE signal_context (id INTEGER PRIMARY KEY AUTOINCREMENT, symbol TEXT)"
    )
    con.executemany(
        """INSERT INTO trades
           (ticket, strategy, symbol, side, entry, sl, tp, open_time, close_time,
            exit_price, pnl, outcome, comment, magic)
           VALUES (:ticket, :strategy, :symbol, :side, :entry, :sl, :tp,
                   :open_time, :close_time, :exit_price, :pnl, :outcome,
                   :comment, :magic)""",
        trades,
    )
    con.commit()
    con.close()
    return path


def _trade(**kw) -> dict:
    base = dict(
        ticket=1, strategy="unknown", symbol="EURUSD.vx", side="buy",
        entry=1.10, sl=None, tp=None, open_time=time.time() - 10,
        close_time=time.time() - 5, exit_price=1.11, pnl=1.0,
        outcome="win", comment=None, magic=888888,
    )
    base.update(kw)
    return base


def _position(**kw) -> Position:
    base = dict(
        symbol="EURUSD.vx", side=PositionSide.LONG, quantity=0.1,
        entry_price=1.10, current_price=1.11, unrealized_pnl=0.5,
        cost_basis=0.11, market_value=0.111, ticket=42_001,
    )
    base.update(kw)
    return Position(**base)


def _portfolio(*positions: Position):
    """The type `get_aggregated_portfolio` returns."""
    from quant_nanggroe.types.positions import Portfolio

    pf = Portfolio(name="aggregated", initial_capital=1000.0, cash=900.0)
    for p in positions:
        pf.positions[p.symbol] = p
    return pf


class _StubEM:
    """Stands in for the wired ExchangeManager.

    `get_status` reports connectivity; `get_aggregated_portfolio` returns the
    book. Neither is a real broker — no socket, no MT5, no order path.
    """

    def __init__(self, portfolio=None, *, connected: bool = True, raises: bool = False):
        self._portfolio = portfolio
        self._connected = connected
        self._raises = raises
        self.calls = 0

    def get_status(self) -> dict:
        return {"mt5_0": {"role": "primary", "connected": self._connected,
                          "healthy": self._connected, "error_count": 0}}

    async def get_aggregated_portfolio(self):
        self.calls += 1
        if self._raises:
            raise RuntimeError("broker read failed")
        return self._portfolio


def _client(em=None) -> TestClient:
    """Mount only the monitor router — no app boot, no services, no MT5."""
    app = FastAPI()
    if em is not None:
        app.state._services = {"exchange_manager": em}
    app.include_router(monitor_routes.router, prefix="/api/monitor")
    return TestClient(app)


def _isolate(tmp_path, monkeypatch, *, journal=True, kill_switch=True):
    """Point every file the monitor reads at tmp_path.

    Guards two things at once: the assertions become knowable, and no test
    here can touch the real journal or the real kill-switch state.
    """
    db = tmp_path / "j.db"
    if journal:
        _make_journal(db, [_trade(ticket=1), _trade(ticket=2)])
    monkeypatch.setattr(tm, "JOURNAL_CANDIDATES", (db,))
    monkeypatch.setattr(tm, "KILL_SWITCH_CANDIDATES", ())
    monkeypatch.setattr(tm, "TRADING_PERMISSION_CANDIDATES", ())
    if kill_switch:
        ks = tmp_path / "ks.json"
        ks.write_text(json.dumps({"status": "inactive"}), encoding="utf-8")
        monkeypatch.setattr(tm, "KILL_SWITCH_CANDIDATES", (ks,))
    return db


def _md5(path: Path) -> str:
    return hashlib.md5(path.read_bytes()).hexdigest()


# ── 200 + snapshot shape ────────────────────────────────────────────
def test_route_returns_200_with_every_snapshot_key(tmp_path, monkeypatch):
    _isolate(tmp_path, monkeypatch)
    resp = _client().get("/api/monitor/trade-monitor")

    assert resp.status_code == 200
    body = resp.json()
    assert SNAPSHOT_KEYS <= set(body), (
        f"missing snapshot keys: {sorted(SNAPSHOT_KEYS - set(body))}"
    )
    # The route's own two additions: what book these came from, and the
    # limit that was actually applied.
    assert {"position_source", "recent_limit_applied"} <= set(body)
    assert body["generated_at"]


def test_route_exposes_only_a_get_and_cannot_mutate(tmp_path, monkeypatch):
    """An observer that can mutate is not an observer."""
    _isolate(tmp_path, monkeypatch)
    client = _client()
    route = next(
        r for r in monitor_routes.router.routes if getattr(r, "path", "") == "/trade-monitor"
    )

    assert route.methods == {"GET"}, f"route exposes {route.methods}"
    for method in ("POST", "PUT", "PATCH", "DELETE"):
        resp = client.request(method, "/api/monitor/trade-monitor")
        assert resp.status_code == 405, (
            f"{method} /trade-monitor returned {resp.status_code}, not 405 — "
            "a mutating verb is reachable on a read-only endpoint"
        )


# ── protection: absent SL is null, and it is flagged ─────────────────
def test_unprotected_position_reports_null_sl_and_is_flagged(tmp_path, monkeypatch):
    """A live position with no stop is the most urgent thing an operator can
    see. It must read as null (absent) AND appear in the unprotected list."""
    _isolate(tmp_path, monkeypatch)
    em = _StubEM(_portfolio(_position()))  # no stop_loss supplied
    resp = _client(em).get("/api/monitor/trade-monitor")

    assert resp.status_code == 200
    body = resp.json()
    pos = body["open_positions"][0]
    assert pos["stop_loss"] is None, "an absent SL must never render as 0.0"
    assert pos["has_stop_loss"] is False

    audit = body["protection_audit"]
    assert audit["position_count"] == 1
    assert audit["unprotected_count"] == 1
    assert audit["all_protected"] is False
    flagged = audit["unprotected"][0]
    assert flagged["ticket"] == 42_001
    assert flagged["status"] == "UNPROTECTED_NO_STOP_LOSS"
    assert body["position_source"]["available"] is True


def test_protected_position_is_not_flagged(tmp_path, monkeypatch):
    _isolate(tmp_path, monkeypatch)
    em = _StubEM(_portfolio(_position(stop_loss=1.05, take_profit=1.20)))
    body = _client(em).get("/api/monitor/trade-monitor").json()

    pos = body["open_positions"][0]
    assert pos["stop_loss"] == 1.05
    assert pos["has_stop_loss"] is True
    assert body["protection_audit"]["unprotected_count"] == 0
    assert body["protection_audit"]["all_protected"] is True


# ── honest degradation: flat account vs unreachable broker ───────────
def test_reachable_broker_with_a_flat_book_reports_zero_not_unavailable(
    tmp_path, monkeypatch
):
    """THE distinction this endpoint exists to keep.

    A connected broker that genuinely holds nothing IS a measured empty
    book. Reporting that as "not assessed" would be its own lie, and it is
    why reachability — not a position count — gates the answer.
    """
    _isolate(tmp_path, monkeypatch)
    em = _StubEM(_portfolio())  # connected, zero positions
    body = _client(em).get("/api/monitor/trade-monitor").json()

    assert body["position_source"]["available"] is True
    assert body["position_source"]["position_count"] == 0
    assert body["open_positions"] == []
    # Measured, so these are real counts — not nulls.
    assert body["protection_audit"]["position_count"] == 0
    assert body["protection_audit"]["unprotected_count"] == 0
    assert body["protection_audit"]["all_protected"] is True


def test_unreachable_book_reports_not_assessed_not_an_empty_success(
    tmp_path, monkeypatch
):
    """An unreachable broker must not render as 'no open positions'."""
    _isolate(tmp_path, monkeypatch)
    em = _StubEM(connected=False)
    resp = _client(em).get("/api/monitor/trade-monitor")

    assert resp.status_code == 200
    body = resp.json()
    src = body["position_source"]
    assert src["available"] is False
    assert src["status"] == "unavailable"
    assert src["position_count"] is None
    assert src["detail"], "an unavailable source must say WHY"
    # The unmeasured fields are null, never a confident 0.
    audit = body["protection_audit"]
    assert audit["unprotected_count"] is None
    assert audit["all_protected"] is None
    assert "not assessed" in audit["detail"].lower()


def test_broker_read_failure_degrades_instead_of_raising(tmp_path, monkeypatch):
    _isolate(tmp_path, monkeypatch)
    em = _StubEM(connected=True, raises=True)
    resp = _client(em).get("/api/monitor/trade-monitor")

    assert resp.status_code == 200
    assert resp.json()["position_source"]["available"] is False
    assert "broker read failed" in resp.json()["position_source"]["detail"]


def test_absent_backend_reports_not_assessed(tmp_path, monkeypatch):
    _isolate(tmp_path, monkeypatch)
    body = _client().get("/api/monitor/trade-monitor").json()

    assert body["position_source"]["available"] is False
    assert body["protection_audit"]["all_protected"] is None


# ── D1 REGRESSION: journal sl=0.0 is the no-stop sentinel ───────────
def test_journal_zero_sl_row_is_not_reported_as_having_a_stop_loss(
    tmp_path, monkeypatch
):
    """D1. All 2375 signal_context rows carry sl=0.0 AND tp=0.0 — the
    broker's "no stop" sentinel. Treating 0.0 as protection falsely marked
    ~12% of recent rows protected, i.e. it invented stops that never existed.
    """
    db = tmp_path / "sentinel.db"
    _make_journal(db, [
        _trade(ticket=1, sl=0.0, tp=0.0, comment="pipeline:EURUSD"),
        _trade(ticket=2, sl=1.05, tp=1.20, comment="pipeline:EURUSD"),
    ])
    monkeypatch.setattr(tm, "JOURNAL_CANDIDATES", (db,))
    monkeypatch.setattr(tm, "KILL_SWITCH_CANDIDATES", ())
    monkeypatch.setattr(tm, "TRADING_PERMISSION_CANDIDATES", ())

    body = _client().get("/api/monitor/trade-monitor").json()
    rows = {r["ticket"]: r for r in body["recent_trades"]}

    assert rows[1]["has_stop_loss"] is False, (
        "sl=0.0 is the broker's no-stop sentinel and must not claim protection"
    )
    assert rows[1]["has_take_profit"] is False
    # The raw value is still reported verbatim — presence, not the number.
    assert rows[1]["stop_loss"] == 0.0
    assert rows[2]["has_stop_loss"] is True
    assert rows[2]["has_take_profit"] is True


# ── D2 REGRESSION: an unrecognised kill-switch status is UNKNOWN ─────
def test_unrecognised_kill_switch_status_yields_null_not_false(
    tmp_path, monkeypatch
):
    """D2. KillSwitchStatus.COOLDOWN exists (kill_switch.py:155) and
    can_trade() blocks while it holds. Rendering it `false` tells an
    operator the halt is OFF on the one field that gates live risk.
    """
    _isolate(tmp_path, monkeypatch, journal=False)
    for status in ("cooldown", "latched", "armed", "halt", "triggered", "mystery"):
        ks = tmp_path / f"ks_{status}.json"
        ks.write_text(json.dumps({"status": status}), encoding="utf-8")
        monkeypatch.setattr(tm, "KILL_SWITCH_CANDIDATES", (ks,))

        body = _client().get("/api/monitor/trade-monitor").json()
        gate = body["gate_state"]
        assert gate["kill_switch_files"][0]["active"] is None, (
            f"status={status!r} is not a report that the switch is off; "
            f"the endpoint published {gate['kill_switch_files'][0]['active']!r}"
        )
        assert gate["any_kill_switch_active"] is None, (
            f"status={status!r} must leave the aggregate UNKNOWN, not False"
        )


def test_recognised_kill_switch_statuses_are_still_decidable(tmp_path, monkeypatch):
    """The D2 guard must not swallow the two statuses that ARE decidable."""
    _isolate(tmp_path, monkeypatch, journal=False)
    for status, expected in (("active", True), ("inactive", False)):
        ks = tmp_path / f"ks_{status}.json"
        ks.write_text(json.dumps({"status": status}), encoding="utf-8")
        monkeypatch.setattr(tm, "KILL_SWITCH_CANDIDATES", (ks,))

        gate = _client().get("/api/monitor/trade-monitor").json()["gate_state"]
        assert gate["kill_switch_files"][0]["active"] is expected
        assert gate["any_kill_switch_active"] is expected


def test_unreadable_kill_switch_file_never_publishes_agreement(
    tmp_path, monkeypatch
):
    """D3. An unmeasured gate must not be reported as agreeing."""
    _isolate(tmp_path, monkeypatch, journal=False)
    ok = tmp_path / "ok.json"
    ok.write_text(json.dumps({"active": False}), encoding="utf-8")
    corrupt = tmp_path / "corrupt.json"
    corrupt.write_text("{ not json at all", encoding="utf-8")
    monkeypatch.setattr(tm, "KILL_SWITCH_CANDIDATES", (ok, corrupt))

    gate = _client().get("/api/monitor/trade-monitor").json()["gate_state"]
    assert gate["kill_switch_agreement"] == "undetermined"
    assert gate["kill_switch_disagreement"] is True


# ── recent_limit is bounded ──────────────────────────────────────────
def test_recent_limit_above_the_cap_is_clamped_not_honoured(tmp_path, monkeypatch):
    """The endpoint must not be usable to dump the whole journal."""
    db = tmp_path / "big.db"
    _make_journal(db, [_trade(ticket=i) for i in range(1, 601)])
    monkeypatch.setattr(tm, "JOURNAL_CANDIDATES", (db,))
    monkeypatch.setattr(tm, "KILL_SWITCH_CANDIDATES", ())
    monkeypatch.setattr(tm, "TRADING_PERMISSION_CANDIDATES", ())

    cap = monitor_routes._MAX_RECENT_LIMIT
    resp = _client().get("/api/monitor/trade-monitor?recent_limit=100000")

    assert resp.status_code == 200, "an over-cap request is clamped, not rejected"
    body = resp.json()
    assert body["recent_limit_applied"] == cap
    assert len(body["recent_trades"]) == cap
    assert len(body["recent_trades"]) < 600, "the whole journal was dumped"


def test_recent_limit_below_one_is_raised_to_the_floor(tmp_path, monkeypatch):
    _isolate(tmp_path, monkeypatch)
    for requested in (0, -5):
        body = _client().get(
            f"/api/monitor/trade-monitor?recent_limit={requested}"
        ).json()
        assert body["recent_limit_applied"] == 1


def test_recent_limit_within_bounds_is_honoured(tmp_path, monkeypatch):
    db = tmp_path / "some.db"
    _make_journal(db, [_trade(ticket=i) for i in range(1, 31)])
    monkeypatch.setattr(tm, "JOURNAL_CANDIDATES", (db,))
    monkeypatch.setattr(tm, "KILL_SWITCH_CANDIDATES", ())
    monkeypatch.setattr(tm, "TRADING_PERMISSION_CANDIDATES", ())

    body = _client().get("/api/monitor/trade-monitor?recent_limit=7").json()
    assert body["recent_limit_applied"] == 7
    assert len(body["recent_trades"]) == 7


# ── no credentials, ever ────────────────────────────────────────────
def test_response_never_contains_a_broker_login_password_or_server(
    tmp_path, monkeypatch
):
    """The guardian's own check embeds an MT5 login in its detail string
    (engine/guardian/checks.py:191-193). This endpoint must not grow the
    same habit.

    The vector that matters is the ROUTE's own responsibility: kill-switch
    `reason` / `current_level` and the trading-permission strategy map are
    free-form and operator-authored, and the module echoes them verbatim.
    The identities are planted in exactly those fields, and in a position
    symbol, then the whole body is scanned.

    (The journal `comment` is deliberately NOT planted: it is real trade
    data the module must echo verbatim for attribution to work at all. That
    is the module's contract and is not the route's to second-guess — see
    `test_redaction_is_a_route_level_responsibility`.)
    """
    db = tmp_path / "j.db"
    _make_journal(db, [_trade(ticket=1, comment="pipeline:EURUSD")])

    ks = tmp_path / "ks.json"
    ks.write_text(
        json.dumps({
            "status": "cooldown",
            "current_level": FAKE_SERVER,
            "reason": (
                f"login={FAKE_LOGIN} password={FAKE_PASSWORD} "
                f"server={FAKE_SERVER}"
            ),
        }),
        encoding="utf-8",
    )
    perm = tmp_path / "perm.json"
    perm.write_text(
        json.dumps({
            "version": 1,
            "strategies": {
                "pipeline": {
                    "account": {
                        "login": FAKE_LOGIN,
                        "password": FAKE_PASSWORD,
                        "server": FAKE_SERVER,
                    },
                },
            },
        }),
        encoding="utf-8",
    )
    monkeypatch.setattr(tm, "JOURNAL_CANDIDATES", (db,))
    monkeypatch.setattr(tm, "KILL_SWITCH_CANDIDATES", (ks,))
    monkeypatch.setattr(tm, "TRADING_PERMISSION_CANDIDATES", (perm,))

    em = _StubEM(_portfolio(_position(stop_loss=1.05)))
    raw = _client(em).get("/api/monitor/trade-monitor?recent_limit=50").text

    for label, secret in (
        ("login", FAKE_LOGIN),
        ("password", FAKE_PASSWORD),
        ("server", FAKE_SERVER),
    ):
        assert secret not in raw, f"broker {label} leaked into the response body"


def test_redaction_is_a_route_level_responsibility(tmp_path, monkeypatch):
    """The module is an observer, not a redaction layer — so the guard has
    to live on the route, and it has to hold for the env values this
    process actually carries (QNA_MT5_LOGIN / _PASSWORD / _SERVER on this
    workstation), not only for planted fixtures.

    The kill-switch `reason` is the field that carries it: that string is
    authored by operators and broker libraries, and the guardian already
    writes `login={...}` into exactly such a detail string.
    """
    _isolate(tmp_path, monkeypatch, journal=False)
    secrets = monitor_routes._known_credential_values()
    if not secrets:
        pytest.skip("process carries no credential-shaped env values")
    planted = secrets[0]

    ks = tmp_path / "ks.json"
    ks.write_text(
        json.dumps({
            "status": "cooldown",
            "reason": f"MT5 probe failed for login={planted}",
        }),
        encoding="utf-8",
    )
    monkeypatch.setattr(tm, "KILL_SWITCH_CANDIDATES", (ks,))

    raw = _client().get("/api/monitor/trade-monitor").text
    assert planted not in raw, "a live credential reached the response body"
    assert "[redacted]" in raw, (
        "the credential must be replaced, not merely dropped — an operator "
        "still needs to know WHICH field failed"
    )


def test_redaction_preserves_the_facts_a_caller_depends_on(tmp_path, monkeypatch):
    """A guard that blanked whole fields would make the endpoint useless.
    Redaction must remove the secret and keep the diagnostic.
 """
    _isolate(tmp_path, monkeypatch, journal=False)
    ks = tmp_path / "ks.json"
    ks.write_text(
        json.dumps({
            "status": "cooldown",
            "reason": f"MT5 probe failed for login={FAKE_LOGIN}",
        }),
        encoding="utf-8",
    )
    monkeypatch.setattr(tm, "KILL_SWITCH_CANDIDATES", (ks,))

    gate = _client().get("/api/monitor/trade-monitor").json()["gate_state"]
    entry = gate["kill_switch_files"][0]
    # The D2 guard survives redaction: an undecided gate stays undecided.
    assert entry["active"] is None
    assert gate["any_kill_switch_active"] is None
    assert "MT5 probe failed" in entry["reason"]
    assert FAKE_LOGIN not in entry["reason"]


def test_response_carries_no_secret_keys_from_the_real_env(tmp_path, monkeypatch):
    """Belt-and-braces on the live workstation config: no value from any
    credential-bearing env var may appear in the body. Skipped when .env is
    absent so the suite does not depend on the file existing.
    """
    _isolate(tmp_path, monkeypatch)
    env_path = Path(__file__).resolve().parents[1] / ".env"
    if not env_path.is_file():
        pytest.skip("no .env to cross-check against")

    secrets = {}
    for line in env_path.read_text(encoding="utf-8", errors="replace").splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            key, value = line.split("=", 1)
            key, value = key.strip(), value.strip().strip("\"'")
            if key.endswith(("SECRET", "KEY", "LOGIN", "PASSWORD", "SERVER")) and len(value) >= 6:
                secrets[key] = value
    if not secrets:
        pytest.skip(".env holds no credential-shaped values")

    raw = _client().get("/api/monitor/trade-monitor?recent_limit=50").text
    leaked = sorted(k for k, v in secrets.items() if v in raw)
    assert not leaked, f"credential env values leaked into the body: {leaked}"


# ── the endpoint mutates nothing ─────────────────────────────────────
def test_endpoint_mutates_neither_the_journal_nor_any_state_file(
    tmp_path, monkeypatch
):
    """The read-only claim, checked against bytes on disk."""
    db = _isolate(tmp_path, monkeypatch)
    ks = tmp_path / "ks.json"
    perm = tmp_path / "perm.json"
    perm.write_text(json.dumps({"version": 1, "strategies": {"s": {}}}), encoding="utf-8")
    monkeypatch.setattr(tm, "TRADING_PERMISSION_CANDIDATES", (perm,))

    watched = [db, ks, perm]
    before = {p: _md5(p) for p in watched}

    em = _StubEM(_portfolio(_position(stop_loss=1.05), _position()))
    resp = _client(em).get("/api/monitor/trade-monitor?recent_limit=50")
    assert resp.status_code == 200

    after = {p: _md5(p) for p in watched}
    for path in watched:
        assert before[path] == after[path], f"{path.name} was modified by a GET"


def test_repeated_reads_are_byte_stable(tmp_path, monkeypatch):
    """A GET that drifts the files it reads would make the md5 check above
    a race rather than a guarantee."""
    db = _isolate(tmp_path, monkeypatch)
    before = _md5(db)
    for _ in range(3):
        _client(_StubEM(_portfolio(_position()))).get("/api/monitor/trade-monitor")
    assert _md5(db) == before


def test_missing_journal_degrades_instead_of_failing(tmp_path, monkeypatch):
    _isolate(tmp_path, monkeypatch, journal=False)
    monkeypatch.setattr(tm, "JOURNAL_CANDIDATES", (tmp_path / "absent.db",))

    resp = _client().get("/api/monitor/trade-monitor")
    assert resp.status_code == 200
    health = resp.json()["journal_health"]
    assert health["status"] == "missing"
    assert health["trades_count"] is None, (
        "an unread journal must not report a measured zero"
    )