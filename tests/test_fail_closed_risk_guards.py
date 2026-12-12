"""A guard that cannot be evaluated must BLOCK, never permit.

Six guards in the risk stack were written so that a value or condition that
could not be measured produced the permissive answer:

  1. ``RiskEnforcer.is_kill_switch_triggered`` swallowed every exception and
     fell through to ``return False`` — and ``False`` means "trading allowed".
  2. ``float(x or 0.0)`` did not neutralise NaN (``float('nan')`` is truthy),
     so a NaN drawdown or margin level made ``nan >= 0.10`` and
     ``0.0 < nan < 200.0`` both False — two constitutional vetoes that could
     never fire.
  3. ``check_trade`` read ``kill_switch.is_active`` (in-memory only) instead of
     the reconciled ``can_trade()``, so it could approve on stale cross-process
     state.
  4. The portfolio CVaR veto needed 30 returns that only the daemon ever fed.
  5. The risk-limit hot-reload chain swallowed every failure.
  6. The live drawdown feed was wrapped in ``except: pass``.

Each test below drives the real guard with the pathological input and asserts
the answer is a refusal. None of them reach a broker: MetaTrader5 is stubbed at
``sys.modules`` everywhere it is read, and no stub ever calls into MT5.
"""

from __future__ import annotations

import json
import math
import sys
import types
from datetime import datetime, timezone

import pytest

from quant_nanggroe.engine.risk.drawdown import DrawdownMonitor
from quant_nanggroe.engine.risk.kill_switch import (
    KillSwitch,
    KillSwitchLevel,
    KillSwitchStatus,
)
from quant_nanggroe.engine.risk.manager import RiskManager
from quant_nanggroe.engine_production_bridge import RiskEnforcer

# ── Fixtures / helpers ───────────────────────────────────────────────────


class _StubAccount:
    """A broker ``account_info()`` result whose fields the test controls."""

    def __init__(self, equity, margin_level):
        self.equity = equity
        self.margin_level = margin_level


class _DealsHandle:
    """Stub broker handle: an empty deal history, which is a successful read."""

    def history_deals_get(self, *_args):
        return []


def _install_mt5_stub(monkeypatch, account) -> None:
    """Put a MetaTrader5 stub in sys.modules that returns `account`.

    The real module opens a live session on ``initialize``; a stub cannot, so
    no test in this file can reach a live account.
    """
    stub = types.ModuleType("MetaTrader5")
    stub.account_info = lambda *a, **k: account
    stub.__version__ = "0.0.0-stub"
    monkeypatch.setitem(sys.modules, "MetaTrader5", stub)


@pytest.fixture(autouse=True)
def isolated_kill_switch_file(tmp_path, monkeypatch):
    """Keep every KillSwitch off the repo's shared state file."""
    monkeypatch.setenv("QNA_KILL_SWITCH_STATE_FILE", str(tmp_path / "ks_state.json"))


def _manager(monkeypatch, account: _StubAccount) -> RiskManager:
    """A RiskManager whose sync succeeds carrying exactly `account`'s numbers.

    No MT5 handle is attached, so the real _sync_realized_pnl would flag the
    sync stale and check_trade would stop at PNL_SYNC_STALE before reaching
    the guards under test. Standing in for a *successful* sync keeps each test
    pointed at the guard it is actually about.
    """
    rm = RiskManager()

    def _seed():
        rm.state.current_equity = account.equity
        rm.state.margin_level = account.margin_level
        rm.state.daily_pnl = 0.0
        rm.state.weekly_pnl = 0.0
        rm.state.trade_count_today = 0
        rm.state.trade_count_week = 0
        rm._pnl_sync_stale = False

    monkeypatch.setattr(rm, "_sync_realized_pnl", _seed, raising=True)
    return rm


def _trade(rm: RiskManager, **overrides) -> dict:
    kwargs = dict(
        symbol="EURUSD",
        direction="BUY",
        lot_size=0.01,
        entry=1.1000,
        stop_loss=1.0900,
        account_balance=10_000.0,
    )
    kwargs.update(overrides)
    return rm.check_trade(**kwargs)


