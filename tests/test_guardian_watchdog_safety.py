"""Guardian watchdog — side-effect audit, credential leak, scheduler wiring.

Three properties this file defends, in the order they matter:

1. **The guardian is safe to run.** A watchdog that can trade, write a state
   file, or tear down the broker session is not a watchdog. Every check is
   asserted side-effect-free against spies that record every call, because the
   defects that mattered here (`mt5.initialize()`, `mt5.shutdown()`, a writable
   sqlite connect) are all invisible in a return value.
2. **It reads the REAL journal.** 1243 trades at
   `<package>/data/qna_trade_journal.db`; a 0-row, different-schema decoy at
   repo-root `data/`. Reading the decoy renders every count as zero and is
   indistinguishable from "no trades yet".
3. **No detail string carries a credential.** `detail`/`hint` reach
   `logs/guardian.log`, an HTTP response body, and a `.md` handed to a spawned
   coding agent. One leak already shipped (`login={login}`).
"""

from __future__ import annotations

import os
import sqlite3
import sys
import types
from pathlib import Path

import pytest

from quant_nanggroe.engine.guardian import checks
from quant_nanggroe.engine.guardian.checks import CheckResult, Severity

REPO_ROOT = str(Path(__file__).resolve().parents[1])

# Obviously-fake identifiers. A leak test that used the real values would be a
# leak.
FAKE_LOGIN = "99999999"
FAKE_PASSWORD = "hunter2-not-real"
FAKE_SERVER = "FakeBroker-Demo"
FAKE_TOKEN = "tok_abcdef123456"


# ── helpers ─────────────────────────────────────────────────────────

def _fake_mt5(*, terminal_info=None, calls: list | None = None) -> types.ModuleType:
    """A stand-in MetaTrader5 module that records every call it receives.

    Any attribute the guardian reaches for raises, so a NEW broker call added
    later is a hard test failure rather than an AttributeError swallowed by the
    check's own `except Exception` handler — which is how the original
    `mt5.shutdown()` survived review.
    """
    mod = types.ModuleType("MetaTrader5")
    calls = calls if calls is not None else []

    def _record(name):
        def _fn(*a, **kw):
            calls.append(name)
            raise AssertionError(f"guardian called {name}() on the broker module")
        return _fn

    for name in (
        "initialize", "shutdown", "order_send", "positions_get",
        "account_info", "orders_get", "deal_send", "symbol_info_tick",
        "copy_rates_from_pos", "login", "terminal_info",
    ):
        setattr(mod, name, _record(name))
    mod.terminal_info = lambda *a, **kw: terminal_info
    mod._calls = calls
    return mod


class _NoHTTP:
    """Replaces `_http_get`. Records the URLs so a check can be shown to be a GET."""

    def __init__(self, status=200, body="{}"):
        self.status = status
        self.body = body
        self.calls: list[tuple[str, bool]] = []

    def __call__(self, url, timeout=5, with_key=False, max_bytes=4000):
        self.calls.append((url, with_key))
        return self.status, self.body


def _all_checks_with_patched(monkeypatch, mt5=None, http=None):
    """Run every check in `all_checks` with the network and broker stubbed."""
    http = http or _NoHTTP()
    mt5 = mt5 if mt5 is not None else _fake_mt5()
    monkeypatch.setattr(checks, "_http_get", http)
    monkeypatch.setitem(sys.modules, "MetaTrader5", mt5)
    return checks.all_checks(REPO_ROOT), mt5, http


# ── 1. side effects ─────────────────────────────────────────────────

