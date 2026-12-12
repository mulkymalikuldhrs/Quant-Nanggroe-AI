"""Risk equity must belong to an ACCOUNT, not to a process.

Before per-account scoping, `_persistence.get("risk:peak_equity")` was a FLAT
key. Peak equity, current equity and the drawdown high-water mark are facts
about one broker account, and two accounts of different size share none of
them -- so a large account running first wrote its peak and every smaller
account that started afterwards inherited it:

    account A (large)  writes risk:peak_equity = 1_000_000
    account B (small)  starts, restores peak = 1_000_000, equity = 2_000
                        -> drawdown = 99.8% -> constitutional veto
                        -> B cannot place a single trade

That is the same failure shape as the audit's recurring theme: a protection
that reads as present but produces the wrong verdict. Here the wrong verdict
is "this account is 99.8% underwater" when it is actually flat.

Asserted on OBSERVABLE state -- what a manager reports and what it writes --
never on key spelling.
"""
import pytest

from quant_nanggroe.engine.risk.manager import RiskManager


class _MemPersistence:
    """In-memory stand-in for the file-backed persistence backend.

    Not a mock of RiskManager's own logic -- it stores exactly what it is
    given and hands it back, so a key collision between two accounts is
    visible as a real value overwrite rather than hidden by stubbing.
    """

    def __init__(self):
        self.store = {}

    def get(self, key):
        return self.store.get(key)

    def set(self, key, value, ttl=None):
        self.store[key] = value
        return True

    def set_many(self, mapping, ttl=None):
        for k, v in mapping.items():
            self.store[k] = v
        return True

    def delete(self, key):
        self.store.pop(key, None)
        return True


def test_two_accounts_do_not_share_a_peak_equity():
    """THE defect: a large account must not poison a small one."""
    p = _MemPersistence()

    big = RiskManager(initial_equity=1_000_000.0, persistence=p, account="111")
    big.state.peak_equity = 1_000_000.0
    big.state.current_equity = 1_000_000.0
    big._save_state()

    small = RiskManager(initial_equity=2_000.0, persistence=p, account="222")

    assert small.state.peak_equity == 2_000.0, (
        f"account 222 inherited account 111's peak equity: "
        f"peak={small.state.peak_equity}. A large account running first makes "
        f"every later account look catastrophically underwater."
    )
    assert small.state.current_equity == 2_000.0


def test_two_accounts_do_not_share_the_drawdown_high_water_mark():
    """`_peak` is the monitor's own mark; sharing it is the visible harm."""
    p = _MemPersistence()

    big = RiskManager(initial_equity=1_000_000.0, persistence=p, account="111")
    big.drawdown_monitor.update(1_000_000.0)
    big._save_state()

    small = RiskManager(initial_equity=2_000.0, persistence=p, account="222")

    assert small.drawdown_monitor._peak == 2_000.0, (
        f"account 222 inherited the drawdown high-water mark: "
        f"_peak={small.drawdown_monitor._peak}"
    )


def test_pnl_counters_are_per_account():
    """Daily/weekly loss and trade counts are per-account facts too."""
    p = _MemPersistence()

    a = RiskManager(initial_equity=1_000.0, persistence=p, account="111")
    a.state.daily_pnl = -500.0
    a.state.weekly_pnl = -2_000.0
    a.state.trade_count_today = 9
    a._save_state()

    b = RiskManager(initial_equity=1_000.0, persistence=p, account="222")

    assert b.state.daily_pnl == 0.0, (
        f"account 222 inherited account 111's daily P&L: {b.state.daily_pnl}"
    )
    assert b.state.weekly_pnl == 0.0
    assert b.state.trade_count_today == 0


def test_the_same_account_resumes_across_restarts():
    """Scoping must not become amnesia."""
    p = _MemPersistence()

    first = RiskManager(initial_equity=1_000.0, persistence=p, account="111")
    first.state.peak_equity = 1_000.0
    first.state.current_equity = 750.0
    first.state.daily_pnl = -250.0
    first._save_state()

    resumed = RiskManager(initial_equity=1_000.0, persistence=p, account="111")

    assert resumed.state.current_equity == 750.0, (
        "an account must resume its own equity across a restart, or the "
        f"drawdown clock resets on every boot: got {resumed.state.current_equity}"
    )
    assert resumed.state.peak_equity == 1_000.0
    assert resumed.state.daily_pnl == -250.0


def test_an_unknown_account_keeps_the_historical_flat_key():
    """`None` means the identity is UNKNOWN, and unknown must not be renamed.

    A caller that has not resolved its login must land on the same keys the
    pre-scoping code wrote, so an existing install resumes exactly where it
    left off instead of starting from a constructor sentinel that reads as a
    clean book.
    """
    p = _MemPersistence()
    p.set("risk:peak_equity", 5_000.0)
    p.set("risk:current_equity", 4_000.0)

    unscoped = RiskManager(initial_equity=1_000.0, persistence=p)

    assert unscoped.state.peak_equity == 5_000.0, (
        "a manager with no account must still read the legacy flat key; got "
        f"{unscoped.state.peak_equity}"
    )
    unscoped._save_state()
    assert "risk:peak_equity" in p.store, (
        "an unscoped manager must keep writing the flat key -- writing a "
        "namespaced one would silently fork an install's state"
    )