def _enforcer_with(kill_switch, drawdown) -> RiskEnforcer:
    """A RiskEnforcer without running __init__ (which would wire real engines)."""
    enforcer = RiskEnforcer.__new__(RiskEnforcer)
    enforcer.db = None
    enforcer._kill_switch = kill_switch
    enforcer._drawdown = drawdown
    enforcer._sizer = None
    enforcer._daily_pnl = 0.0
    enforcer._weekly_pnl = 0.0
    return enforcer


# ── Finding 2: NaN / Inf defeat two constitutional vetoes ─────────────────


def test_nan_drawdown_vetoes_instead_of_being_treated_as_zero(monkeypatch):
    """`float('nan') or 0.0` is nan, so `nan >= 0.10` was False.

    A NaN drawdown is an UNMEASURED drawdown. Permitting the order would be
    exactly the false-confidence failure the house rule forbids.
    """
    rm = _manager(monkeypatch, _StubAccount(equity=10_000.0, margin_level=500.0))
    monkeypatch.setattr(
        type(rm.drawdown_monitor), "current_drawdown",
        property(lambda self: float("nan")), raising=True,
    )

    out = _trade(rm)

    assert out["verdict"] == "VETOED", out
    assert out["reason"].startswith("MAX_DRAWDOWN_BREACHED"), out
    assert "non-finite" in out["reason"]


def test_infinite_drawdown_vetoes_too(monkeypatch):
    """+Inf drawdown would also slip past a plain `>=` comparison."""
    rm = _manager(monkeypatch, _StubAccount(equity=10_000.0, margin_level=500.0))
    monkeypatch.setattr(
        type(rm.drawdown_monitor), "current_drawdown",
        property(lambda self: float("inf")), raising=True,
    )

    out = _trade(rm)

    assert out["verdict"] == "VETOED", out
    assert out["reason"].startswith("MAX_DRAWDOWN_BREACHED"), out


def test_nan_margin_level_vetoes_instead_of_being_treated_as_zero(monkeypatch):
    """`0.0 < nan < 200.0` is False, so the margin veto never fired on NaN.

    The margin floor is a leverage brake. A NaN reading is not evidence that
    leverage is healthy; it is an absent measurement.
    """
    rm = _manager(monkeypatch, _StubAccount(equity=10_000.0, margin_level=float("nan")))

    out = _trade(rm)

    assert out["verdict"] == "VETOED", out
    assert out["reason"] == "MARGIN_LEVEL_UNUSABLE", out


def test_infinite_margin_level_vetoes_too(monkeypatch):
    """+Inf is > 200.0, so the banded comparison passed it. Not a healthy read."""
    rm = _manager(monkeypatch, _StubAccount(equity=10_000.0, margin_level=float("inf")))

    out = _trade(rm)

    assert out["verdict"] == "VETOED", out
    assert out["reason"] == "MARGIN_LEVEL_UNUSABLE", out


def test_unknown_margin_zero_still_allows_and_low_margin_still_vetoes(monkeypatch):
    """The fix must not turn 'no broker read' into a blanket halt.

    0.0 means unknown (broker blindness is already a hard veto upstream), and
    a genuinely low reading must still trip MARGIN_LEVEL_LOW.
    """
    rm_unknown = _manager(monkeypatch, _StubAccount(equity=10_000.0, margin_level=0.0))
    assert _trade(rm_unknown)["verdict"] != "VETOED"

    rm_low = _manager(monkeypatch, _StubAccount(equity=10_000.0, margin_level=150.0))
    assert _trade(rm_low)["reason"] == "MARGIN_LEVEL_LOW"