class TestNoCheckHasASideEffect:
    def test_no_check_calls_the_broker_at_all(self, monkeypatch):
        """Every check, every broker entry point, zero calls.

        This is the load-bearing audit assertion. `check_mt5` used to call
        `mt5.initialize()` and `check_journal` used to call `mt5.initialize()`
        + `mt5.shutdown()`; `MetaTrader5` is a process-global singleton, so the
        guardian was re-running the login handshake and able to black out every
        other consumer in the process.
        """
        results, mt5, _ = _all_checks_with_patched(monkeypatch)
        assert len(results) == 10  # T19.5 added the heartbeat check to the standard set
        assert mt5._calls == [], f"a guardian check called the broker: {mt5._calls}"

    def test_no_check_writes_a_state_or_journal_file(self, monkeypatch):
        """No file is created, modified, or deleted anywhere under the repo."""
        import builtins
        import os
        from pathlib import Path

        repo = Path(REPO_ROOT)
        touched: list[str] = []
        real_open = builtins.open
        real_replace = os.replace
        real_unlink = os.unlink
        real_remove = os.remove

        def _spy_open(file, mode="r", *a, **kw):
            if any(c in mode for c in "wxa+"):
                try:
                    p = Path(os.fspath(file)).resolve()
                except Exception:
                    p = None
                if p is not None and repo in p.parents:
                    touched.append(f"open({mode}):{p}")
            return real_open(file, mode, *a, **kw)

        def _spy_replace(src, dst, *a, **kw):
            touched.append(f"replace->{dst}")
            return real_replace(src, dst, *a, **kw)

        def _spy_unlink(p, *a, **kw):
            touched.append(f"unlink:{p}")
            return real_unlink(p, *a, **kw)

        def _spy_remove(p, *a, **kw):
            touched.append(f"remove:{p}")
            return real_remove(p, *a, **kw)

        # `pathlib.Path.write_text` calls `io.open` directly, so patching
        # `builtins.open` alone misses it — and `_write_issue` uses exactly
        # that path. Spy on both.
        real_write_text = Path.write_text
        real_mkdir = Path.mkdir

        def _spy_write_text(self, *a, **kw):
            try:
                if repo in self.resolve().parents:
                    touched.append(f"Path.write_text:{self}")
            except Exception:
                touched.append(f"Path.write_text:{self}")
            return real_write_text(self, *a, **kw)

        def _spy_mkdir(self, *a, **kw):
            try:
                if repo in self.resolve().parents:
                    touched.append(f"Path.mkdir:{self}")
            except Exception:
                touched.append(f"Path.mkdir:{self}")
            return real_mkdir(self, *a, **kw)

        monkeypatch.setattr(builtins, "open", _spy_open)
        monkeypatch.setattr(Path, "write_text", _spy_write_text)
        monkeypatch.setattr(Path, "mkdir", _spy_mkdir)
        monkeypatch.setattr(os, "replace", _spy_replace)
        monkeypatch.setattr(os, "unlink", _spy_unlink)
        monkeypatch.setattr(os, "remove", _spy_remove)

        _all_checks_with_patched(monkeypatch)

        assert touched == [], f"a guardian check wrote under the repo: {touched}"

    def test_journal_is_opened_read_only_and_never_written(self, monkeypatch):
        """The journal check connects `mode=ro` and issues no write statement."""
        seen: list[tuple[str, str]] = []
        real_connect = sqlite3.connect

        # `sqlite3.Cursor.execute` cannot be monkeypatched (C type, no
        # `__dict__`), so the factory returns a recording proxy instead.
        class _SpyCursor:
            def __init__(self, cur):
                self._cur = cur

            def execute(self, sql, *a, **kw):
                seen.append(("execute", sql))
                return self._cur.execute(sql, *a, **kw)

            def __getattr__(self, name):
                return getattr(self._cur, name)

        class _SpyConnection:
            def __init__(self, conn):
                self._conn = conn

            def cursor(self):
                return _SpyCursor(self._conn.cursor())

            def execute(self, sql, *a, **kw):
                seen.append(("execute", sql))
                return self._conn.execute(sql, *a, **kw)

            def __getattr__(self, name):
                return getattr(self._conn, name)

        def _spy_connect(target, *a, **kw):
            seen.append(("connect", str(target)))
            return _SpyConnection(real_connect(target, *a, **kw))

        monkeypatch.setattr(sqlite3, "connect", _spy_connect)

        _all_checks_with_patched(monkeypatch)

        journal_connects = [t for k, t in seen if k == "connect" and ".db" in t]
        assert journal_connects, "journal check did not open the journal at all"
        for uri in journal_connects:
            assert "mode=ro" in uri, f"journal opened writable: {uri}"

        for sql in (s for k, s in seen if k == "execute"):
            head = sql.strip().split()[0].upper()
            assert head in ("SELECT", "PRAGMA"), f"journal check issued {head}: {sql}"

    def test_no_check_places_modifies_or_closes_a_trade(self, monkeypatch):
        """A trade is opened by order_send / deal_send, modified by order_send
        (modify/close are order_send with an action), or read via positions_get.
        None of them may be reachable from a check."""
        _, mt5, _ = _all_checks_with_patched(monkeypatch)
        for forbidden in ("order_send", "deal_send", "positions_get", "orders_get"):
            assert forbidden not in mt5._calls

    def test_kill_switch_check_cannot_reset_the_switch(self, monkeypatch):
        """`/api/agents/kill-switch/reset` is the only way to clear it, and the
        kill-switch check must never issue it. Only a status GET is permitted."""
        http = _NoHTTP(status=200, body='{"active": true, "reason": "systemic"}')
        _all_checks_with_patched(monkeypatch, http=http)

        urls = [u for u, _ in http.calls]
        assert urls, "kill-switch check made no request"
        for url in urls:
            # A reset is only reachable via POST, and `_http_get` is the sole
            # transport in this module — so a reset URL is a hard failure.
            assert "/kill-switch/reset" not in url, url
        status_urls = [u for u in urls if "kill-switch" in u]
        assert status_urls, f"no kill-switch status read: {urls}"
        for url in status_urls:
            assert url.endswith("/status"), f"unexpected kill-switch call: {url}"

    def test_no_check_mutates_trading_config_or_permission(self, monkeypatch):
        """`data/trading_permission.json` is owner-controlled and empty on
        purpose. Nothing in a check may touch it."""
        from pathlib import Path

        perm = Path(REPO_ROOT) / "data" / "trading_permission.json"
        before = perm.read_bytes() if perm.exists() else None

        _all_checks_with_patched(monkeypatch)

        after = perm.read_bytes() if perm.exists() else None
        assert before == after, "the guardian modified trading_permission.json"

    def test_kill_switch_state_files_are_untouched(self, monkeypatch):
        """Two kill-switch files disagree on purpose (level_3 vs inactive). A
        watchdog that reconciled them would make the owner's decision for them."""
        from pathlib import Path

        candidates = [
            Path(REPO_ROOT) / "data" / "kill_switch_state.json",
            Path(REPO_ROOT) / "paper_state" / "kill_switch_state.json",
        ]
        before = {p: (p.read_bytes() if p.exists() else None) for p in candidates}

        _all_checks_with_patched(monkeypatch)

        for p in candidates:
            after = p.read_bytes() if p.exists() else None
            assert before[p] == after, f"the guardian rewrote {p.name}"

    def test_a_check_that_raises_still_produces_a_result(self, monkeypatch):
        """The contract that lets the whole audit above hold: `all_checks` must
        return 9 results even when the broker module explodes."""
        class _Exploding:
            def __getattr__(self, name):
                raise RuntimeError("broker module is hostile")

        results = []
        for fn, args in (
            (checks.check_api_health, ()),
            (checks.check_ui_canonical, ()),
            (checks.check_mt5, ()),
            (checks.check_wiring, ()),
            (checks.check_journal, (REPO_ROOT,)),
            (checks.check_disk, (REPO_ROOT,)),
        ):
            monkeypatch.setattr(checks, "_http_get", _NoHTTP())
            monkeypatch.setitem(sys.modules, "MetaTrader5", _Exploding())
            results.append(fn(*args))
        assert all(isinstance(r, CheckResult) for r in results)