def test_legacy_flat_state_is_adopted_once_by_a_new_account():
    """Scoping must not silently DISCARD the drawdown history either.

    Dropping the legacy peak would restart the drawdown clock at the
    constructor sentinel and report 0% drawdown on an account already 20%
    under water -- a clean-looking book on a losing one.
    """
    p = _MemPersistence()
    p.set("risk:peak_equity", 5_000.0)
    p.set("risk:current_equity", 4_000.0)
    p.set("risk:daily_pnl", -300.0)

    adopting = RiskManager(initial_equity=1_000.0, persistence=p, account="333")

    assert adopting.state.peak_equity == 5_000.0, (
        "a first run under scoping must adopt the existing flat record rather "
        f"than reset the drawdown clock; got peak={adopting.state.peak_equity}"
    )
    assert adopting.state.current_equity == 4_000.0
    assert adopting.state.daily_pnl == -300.0


def test_a_second_account_does_not_overwrite_the_adopting_accounts_record():
    """The legacy record stops being a shared parent once adopted."""
    p = _MemPersistence()
    p.set("risk:peak_equity", 5_000.0)
    p.set("risk:current_equity", 4_000.0)

    first_acquirer = RiskManager(initial_equity=1_000.0, persistence=p, account="333")
    first_acquirer._save_state()
    first_acquirer.state.peak_equity = 5_000.0
    first_acquirer._save_state()

    second_acquirer = RiskManager(initial_equity=2_000.0, persistence=p, account="444")
    second_acquirer.state.peak_equity = 2_000.0
    second_acquirer._save_state()

    reread = RiskManager(initial_equity=1_000.0, persistence=p, account="333")
    assert reread.state.peak_equity == 5_000.0, (
        "account 333's own record must survive account 444 writing; got "
        f"{reread.state.peak_equity}"
    )


def test_active_positions_are_never_adopted_across_accounts():
    """Positions belong to the account the broker reports.

    Inheriting another account's open positions would run this account's
    concentration and correlation checks against a book it does not hold --
    refusing trades against phantom exposure while real exposure goes
    unchecked.
    """
    p = _MemPersistence()
    p.set("risk:peak_equity", 5_000.0)
    p.set("risk:active_positions", ["XAUUSD", "EURUSD"])

    adopting = RiskManager(initial_equity=1_000.0, persistence=p, account="333")

    assert adopting.state.active_positions == [], (
        "open positions must not be inherited from another account's record; "
        f"got {adopting.state.active_positions}"
    )


def test_a_healthy_account_gets_the_same_verdict_as_a_lone_healthy_account():
    """The goal: one account being down must not make another look worse.

    This compares two accounts that are IDENTICAL except that A has taken a
    hit. If equity state were still shared, B would inherit A's daily P&L and
    the two verdicts would diverge for the wrong reason. Sector and exposure
    guards are identical on both sides, so any difference is real cross-account
    contamination.
    """
    p = _MemPersistence()
    a = RiskManager(initial_equity=1_000.0, persistence=p, account="111")
    b = RiskManager(initial_equity=1_000.0, persistence=p, account="222")
    for rm in (a, b):
        rm._sync_realized_pnl = lambda: None
        rm._pnl_sync_stale = False

    # A takes a catastrophic hit and persists it BEFORE B ever runs a check.
    a.state.daily_pnl = -900.0
    a._save_state()

    args = dict(symbol="AAPL", direction="buy", lot_size=0.0001, entry=100.0,
                stop_loss=99.9, account_balance=1_000.0,
                daily_pnl_pct=0.0, weekly_pnl_pct=0.0)
    b_verdict = b.check_trade(**args)

    # B's own reported P&L must be untouched by A's loss.
    assert b.state.daily_pnl == 0.0, (
        f"account 222 reports account 111's daily P&L: {b.state.daily_pnl}"
    )
    assert b_verdict.get("verdict") != "VETOED" or         "daily" not in str(b_verdict.get("reason")).lower() + str(b_verdict.get("violations")), (
        "B must not be vetoed on a daily-loss ground caused by A; got " + repr(b_verdict)
    )



@pytest.mark.parametrize("account", [None, "", "   "])
def test_blank_account_treats_identity_as_unknown(account):
    """Empty/whitespace is UNKNOWN, not a distinct namespace."""
    p = _MemPersistence()
    rm = RiskManager(initial_equity=1_000.0, persistence=p, account=account)
    rm._save_state()
    assert "risk:peak_equity" in p.store, (
        f"account={account!r} must resolve to the flat key, not a per-blank "
        f"namespace; keys were {sorted(p.store)}"
    )