def test_drawdown_breach_permits_a_risk_reducing_close(monkeypatch):
    """A breached drawdown must halt NEW risk, not trap the operator inside it.

    The breach still activates LEVEL_3 before the close is allowed, so the
    systemic halt and the exit are not in conflict.
    """
    rm = _manager(monkeypatch, _StubAccount(equity=10_000.0, margin_level=500.0))
    monkeypatch.setattr(
        type(rm.drawdown_monitor), "current_drawdown",
        property(lambda self: 0.25), raising=True,
    )

    out = _trade(rm, direction="SELL", risk_reducing=True)

    assert out["verdict"] == "APPROVED", out
    assert rm.kill_switch.current_level is KillSwitchLevel.LEVEL_3, (
        "the drawdown breach was not recorded because the order was a close"
    )


def test_low_margin_permits_a_risk_reducing_close(monkeypatch):
    rm = _manager(monkeypatch, _StubAccount(equity=10_000.0, margin_level=150.0))

    out = _trade(rm, direction="SELL", risk_reducing=True)

    assert out["verdict"] == "APPROVED", out


def test_portfolio_cvar_high_permits_a_risk_reducing_close(monkeypatch):
    rm = _manager(monkeypatch, _StubAccount(equity=1_000.0, margin_level=500.0))
    equity = 100_000.0
    for _ in range(40):
        rm._record_equity_observation(equity)
        equity *= 0.90

    out = _trade(rm, direction="SELL", risk_reducing=True)

    assert out["verdict"] == "APPROVED", out


def test_nan_broker_equity_is_never_stored_in_state(monkeypatch):
    """The assignment site is guarded too, not just the read site.

    A NaN written into state is a landmine: it survives every later read and
    silently disables the veto at the next gate.
    """
    _install_mt5_stub(monkeypatch, _StubAccount(float("nan"), float("nan")))

    rm = RiskManager()
    rm.set_broker_handle(_DealsHandle())
    rm._sync_realized_pnl()

    assert math.isfinite(rm.state.current_equity), rm.state.current_equity
    assert math.isfinite(rm.state.margin_level), rm.state.margin_level
    assert rm._pnl_sync_stale is False  # the deals read still succeeded


def test_finite_broker_equity_is_still_stored(monkeypatch):
    """The non-finite guard must not throw away a good broker reading."""
    _install_mt5_stub(monkeypatch, _StubAccount(9_500.0, 350.0))

    rm = RiskManager()
    rm.set_broker_handle(_DealsHandle())
    rm._sync_realized_pnl()

    assert rm.state.current_equity == 9_500.0
    assert rm.state.margin_level == 350.0


# ── Finding 1: the bridge kill switch fails open ─────────────────────────


def test_bridge_kill_switch_blocks_when_check_raises():
    """A raising check must block. It used to `except: pass` -> return False."""
    # A bare object: every attribute access raises, exactly as a broken
    # broker read would.
    enforcer = _enforcer_with(kill_switch=object(), drawdown=object())

    assert enforcer.is_kill_switch_triggered() is True


def test_bridge_kill_switch_blocks_when_no_switch_is_wired():
    """No KillSwitch object means nothing is enforcing the halt."""
    assert _enforcer_with(kill_switch=None, drawdown=None).is_kill_switch_triggered() is True


def test_bridge_kill_switch_blocks_on_non_finite_drawdown():
    """A NaN drawdown reaches check_auto_activate, where `nan >= threshold`
    is False — the drawdown trigger would silently never fire."""
    enforcer = _enforcer_with(
        kill_switch=KillSwitch(),
        drawdown=DrawdownMonitor(max_drawdown=0.15, initial_equity=10_000.0),
    )
    enforcer._drawdown.get_status = lambda: {"current_drawdown": "nan"}

    assert enforcer.is_kill_switch_triggered() is True