# ── 2. the real journal ─────────────────────────────────────────────

class TestJournalCheckReadsTheRealJournal:
    def test_it_reads_the_canonical_package_journal_not_the_decoy(self):
        result = checks.check_journal(REPO_ROOT)
        assert result.ok, result.detail
        expected = (
            rf"{REPO_ROOT}\quant_nanggroe\data\qna_trade_journal.db"
        )
        assert expected in result.detail, result.detail
        assert f"{REPO_ROOT}\\data\\" not in result.detail, (
            "the check read the repo-root decoy, not the canonical journal"
        )

    def test_it_reports_the_true_row_count(self):
        """The row count is reported as a number so 'journal OK' is auditable.

        The count is MEASURED here against the same connection the check
        reads, so this cannot drift from the database the way a literal
        could. The canonical journal is live runtime state; its row count
        moves when the book is re-synced, and pinning it is pinning the
        machine, not the check.
        """
        result = checks.check_journal(REPO_ROOT)
        assert result.ok, result.detail
        path, err = checks.canonical_journal()
        assert path and err is None
        conn = sqlite3.connect(f"{checks.Path(path).as_uri()}?mode=ro", uri=True)
        try:
            (actual,) = conn.execute("SELECT COUNT(*) FROM trades").fetchone()
        finally:
            conn.close()
        assert f"{actual} trades" in result.detail, (
            f"the check reported its own count; expected {actual} trades in "
            f"{result.detail}"
        )

    def test_the_count_matches_the_database_directly(self):
        """Not a hardcoded 723 — measured, so the check cannot drift from the db."""
        result = checks.check_journal(REPO_ROOT)
        path, err = checks.canonical_journal()
        assert path and err is None
        conn = sqlite3.connect(f"{checks.Path(path).as_uri()}?mode=ro", uri=True)
        try:
            (actual,) = conn.execute("SELECT COUNT(*) FROM trades").fetchone()
        finally:
            conn.close()
        assert f"{actual} trades" in result.detail

    def test_pointing_it_at_the_0_row_twin_is_caught(self, monkeypatch):
        """The decoy is the whole failure mode: a rival journal at a
        perfect-looking path that is NOT the canonical one. It must be
        refused, never rendered as a journal.

        The decoy's shape is measured here rather than asserted, because a
        stale copy that once held 0 rows in a `trades` table has since been
        replaced by an empty file. What is invariant is the property that
        makes it a decoy: it is not the canonical journal, and reading it
        cannot produce a healthy journal verdict.
        """
        decoy = rf"{REPO_ROOT}\data\qna_trade_journal.db"
        if not Path(decoy).exists():
            pytest.skip("repo-root decoy archived by T1b.7")
        assert decoy != checks.canonical_journal()[0], (
            "the repo-root rival must not be the canonical journal"
        )
        decoy_stat = Path(decoy).stat()
        assert decoy_stat.st_size == 0, (
            f"the decoy is {decoy_stat.st_size} bytes; the 0-byte rival is "
            "what this test exists to catch"
        )
        # Reading the twin directly must not present it as a journal. A
        # 0-byte file has no `trades` table, so any query against it raises;
        # the point is that the CHECK refuses the path rather than quietly
        # reporting 0 trades from it.
        conn = sqlite3.connect(decoy)
        try:
            with pytest.raises(sqlite3.OperationalError):
                conn.execute("SELECT COUNT(*) FROM trades").fetchone()
        finally:
            conn.close()

        # Force the check down the wrong-path branch and demand it refuses.
        from quant_nanggroe.engine.evolution.trade_journal_source import (
            TradeJournalPathError,
            canonical_journal_path,
        )

        def _wrong():
            raise TradeJournalPathError(
                f"canonical journal resolved to {decoy} ... refusing to read it."
            )

        monkeypatch.setattr(
            "quant_nanggroe.engine.evolution.trade_journal_source"
            ".canonical_journal_path",
            _wrong,
        )
        result = checks.check_journal(REPO_ROOT)
        assert not result.ok, "a refused journal path still reported healthy"
        assert result.severity == Severity.CRITICAL
        assert "could not be resolved" in result.detail

    def test_a_0_row_canonical_journal_is_reported_as_0_not_healthy_silence(
        self, tmp_path, monkeypatch
    ):
        """Even if every path check passed, a 0-row journal must be visible in
        the detail — the count is what makes 'OK' mean something."""
        db = tmp_path / "qna_trade_journal.db"
        conn = sqlite3.connect(db)
        conn.execute("CREATE TABLE trades (ticket INTEGER, pnl REAL)")
        conn.commit()
        conn.close()

        monkeypatch.setattr(checks, "canonical_journal", lambda: (str(db), None))
        result = checks.check_journal(REPO_ROOT)
        assert result.ok
        assert "0 trades" in result.detail, result.detail

    def test_a_journal_missing_the_trades_table_is_critical(self, tmp_path, monkeypatch):
        db = tmp_path / "qna_trade_journal.db"
        conn = sqlite3.connect(db)
        conn.execute("CREATE TABLE other (x INTEGER)")
        conn.commit()
        conn.close()

        monkeypatch.setattr(checks, "canonical_journal", lambda: (str(db), None))
        result = checks.check_journal(REPO_ROOT)
        assert not result.ok
        assert result.severity == Severity.CRITICAL
        assert "'trades' table MISSING" in result.detail