def test_bridge_kill_switch_actually_evaluates_a_healthy_account():
    """The P&L basis must be read from an attribute that exists.

    This check read ``DrawdownMonitor._initial_equity``, which the class never
    defined — so it raised AttributeError on every single call, and the
    `except Exception: pass` reported "not triggered" every time. A guard that
    is armed in source and dead in practice. Before this fix the call below
    returned True (the blanket "cannot evaluate -> block"); it must now report
    a genuinely healthy account as unblocked.
    """
    enforcer = _enforcer_with(
        kill_switch=KillSwitch(),
        drawdown=DrawdownMonitor(max_drawdown=0.15, initial_equity=10_000.0),
    )

    assert enforcer.is_kill_switch_triggered() is False
    enforcer.assert_can_trade()  # must not raise


def test_bridge_kill_switch_blocks_on_a_real_drawdown_breach():
    """Having repaired the basis, the drawdown trigger must actually fire.

    40% off peak is far past any configured drawdown threshold; if this still
    reported "not triggered", the repair would be cosmetic.
    """
    enforcer = _enforcer_with(
        kill_switch=KillSwitch(),
        drawdown=DrawdownMonitor(max_drawdown=0.15, initial_equity=10_000.0),
    )
    enforcer._drawdown.update(6_000.0)   # -40% from the 10k peak

    assert enforcer.is_kill_switch_triggered() is True


def test_bridge_assert_can_trade_raises_when_unevaluable():
    """The fail-closed enforcement API must not be inert."""
    enforcer = _enforcer_with(kill_switch=None, drawdown=None)

    with pytest.raises(RuntimeError, match="KILL_SWITCH_ACTIVE"):
        enforcer.assert_can_trade()


def test_bridge_assert_can_trade_raises_when_switch_is_active():
    active = KillSwitch()
    active._status = KillSwitchStatus.ACTIVE
    active._current_level = KillSwitchLevel.LEVEL_2
    enforcer = _enforcer_with(kill_switch=active, drawdown=None)

    with pytest.raises(RuntimeError, match="KILL_SWITCH_ACTIVE"):
        enforcer.assert_can_trade()


def test_bridge_check_trade_allowed_reports_veto_when_unevaluable():
    """The dict-returning sibling must not report APPROVED on a broken check."""
    allowed = _enforcer_with(kill_switch=None, drawdown=None).check_trade_allowed()
    assert allowed["verdict"] == "VETOED"


# ── Finding 3: check_trade must reconcile cross-process kill-switch truth ──


def test_check_trade_reads_cross_process_kill_switch_and_exempts_a_close(tmp_path, monkeypatch):
    """In-memory state says INACTIVE; the shared file says ACTIVE.

    This is the API path: no MT5 handle is attached, so the only reconcile in
    check_trade — the incidental one riding in on
    ``_sync_realized_pnl -> _auto_check_kill_switch -> _ensure_reconciled`` —
    is skipped entirely. `can_trade()` itself reconciles, so a NEW position is
    refused on the other process's halt. A close must still pass: refusing to
    exit converts a bounded loss into an unbounded one.
    """
    state_file = tmp_path / "shared_ks.json"
    monkeypatch.setenv("QNA_KILL_SWITCH_STATE_FILE", str(state_file))

    rm = _manager(monkeypatch, _StubAccount(equity=10_000.0, margin_level=500.0))

    # Another process halts the account after rm already holds its own switch.
    state_file.write_text(json.dumps({
        "status": "active",
        "current_level": "level_2",
        "activated_at": datetime.now(timezone.utc).isoformat(),
        "reason": "halted by another worker",
    }), encoding="utf-8")

    assert rm.kill_switch.is_active is False, "precondition: memory says INACTIVE"
    assert rm._mt5_handle is None, "precondition: no broker handle (API path)"

    opened = _trade(rm, direction="BUY", risk_reducing=False)
    assert opened["verdict"] == "VETOED", opened
    assert opened["reason"] == "KILL_SWITCH_ACTIVE", opened

    closed = _trade(rm, direction="SELL", risk_reducing=True)
    assert closed["verdict"] == "APPROVED", (
        f"a close was refused because another process halted trading: {closed}"
    )


def test_unreadable_kill_switch_still_blocks_a_risk_reducing_order(monkeypatch):
    """An unreadable switch is structural, not a market-state veto.

    If the level cannot be read we cannot even prove the account is below
    LEVEL_3, so a close is refused rather than guessed.
    """
    rm = _manager(monkeypatch, _StubAccount(equity=10_000.0, margin_level=500.0))

    def _boom():
        raise RuntimeError("shared state file unreadable")

    monkeypatch.setattr(rm.kill_switch, "can_trade", _boom, raising=True)

    out = _trade(rm, direction="SELL", risk_reducing=True)

    assert out["verdict"] == "VETOED", out
    assert out["reason"] == "KILL_SWITCH_ACTIVE", out


def test_check_trade_blocks_when_the_kill_switch_cannot_be_evaluated(monkeypatch):
    """A kill switch that raises is not a kill switch that says 'go'."""
    rm = _manager(monkeypatch, _StubAccount(equity=10_000.0, margin_level=500.0))

    def _boom():
        raise RuntimeError("shared state file unreadable")

    monkeypatch.setattr(rm.kill_switch, "can_trade", _boom, raising=True)

    out = _trade(rm)

    assert out["verdict"] == "VETOED", out
    assert out["reason"] == "KILL_SWITCH_ACTIVE", out


# ── Finding 4: the portfolio CVaR veto is starved on the API path ────────


def test_api_path_feeds_the_portfolio_return_series():
    """feed_portfolio_returns had exactly one caller: the daemon.

    A fresh RiskManager therefore had len(_portfolio_returns) == 0 and the
    `>= 30` gate was permanently False outside the daemon — an armed-looking
    veto that could never fire.
    """
    rm = RiskManager()
    assert len(rm._portfolio_returns) == 0, "precondition: fresh manager"

    equity = 10_000.0
    for _ in range(40):
        rm._record_equity_observation(equity)
        equity *= 0.95   # a sustained 5% daily decline

    assert len(rm._portfolio_returns) >= 30, rm._portfolio_returns


def test_repeated_identical_equity_does_not_pad_the_series_with_fake_returns():
    """Padding the window with synthetic 0.0 returns shrinks measured CVaR
    toward 'no risk' — the veto would be starved by the very act of feeding it."""
    rm = RiskManager()

    for _ in range(40):
        rm._record_equity_observation(10_000.0)

    assert rm._portfolio_returns == []


def test_non_finite_equity_never_reaches_the_return_series():
    """NaN in the return series makes every ordered comparison False — the
    CVaR veto it feeds would silently stop firing."""
    rm = RiskManager()

    rm._record_equity_observation(10_000.0)
    rm._record_equity_observation(float("nan"))
    rm._record_equity_observation(float("inf"))

    assert rm._portfolio_returns == []


def test_position_modification_vetoes_on_a_non_finite_drawdown():
    """An unmeasurable drawdown must not authorise stop-loss relocation.

    ``can_modify_position`` is the SLTP trail path: ``hedge_fund/portfolio/
    main.py`` calls it immediately before ``mt5.order_send
    (TRADE_ACTION_SLTP)``. It used ``float(dd or 0.0)``, which does not
    neutralise NaN — ``float('nan')`` is truthy, so NaN survived and
    ``nan >= 0.10`` is False. The gate could not fire.

    ``check_trade`` was hardened against exactly this idiom; this call site was
    not. Non-finite means "not measured", and not-measured must not permit.
    """
    rm = RiskManager()

    for bad in (float("nan"), float("inf"), float("-inf")):
        rm.drawdown_monitor._peak = 1_000.0
        rm.drawdown_monitor._current_equity = bad

        out = rm.can_modify_position("XAUUSD.vx")

        assert out["verdict"] == "VETOED", (
            f"drawdown {bad!r} must not permit position modification; got {out}"
        )
        assert out["reason"].startswith("MAX_DRAWDOWN_BREACHED"), out