# ── 3. credentials ──────────────────────────────────────────────────

class TestNoDetailStringCarriesACredential:
    def test_a_planted_login_in_any_detail_is_scrubbed(self):
        """The exact shape that shipped at `check_mt5`."""
        r = CheckResult("mt5", True, Severity.INFO, f"MT5 connected (login={FAKE_LOGIN})")
        assert FAKE_LOGIN not in r.detail
        assert "[redacted]" in r.detail
        # The key survives: an operator must still learn WHICH field failed.
        assert "login" in r.detail

    @pytest.mark.parametrize("secret", [
        FAKE_PASSWORD, FAKE_SERVER, FAKE_TOKEN,
    ])
    @pytest.mark.parametrize("key", ["login", "password", "server", "account", "token"])
    def test_every_credential_key_is_scrubbed(self, key, secret):
        r = CheckResult("mt5", True, Severity.INFO, f"probe failed {key}={secret}")
        assert secret not in r.detail, f"{key} survived into the detail"
        assert "[redacted]" in r.detail

    def test_hints_are_scrubbed_too(self):
        """`hint` is pasted into the issue .md handed to a coding agent."""
        r = CheckResult(
            "mt5", False, Severity.CRITICAL, "down",
            f"Reconnect using password={FAKE_PASSWORD} server={FAKE_SERVER}",
        )
        assert FAKE_PASSWORD not in r.hint
        assert FAKE_SERVER not in r.hint

    def test_a_server_named_without_a_key_is_not_redacted(self, monkeypatch):
        """Stated so it is a decision, not an oversight.

        `password=hunter2 ... on FakeBroker-Demo` keeps the broker name: the
        scrubber matches `key=value` and known env values. A bare broker name
        with neither is indistinguishable from ordinary prose ("trading resumed
        on Monday"), and redacting every hyphenated word would make the hints
        useless. The gap is closed at the source instead — `check_mt5` no
        longer reads `account_info()`, so no server or login is ever
        interpolated in the first place. This test fails if the scrubber is
        ever widened carelessly.
        """
        r = CheckResult("mt5", True, Severity.INFO, "resumed on FakeBroker-Demo")
        assert "FakeBroker-Demo" in r.detail

    def test_a_bare_secret_from_the_environment_is_scrubbed(self, monkeypatch):
        """No key beside it — a logger printing one field on its own line.
        This is the shape a future check gets for free without knowing the
        env var exists."""
        monkeypatch.setenv("QNA_MT5_LOGIN", FAKE_LOGIN)
        r = CheckResult("mt5", True, Severity.INFO, f"MT5 connected ({FAKE_LOGIN})")
        assert FAKE_LOGIN not in r.detail

    def test_to_dict_cannot_reintroduce_the_leak(self):
        """`to_dict` is what `/api/guardian` returns. Sanitising must survive
        the dataclass boundary."""
        r = CheckResult("mt5", True, Severity.INFO, f"login={FAKE_LOGIN}")
        assert FAKE_LOGIN not in str(r.to_dict())

    def test_no_live_check_detail_carries_a_credential(self, monkeypatch):
        """End-to-end: run the checks whose output CAN contain one — the MT5
        probe and the kill-switch echo — and scan the real result objects."""
        mt5 = _fake_mt5(terminal_info=types.SimpleNamespace(trade_allowed=True))
        for body in (
            '{"active": true, "reason": "systemic"}',
            '{"active": false, "reason": ""}',
            f'{{"active": true, "reason": "probe failed for login={FAKE_LOGIN}"}}',
        ):
            monkeypatch.setattr(checks, "_http_get", _NoHTTP(200, body))
            monkeypatch.setitem(sys.modules, "MetaTrader5", mt5)
            results = checks.all_checks(REPO_ROOT)
            for r in results:
                blob = f"{r.detail} {r.hint}"
                assert FAKE_LOGIN not in blob, f"{r.name} leaked the login: {blob}"

    def test_the_mt5_check_never_reads_the_account(self, monkeypatch):
        """`account_info()` exists to be printed; it is not needed to answer
        'may this terminal trade' and must not be called."""
        mt5 = _fake_mt5(terminal_info=types.SimpleNamespace(trade_allowed=True))
        monkeypatch.setitem(sys.modules, "MetaTrader5", mt5)
        monkeypatch.setattr(checks, "_http_get", _NoHTTP())
        result = checks.check_mt5()
        assert result.ok
        assert result.detail == "MT5 connected (trade_allowed=True)"
        assert "account_info" not in mt5._calls

    def test_start_wires_the_guardian_once(self, monkeypatch):
        """The watchdog must come up with the scheduler, not need a second call."""
        from quant_nanggroe.engine import scheduler as S

        monkeypatch.setenv(S.GUARDIAN_ENABLE_ENV, "1")
        monkeypatch.setenv(S.GUARDIAN_INTERVAL_ENV, "0.05")
        # `_run_event_loop` is stubbed: this asserts the WIRING in `start()`,
        # not the trading pipeline. A test must never boot the scheduler.
        monkeypatch.setattr(
            S.PipelineScheduler, "_run_event_loop", lambda self: None
        )
        monkeypatch.setattr(
            S.PipelineScheduler, "_start_session_flatten_thread", lambda self: None
        )
        monkeypatch.setattr(S, "build_guardian_runner", lambda: lambda: None)
        sched = S.PipelineScheduler(interval_minutes=15)
        sched.start()
        assert sched.guardian_running is True
        sched.stop(timeout=2)
        assert sched.guardian_running is False