def test_position_modification_still_permits_on_a_measurable_healthy_book():
    """The veto must not fire on a real, low drawdown — fail-closed must not
    become refuse-everything."""
    rm = RiskManager()
    rm.drawdown_monitor._peak = 1_000.0
    rm.drawdown_monitor._current_equity = 980.0   # 2% drawdown, under the 10% cap

    out = rm.can_modify_position("XAUUSD.vx")

    assert out["verdict"] == "APPROVED", out


def test_drawdown_peak_survives_a_restart():
    """A restart must not forget the peak the constitutional veto reads.

    ``DrawdownMonitor`` held its peak only in memory. A fresh monitor starts
    at the 1_000_000.0 sentinel and re-baselines to the first real equity, so
    after any crash or redeploy the 10% veto reported 0% drawdown — the loss it
    exists to prevent had already happened, and the system re-permitted trading.
    """
    from quant_nanggroe.engine.persistence import MemoryBackend

    store = MemoryBackend()

    before = RiskManager(persistence=store)
    before.drawdown_monitor.update(5_000.0)    # peak
    before.drawdown_monitor.update(4_500.0)    # 10% drawdown -> at the limit
    assert before.drawdown_monitor.current_drawdown >= 0.10
    before._save_state()

    after = RiskManager(persistence=store)

    assert after.drawdown_monitor._peak == 5_000.0, (
        "peak equity was not restored — the veto would re-baseline to "
        f"{after.drawdown_monitor._peak} and report 0% drawdown after a restart"
    )
    assert after.drawdown_monitor.current_drawdown >= 0.10, (
        "restored drawdown is "
        f"{after.drawdown_monitor.current_drawdown:.4f}; the restart forgot the loss"
    )
    assert after.drawdown_monitor.is_breached is True


def test_restored_peak_is_not_discarded_by_the_next_update():
    """The first-update re-baseline must not wipe a restored peak.

    ``update()`` re-baselines once when the monitor was constructed from the
    sentinel. A restored peak is a real measurement, so the first equity print
    after a restart must be measured against it, not replace it.
    """
    from quant_nanggroe.engine.persistence import MemoryBackend

    store = MemoryBackend()
    before = RiskManager(persistence=store)
    before.drawdown_monitor.update(5_000.0)
    before.drawdown_monitor.update(4_200.0)    # 16% drawdown
    before._save_state()

    after = RiskManager(persistence=store)
    after.drawdown_monitor.update(4_200.0)      # same equity, next tick

    assert after.drawdown_monitor._peak == 5_000.0, "re-baseline discarded a restored peak"
    assert after.drawdown_monitor.current_drawdown >= 0.10


def test_missing_or_malformed_snapshot_is_refused_not_guessed():
    """A corrupt persistence entry must not silently become a peak equity."""
    dm = DrawdownMonitor()

    assert dm.restore(None) is False
    assert dm.restore({"not": "a snapshot"}) is False
    assert dm.restore({"peak_equity": float("nan")}) is False
    assert dm.restore({"peak_equity": -5.0}) is False
    assert dm.restore({"peak_equity": "garbage"}) is False

    # Refusing must leave the monitor on its existing values.
    assert dm._peak == 1_000_000.0


def test_portfolio_cvar_veto_fires_on_a_sustained_drawdown_series(monkeypatch):
    """End to end: 40 days of -10% must trip the 1% CVaR budget.

    This proves the gate is reachable from check_trade, not merely fed.
    """
    rm = _manager(monkeypatch, _StubAccount(equity=1_000.0, margin_level=500.0))
    equity = 100_000.0
    for _ in range(40):
        rm._record_equity_observation(equity)
        equity *= 0.90   # -10% a day

    out = _trade(rm)

    assert out["verdict"] == "VETOED", out
    assert out["reason"].startswith("PORTFOLIO_CVAR_HIGH"), out


def test_a_short_return_series_does_not_veto(monkeypatch):
    """The gate still needs a real sample; a short series must not halt."""
    rm = _manager(monkeypatch, _StubAccount(equity=10_000.0, margin_level=500.0))
    equity = 10_000.0
    for _ in range(10):
        rm._record_equity_observation(equity)
        equity *= 0.95

    assert _trade(rm)["verdict"] == "APPROVED"


# ── Finding 5: hot-reload failures must be diagnosable ───────────────────


def test_failed_risk_constant_reload_is_logged_not_swallowed(monkeypatch, caplog):
    """A swallowed reload is how the UI overrides shipped as 'NEVER apply'."""
    import quant_nanggroe.engine.risk.constants as rc

    def _boom():
        raise RuntimeError("config file unreadable")

    monkeypatch.setattr(rc, "reload_risk_constants", _boom, raising=True)
    rm = _manager(monkeypatch, _StubAccount(equity=10_000.0, margin_level=500.0))

    with caplog.at_level("ERROR", logger="quant_nanggroe.engine.risk.manager"):
        _trade(rm)

    messages = " ".join(r.getMessage() for r in caplog.records)
    assert "hot-reload FAILED" in messages, messages
    assert "NOT being applied" in messages, messages


def test_failed_effective_config_load_is_logged_with_the_symbol(monkeypatch, caplog):
    """The per-symbol stage names the symbol, so 'why isn't my limit applying'
    is answerable from the log alone."""
    import quant_nanggroe.engine.risk.manager as manager_module

    def _boom(**_kwargs):
        raise RuntimeError("no route module")

    monkeypatch.setattr(manager_module, "load_effective_risk_config", _boom, raising=True)
    rm = _manager(monkeypatch, _StubAccount(equity=10_000.0, margin_level=500.0))

    with caplog.at_level("ERROR", logger="quant_nanggroe.engine.risk.manager"):
        _trade(rm, symbol="GBPJPY")

    messages = " ".join(r.getMessage() for r in caplog.records)
    assert "Effective per-symbol/per-strategy risk config unavailable" in messages, messages
    assert "GBPJPY" in messages, messages


# ── Finding 6: the live drawdown feed must fail closed ───────────────────


def _manager_with_broken_drawdown(monkeypatch) -> RiskManager:
    _install_mt5_stub(monkeypatch, _StubAccount(10_000.0, 500.0))
    rm = RiskManager()
    rm.set_broker_handle(_DealsHandle())

    def _boom(_equity):
        raise RuntimeError("monitor offline")

    monkeypatch.setattr(rm.drawdown_monitor, "update", _boom, raising=True)
    return rm


def test_failed_drawdown_feed_marks_the_sync_stale_and_logs_critical(monkeypatch, caplog):
    """If the drawdown feed fails, drawdown stays at its stale value and the
    next order would be judged against a figure that was never measured.

    That is worse than having no veto: it reads as a healthy 0% drawdown.
    """
    rm = _manager_with_broken_drawdown(monkeypatch)

    with caplog.at_level("CRITICAL", logger="quant_nanggroe.engine.risk.manager"):
        rm._sync_realized_pnl()

    assert rm._pnl_sync_stale is True
    messages = " ".join(r.getMessage() for r in caplog.records)
    assert "DrawdownMonitor.update failed" in messages, messages
    assert "never measured" in messages, messages


def test_failed_drawdown_feed_blocks_the_next_new_risk_trade(monkeypatch):
    """The consequence a trader feels: the order is refused, not approved."""
    rm = _manager_with_broken_drawdown(monkeypatch)

    out = _trade(rm)

    assert out["verdict"] == "VETOED", out
    assert out["reason"] == "PNL_SYNC_STALE", out


def test_healthy_drawdown_feed_leaves_the_sync_fresh(monkeypatch):
    """The fail-closed path must not fire on a working monitor."""
    _install_mt5_stub(monkeypatch, _StubAccount(10_000.0, 500.0))
    rm = RiskManager()
    rm.set_broker_handle(_DealsHandle())

    rm._sync_realized_pnl()

    assert rm._pnl_sync_stale is False
    assert rm._equity_observations  # the CVaR series is fed on the live path too