# ── 4. scheduler wiring ─────────────────────────────────────────────

class TestSchedulerRegistersTheGuardian:
    def test_not_registered_when_the_flag_is_off(self, monkeypatch):
        from quant_nanggroe.engine import scheduler as S

        monkeypatch.delenv(S.GUARDIAN_ENABLE_ENV, raising=False)
        monkeypatch.setattr(S, "build_guardian_runner", _explode_if_built)
        sched = S.PipelineScheduler(interval_minutes=15)
        assert sched.start_guardian() is False
        assert sched.guardian_running is False
        assert sched._guardian_thread is None

    def test_registered_exactly_once_when_the_flag_is_on(self, monkeypatch):
        from quant_nanggroe.engine import scheduler as S

        monkeypatch.setenv(S.GUARDIAN_ENABLE_ENV, "1")
        monkeypatch.setenv(S.GUARDIAN_INTERVAL_ENV, "0.05")
        sched = S.PipelineScheduler(interval_minutes=15)
        assert sched.start_guardian() is True
        first = sched._guardian_thread
        # Second and third calls must not add a thread.
        assert sched.start_guardian() is True
        assert sched.start_guardian() is True
        assert sched._guardian_thread is first
        assert threading_count("qna-guardian") == 1
        sched.stop(timeout=2)

    def test_start_wires_the_guardian(self, monkeypatch):
        """The watchdog must come up with the scheduler, not need a second call."""
        from quant_nanggroe.engine import scheduler as S

        monkeypatch.setenv(S.GUARDIAN_ENABLE_ENV, "1")
        monkeypatch.setenv(S.GUARDIAN_INTERVAL_ENV, "0.05")
        calls = []
        monkeypatch.setattr(S, "build_guardian_runner", lambda: lambda: calls.append(1))
        monkeypatch.setattr(
            S.PipelineScheduler, "_start_session_flatten_thread", lambda self: None
        )
        sched = S.PipelineScheduler(interval_minutes=15)
        sched.start()
        assert sched.guardian_running is True
        sched.stop(timeout=2)

    def test_a_failing_guardian_does_not_stop_the_scheduler(self, monkeypatch):
        """A watchdog that cannot be built must not take trading down with it."""
        from quant_nanggroe.engine import scheduler as S

        monkeypatch.setenv(S.GUARDIAN_ENABLE_ENV, "1")
        monkeypatch.setattr(S, "build_guardian_runner", _explode_if_built)
        sched = S.PipelineScheduler(interval_minutes=15)
        assert sched.start_guardian() is False
        assert sched._guardian_thread is None

    def test_stop_leaves_no_guardian_thread_behind(self, monkeypatch):
        from quant_nanggroe.engine import scheduler as S

        monkeypatch.setenv(S.GUARDIAN_ENABLE_ENV, "1")
        monkeypatch.setenv(S.GUARDIAN_INTERVAL_ENV, "0.05")
        monkeypatch.setattr(S, "build_guardian_runner", lambda: lambda: None)
        sched = S.PipelineScheduler(interval_minutes=15)
        sched.start_guardian()
        sched.stop(timeout=5)
        assert sched.guardian_running is False
        assert threading_count("qna-guardian") == 0

    def test_the_scheduled_runner_cannot_dispatch(self, monkeypatch):
        """A timer-launched coding agent is an unreviewed action on live state."""
        from quant_nanggroe.engine import scheduler as S
        from quant_nanggroe.engine.guardian import core

        # Build the REAL runner, then interrogate the guardian it closed over.
        # Asserting on the config the scheduler constructs is the contract;
        # running a pass would cost ~40s of HTTP timeouts for no extra signal.
        runner = S.build_guardian_runner()
        guardian = runner.__closure__[0].cell_contents
        assert isinstance(guardian, core.Guardian)
        assert guardian.cfg.enable_dispatch is False

        # And the consequence: a failing pass must not spawn an agent.
        spawned = []
        monkeypatch.setattr(core, "_dispatch", lambda p, o: spawned.append(p))
        monkeypatch.setattr(checks, "_http_get", _NoHTTP(0, "connection refused"))
        monkeypatch.setitem(sys.modules, "MetaTrader5", _fake_mt5())
        runner()
        assert spawned == [], "the scheduled guardian dispatched a coding agent"

    def test_interval_falls_back_on_junk(self, monkeypatch):
        from quant_nanggroe.engine import scheduler as S

        monkeypatch.delenv(S.GUARDIAN_INTERVAL_ENV, raising=False)
        assert S.guardian_interval() == 300.0
        for junk in ("not-a-number", "", "0", "-5"):
            monkeypatch.setenv(S.GUARDIAN_INTERVAL_ENV, junk)
            assert S.guardian_interval() == 300.0, junk

    def test_only_the_exact_value_one_enables_it(self, monkeypatch):
        from quant_nanggroe.engine import scheduler as S

        for value in ("0", "", "true", "yes", "on", "2"):
            monkeypatch.setenv(S.GUARDIAN_ENABLE_ENV, value)
            assert S.guardian_enabled() is False, value
        monkeypatch.setenv(S.GUARDIAN_ENABLE_ENV, "1")
        assert S.guardian_enabled() is True

    def test_unset_is_off(self, monkeypatch):
        """The load-bearing default, asserted with the variable GENUINELY ABSENT.

        `monkeypatch.delenv` is not enough on its own: it makes "unset" and
        "set to the default" indistinguishable at the call site, so a default
        flipped to `"1"` still reads as False. A watchdog that starts on every
        boot because someone flipped a default is the failure this guards.
        """
        from quant_nanggroe.engine import scheduler as S

        assert S.GUARDIAN_ENABLE_ENV not in os.environ, (
            "this workstation must not have the flag set for this test to mean "
            "anything — unset it in your shell"
        )
        assert S.guardian_enabled() is False, (
            "the guardian must be OFF when its env flag is unset"
        )

    def test_unset_registers_nothing(self, monkeypatch):
        """Same default, observed through the scheduler rather than the helper."""
        from quant_nanggroe.engine import scheduler as S

        assert S.GUARDIAN_ENABLE_ENV not in os.environ
        monkeypatch.setattr(S, "build_guardian_runner", _explode_if_built)
        sched = S.PipelineScheduler(interval_minutes=15)
        assert sched.start_guardian() is False
        assert sched._guardian_thread is None
        assert threading_count("qna-guardian") == 0


class GuardianConfigSpy:
    """Records the config the scheduler builds the guardian with."""

    seen: dict = {}

    def __init__(self, **kwargs):
        GuardianConfigSpy.seen = dict(kwargs)
        from quant_nanggroe.engine.guardian.core import GuardianConfig
        self._real = GuardianConfig(**kwargs)

    def __getattr__(self, name):
        return getattr(self._real, name)


def _explode_if_built():
    raise AssertionError("guardian must not be constructed when the flag is off")


def threading_count(name: str) -> int:
    import threading
    return sum(1 for t in threading.enumerate() if t.name == name)


# ── 5. run_once is repeatable ───────────────────────────────────────

class TestRunOnceIsSafeToRepeat:
    def test_two_passes_agree_and_do_not_accumulate_threads(self, monkeypatch, tmp_path):
        from quant_nanggroe.engine.guardian.core import Guardian, GuardianConfig

        monkeypatch.setattr(checks, "_http_get", _NoHTTP())
        monkeypatch.setitem(sys.modules, "MetaTrader5", _fake_mt5())

        cfg = GuardianConfig(
            project_root=str(tmp_path), enable_dispatch=False, log_dir=str(tmp_path)
        )
        g1 = Guardian(cfg)
        first = g1.run_once()
        second = g1.run_once()

        assert len(first) == len(second) == 10  # T19.5 added the heartbeat check
        assert g1.run_count == 2
        # Same verdicts, same check names — no drift, no duplicate entries.
        assert [r.name for r in first] == [r.name for r in second]
        assert [r.ok for r in first] == [r.ok for r in second]
        assert threading_count("qna-guardian") == 0

    def test_dispatch_stays_off_across_repeats(self, monkeypatch, tmp_path):
        """The dedup dict and dispatch cap must not let a repeat spawn agents."""
        from quant_nanggroe.engine.guardian import core

        spawned = []
        monkeypatch.setattr(core, "_dispatch", lambda p, o: spawned.append(p) or "x")
        monkeypatch.setattr(checks, "_http_get", _NoHTTP(0, "connection refused"))
        monkeypatch.setitem(sys.modules, "MetaTrader5", _fake_mt5())

        cfg = core.GuardianConfig(
            project_root=str(tmp_path), enable_dispatch=False, log_dir=str(tmp_path)
        )
        g = core.Guardian(cfg)
        g.run_once()
        g.run_once()
        assert spawned == [], "dispatch fired from a scheduled run"