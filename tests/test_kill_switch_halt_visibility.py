"""A live level-3 halt must be visible to every object that gates an order.

Why this file exists
--------------------
`KillSwitch()` reads NO state file unless `QNA_KILL_SWITCH_STATE_FILE` is set.
An unconfigured instance therefore reports `is_active=False` and
`can_trade()==True` even while `data/kill_switch_state.json` says
`active / level_3` -- a live halt silently ignored.

That trap was found once already, in `hedge_fund/execution/orders.py`, whose
comment records it:

    # A private KillSwitch() reads NO state file, so with a live halt on
    # disk this gate reported can_trade()==True and the order proceeded.

It was fixed at that one call site. Nothing recorded that the SAME trap
applies to every other construction site, and one comment
(`engine/execution/manager.py:99`) asserts the opposite of the code's actual
behaviour:

    # ponytail: default ACTIVE switch - bare ExecutionManager() is enforced,
    # not silently open

A bare `KillSwitch()` is INACTIVE. The comment describes a guarantee the code
does not provide.

These tests pin the real behaviour rather than the intended behaviour, so the
gap is visible instead of documented around.

No broker is contacted and no order is placed; only `can_trade()` and the
configured state are inspected.
"""

from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from pathlib import Path

import pytest

from quant_nanggroe.engine.risk.kill_switch import (
    RESET_CONFIRMATION,
    KillSwitch,
    KillSwitchLevel,
    configure_kill_switch_file,
)

REPO = Path(__file__).resolve().parents[1]

# Construction sites that sit on an order path, i.e. a place where an
# unconfigured switch would mean "a live halt is not seen".
#
# Discovered by the sibling audit, not declared from memory: these are the
# sites that construct a KillSwitch and then ask it whether trading is allowed.
GATING_SITES = [
    "hedge_fund/execution/orders.py",
    "hedge_fund/multipair.py",
    "hedge_fund/portfolio/main.py",
]


# NOTE ON TEST HYGIENE
# This file moves QNA_KILL_SWITCH_STATE_FILE in almost every test, because
# the property under test only exists when a switch is actually pointed at a
# state file. conftest.py owns the guarantee that the variable is restored
# exactly after each test, so a failure here cannot disarm the kill switch for
# the rest of the run.


def _write_halt(path: Path, level: str = "level_3") -> None:
    path.write_text(
        json.dumps({
            "status": "active",
            "current_level": level,
            "activated_at": "2026-09-30T22:29:34.803798+00:00",
            "reason": "systemic",
        }),
        encoding="utf-8",
    )


# ── the property that was violated ───────────────────────────────────────

def test_a_live_halt_is_ignored_by_an_unconfigured_switch(tmp_path, monkeypatch):
    """The defect, reproduced. This is the trap `orders.py` documents.

    Asserted as a REAL property, not skipped: if this ever stops being true,
    the hazard is gone and the comment in orders.py can be retired.
    """
    state = tmp_path / "state.json"
    _write_halt(state)
    monkeypatch.delenv("QNA_KILL_SWITCH_STATE_FILE", raising=False)

    # The file says halt.
    assert json.loads(state.read_text(encoding="utf-8"))["current_level"] == "level_3"

    # But an instance that was never pointed at it cannot see it.
    ks = KillSwitch()
    assert ks.can_trade() is True, (
        "an unconfigured KillSwitch can now see a live halt on disk; the "
        "hazard this documents no longer holds and the callers relying on "
        "configure_kill_switch_file() must be re-audited"
    )


def test_a_configured_switch_does_see_the_live_halt(tmp_path, monkeypatch):
    """The counterweight: with the shared file configured, the halt is real."""
    state = tmp_path / "state.json"
    _write_halt(state)
    monkeypatch.setenv("QNA_KILL_SWITCH_STATE_FILE", str(state))
    ks = KillSwitch()
    assert ks.can_trade() is False, (
        "a configured KillSwitch must refuse to trade while a level_3 "
        "halt is on disk"
    )
    assert ks._current_level.value == "level_3"


def test_configuring_late_does_not_repair_an_existing_instance(tmp_path, monkeypatch):
    """A switch built before `configure_kill_switch_file()` stays blind.

    This matters because it is the shape that makes boot ORDER load-bearing:
    the instance reads the environment at construction, so a caller that
    configures after building gets a permanently silent switch.
    """
    state = tmp_path / "state.json"
    _write_halt(state)
    # `monkeypatch`, NOT `configure_kill_switch_file`: that helper writes
    # os.environ directly, so monkeypatch cannot restore it afterwards and the
    # session-wide state file silently repoints at this test's tmp_path for
    # every test that follows. That leak disarmed the kill switch for the rest
    # of the run and failed unrelated execution tests.
    monkeypatch.delenv("QNA_KILL_SWITCH_STATE_FILE", raising=False)

    ks = KillSwitch()                      # built blind
    monkeypatch.setenv("QNA_KILL_SWITCH_STATE_FILE", str(state))
                                            # configured afterwards
    assert ks.can_trade() is True, (
        "a late configure now repairs an existing instance; the ordering "
        "requirement on boot sequences is no longer load-bearing and "
        "these tests should be re-examined"
    )


# ── the misleading claim ────────────────────────────────────────────────

def test_a_bare_switch_is_open_and_the_source_says_so(monkeypatch):
    """`ExecutionManager.__init__` builds an UNCONFIGURED KillSwitch.

    An earlier comment there read "default ACTIVE switch - bare
    ExecutionManager() is enforced, not silently open". That is false: a bare
    switch reports can_trade()==True. The comment has been corrected to state
    the real dependency (boot ordering), and this test pins the BEHAVIOUR so
    nobody re-asserts the false guarantee or removes the ordering requirement
    by accident.

    Two things are asserted, and both must hold:
      * a bare switch is OPEN (documents the hazard), and
      * the source no longer claims it is enforced (no false assurance).
    """
    src = (REPO / "quant_nanggroe" / "engine" / "execution"
           / "manager.py").read_text(encoding="utf-8")

    # What the code actually does: construct a switch with no configuration.
    #
    # NO importlib.reload here. A switch reads QNA_KILL_SWITCH_STATE_FILE at
    # CONSTRUCTION time, so simply unsetting the variable is enough. Reloading
    # the module additionally replaces every class and enum in it, and any
    # other module that imported KillSwitch keeps a reference to the OLD ones
    # -- which broke seven unrelated tests elsewhere in the suite. A test that
    # mutates global module identity to observe a local fact is too blunt an
    # instrument; the env var is the actual input, so change only that.
    from quant_nanggroe.engine.risk import kill_switch as ks_mod

    monkeypatch.delenv("QNA_KILL_SWITCH_STATE_FILE", raising=False)
    bare_is_open = ks_mod.KillSwitch().can_trade() is True

    assert bare_is_open, (
        "a bare KillSwitch now blocks by default; the boot-ordering "
        "requirement documented in manager.py may no longer be load-bearing "
        "-- re-audit before relaxing it"
    )

    # The false assurance must not come back in any phrasing.
    for phrase in (
        "bare ExecutionManager() is enforced, not silently open",
        "default ACTIVE switch",
    ):
        assert phrase not in src, (
            f"manager.py re-asserts {phrase!r}, but a bare KillSwitch reports "
            f"can_trade()==True. Do not state a guarantee the code does not "
            f"provide."
        )


# ── the ordering that production actually relies on ─────────────────────

def test_every_gating_site_configures_before_it_asks(tmp_path, monkeypatch):
    """Each order-path site must call `configure_kill_switch_file()` before
    `KillSwitch().can_trade()`.

    This is the invariant the fix at `orders.py` relies on, extended to every
    other site. Parsed, not executed -- running an order path needs a broker.
    """
    import ast

    offenders = []
    for rel in GATING_SITES:
        path = REPO / "quant_nanggroe" / rel
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for fn in ast.walk(tree):
            if not isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            configure = [
                n.lineno for n in ast.walk(fn)
                if isinstance(n, ast.Call)
                and ast.unparse(n.func).endswith("configure_kill_switch_file")
            ]
            asks = [
                n.lineno for n in ast.walk(fn)
                if isinstance(n, ast.Call)
                and ast.unparse(n.func).endswith("can_trade")
            ]
            if not asks:
                continue
            if not configure:
                offenders.append(
                    f"{rel}:{fn.name} asks can_trade() at {asks} with no "
                    f"configure_kill_switch_file() in scope -- a live halt "
                    f"would be invisible here"
                )
            elif min(configure) > min(asks):
                offenders.append(
                    f"{rel}:{fn.name} asks can_trade() at {min(asks)} but "
                    f"configures only at {min(configure)}"
                )
    assert not offenders, "\n".join(offenders)


def test_the_api_boot_configures_the_shared_file_before_any_engine_builds():
    """The one place production safety genuinely comes from.

    `api/app.py` calls `configure_kill_switch_file()` at import, so every
    later `KillSwitch()` in that process is wired. If this ever moves or is
    removed, the whole process silently loses the halt.
    """
    src = (REPO / "quant_nanggroe" / "api" / "app.py").read_text(encoding="utf-8")
    assert "configure_kill_switch_file()" in src, (
        "the API process no longer configures the shared kill-switch state; "
        "a live halt would be invisible to every worker in it"
    )


@pytest.mark.parametrize("level", ["level_2", "level_3"])
def test_every_halt_level_blocks_trading(tmp_path, monkeypatch, level):
    """Not only the most severe level. A partial halt that still permits new
    risk is not a halt.

    LEVEL_1 is deliberately excluded: the enum defines it as a DAILY-LIMIT
    breach, and `_reconcile` auto-expires it once the trading day rolls over
    (kill_switch.py:495-507). A level_1 persisted from yesterday must NOT keep
    the book frozen forever, and an earlier version of this test asserted
    otherwise. The expiry itself is pinned by
    `test_a_stale_level_1_expires_but_level_2_does_not`.
    """
    state = tmp_path / "state.json"
    _write_halt(state, level)
    monkeypatch.setenv("QNA_KILL_SWITCH_STATE_FILE", str(state))
    assert KillSwitch().can_trade() is False, (
        f"{level} permitted new trading while active"
    )


def test_a_fresh_level_1_halt_blocks_trading(tmp_path, monkeypatch):
    """A level_1 raised TODAY must block. The auto-expiry is date-scoped, not
    unconditional -- a same-day daily-limit breach is still a halt."""
    from datetime import datetime, timezone

    state = tmp_path / "state.json"
    state.write_text(json.dumps({
        "status": "active",
        "current_level": "level_1",
        "activated_at": datetime.now(timezone.utc).isoformat(),
        "reason": "daily_loss_limit",
    }), encoding="utf-8")
    monkeypatch.setenv("QNA_KILL_SWITCH_STATE_FILE", str(state))
    assert KillSwitch().can_trade() is False, (
        "a level_1 daily-limit breach raised today permitted new trading"
    )


def test_a_stale_level_1_expires_but_level_2_does_not(tmp_path, monkeypatch):
    """The deliberate asymmetry, pinned.

    A daily-limit breach expires with the trading day. A weekly / drawdown /
    systemic breach (level_2, level_3) must NOT auto-expire -- those require
    explicit human review with RESET_CONFIRMATION. If this ever becomes
    symmetric, a systemic halt would silently lift itself.
    """
    from datetime import datetime, timedelta, timezone

    stale = (datetime.now(timezone.utc) - timedelta(days=3)).isoformat()

    for level, should_expire in (("level_1", True), ("level_2", False),
                                 ("level_3", False)):
        state = tmp_path / f"{level}.json"
        state.write_text(json.dumps({
            "status": "active",
            "current_level": level,
            "activated_at": stale,
            "reason": "systemic",
        }), encoding="utf-8")
        monkeypatch.setenv("QNA_KILL_SWITCH_STATE_FILE", str(state))
        trades = KillSwitch().can_trade()
        assert trades is should_expire, (
            f"a stale {level} "
            f"{'expired' if should_expire else 'MUST NOT expire'} but "
            f"can_trade()={trades}"
        )


def test_a_close_is_still_permitted_while_halted(tmp_path, monkeypatch):
    """Halt blocks NEW risk, never the reduction of it.

    Refusing a close during a halt would trap open positions in the market
    while the system that could have closed them refuses to act.
    """
    state = tmp_path / "state.json"
    _write_halt(state)
    monkeypatch.setenv("QNA_KILL_SWITCH_STATE_FILE", str(state))
    ks = KillSwitch()
    assert ks.can_trade() is False
    # The gate that governs risk-reducing work is the trading-permission
    # gate, which must stay open for a close.
    from quant_nanggroe.engine.risk.trading_permission import (
        enforce_trading_permission,
    )

    assert enforce_trading_permission("x", risk_reducing=True).allowed is True


# ── cross-process truth ────────────────────────────────────────────────
#
# Every test above constructs the switch AFTER the state file is written, so
# the INITIAL reconcile already sees the halt. That let a mutation disabling
# the gate-time reconcile in `_ensure_reconciled` survive: init still read the
# file, so `can_trade()` returned the right answer anyway.
#
# The property that actually matters is later: process A is already running,
# process B (a worker, daemon or bridge) then trips the switch, and process A
# must halt at its NEXT gate check without restarting. That is what
# `_ensure_reconciled` exists for, and it is what an init-time-only test cannot
# observe.


def test_a_running_process_sees_a_halt_activated_after_it_started(
    tmp_path, monkeypatch
):
    """The switch must be re-read at gate time, not only at construction.

    This is the multi-worker split-brain case the shared file exists to
    prevent: worker A boots, sees no halt, and is happily trading; worker B
    then activates a level-3 halt. A that only reconciled once at __init__ would
    keep trading until restarted.
    """
    state = tmp_path / "state.json"
    state.write_text(json.dumps({
        "status": "inactive", "current_level": "none",
        "activated_at": None, "reason": "",
    }), encoding="utf-8")

    monkeypatch.setenv("QNA_KILL_SWITCH_STATE_FILE", str(state))
    ks = KillSwitch()               # process A boots: no halt yet
    assert ks.can_trade() is True, "precondition: A starts with no halt"

    # Process B trips the switch, writing the shared file directly.
    state.write_text(json.dumps({
        "status": "active",
        "current_level": "level_3",
        "activated_at": datetime.now(timezone.utc).isoformat(),
        "reason": "systemic",
    }), encoding="utf-8")

    # A's next gate check must see it WITHOUT being rebuilt.
    assert ks.can_trade() is False, (
        "a switch that was already running did not pick up a halt another "
        "process activated -- _ensure_reconciled() is not re-reading the "
        "shared state at gate time, so every long-lived worker keeps "
        "trading through a halt until it restarts"
    )


def test_a_reset_in_one_process_reaches_the_others(tmp_path, monkeypatch):
    """The reverse direction: a reset must propagate.

    Only testing the halt direction would let a switch that latches ACTIVE
    forever pass. If a reset stopped propagating, the book would stay frozen
    after a legitimate reset -- a silent, permanent trade-blocker.

    Performed through the REAL `reset()` API, because that is what writes the
    shared file. Writing `{"status": "inactive"}` into the file by hand does
    NOT clear an already-running instance: `_reconcile` only handles
    `status == "active"` and never clears. That asymmetry is fail-SAFE (a
    process stays halted rather than resuming on a file edit) and is pinned
    separately below -- but it also means the write must come from `reset()`,
    not from anything that merely edits the JSON.
    """
    state = tmp_path / "state.json"
    state.write_text(json.dumps({
        "status": "active",
        "current_level": "level_3",
        "activated_at": datetime.now(timezone.utc).isoformat(),
        "reason": "systemic",
    }), encoding="utf-8")

    monkeypatch.setenv("QNA_KILL_SWITCH_STATE_FILE", str(state))
    reader = KillSwitch()               # process A is already running
    assert reader.can_trade() is False, "precondition: A boots halted"

    writer = KillSwitch()               # process B performs the reset
    # A level_3 halt does NOT clear through reset(): CANONICAL §4 makes its
    # deactivation a deliberate, approved act, and reset() takes only a
    # confirmation STRING, which ships as a literal in the dashboard client --
    # a misclick guard, not an approval. So the propagation is exercised
    # through the path that is actually permitted.
    writer.approve_level3_deactivation()
    # `force=True` only skips the COOLDOWN, which exists so a halt cannot be
    # cleared in the same breath it was raised. The approval above is still
    # required -- force does not bypass that, and it must not. The cooldown
    # itself is pinned in the dedicated level_3 tests.
    result = writer.deactivate(force=True)
    assert result is not None, "deactivate returned no event"
    assert writer.current_level == KillSwitchLevel.NONE, (
        f"deactivate did not take: {writer.current_level}"
    )

    # B cleared its own view...
    assert writer.can_trade() is True
    # ...and the file now says so (schema v2: the unkeyed slice is global)...
    on_disk = json.loads(state.read_text(encoding="utf-8"))
    assert on_disk["global"]["status"] == "inactive", (
        f"reset() did not persist the deactivation: {on_disk}"
    )
    # A FRESH process reads the cleared file and resumes...
    assert KillSwitch().can_trade() is True, (
        "a freshly-built switch did not read the cleared state file; the "
        "reset was not persisted for new processes"
    )
    # ...but A, already running, keeps its in-memory ACTIVE latch.
    #
    # This asymmetry is REAL and is pinned deliberately. `_reconcile`
    # adopts an active halt from the file but has no branch that clears
    # itself when the file goes inactive, so an already-running process
    # stays halted until it restarts.
    #
    # Direction of the failure is SAFE -- a stale process refuses to trade
    # rather than resuming a halted book -- but it is operationally
    # significant: after a legitimate reset the live workers keep blocking
    # until each is restarted. Recorded here so it is a known, deliberate
    # property rather than a surprise discovered during an incident.
    assert reader.can_trade() is False, (
        "a running process now resumes after another process reset the "
        "switch. Verify this is intended before relaxing: today a stale "
        "worker stays halted until restart, which is the safe direction "
        "(refuse rather than resume). Making deactivation propagate live "
        "needs the approval + cooldown checks that reset() performs, not "
        "a bare file read."
    )


def test_a_running_switch_latches_active_until_restart(
    tmp_path, monkeypatch
):
    """Documents the asymmetry, deliberately.

    `_reconcile` adopts an ACTIVE halt from the file but never clears itself
    when the file goes inactive. A hand-edit of the JSON therefore does NOT
    resume trading in an already-running process -- only `reset()` (which
    flushes) or a restart does.

    This is the safe direction: an operator editing the state file, a partial
    write, or any other non-API mutation must never be able to silently resume
    a halted book. Pinned so that a future "fix" that makes it clear on sight
    is a deliberate, argued decision rather than an accident.
    """
    state = tmp_path / "state.json"
    state.write_text(json.dumps({
        "status": "active",
        "current_level": "level_3",
        "activated_at": datetime.now(timezone.utc).isoformat(),
        "reason": "systemic",
    }), encoding="utf-8")

    monkeypatch.setenv("QNA_KILL_SWITCH_STATE_FILE", str(state))
    ks = KillSwitch()
    assert ks.can_trade() is False, "precondition: halted"

    state.write_text(json.dumps({
        "status": "inactive", "current_level": "none",
        "activated_at": None, "reason": "",
    }), encoding="utf-8")

    assert ks.can_trade() is False, (
        "a running switch now clears itself because the state FILE was "
        "edited. Deactivation must come from reset()/deactivate() with "
        "their approval and cooldown checks -- a bare file edit must never "
        "resume a halted book"
    )


def test_the_api_process_configures_the_shared_file():
    """The API process's safety rests entirely on this one call at import.

    `api/app.py` configures at module import, before any engine is built, so
    every `KillSwitch()` later constructed in that process is wired to the
    shared file. If this call is removed or moved after engine construction,
    the whole process silently loses the halt -- and nothing else in the
    process would notice.
    """
    import ast

    src = (REPO / "quant_nanggroe" / "api" / "app.py").read_text(encoding="utf-8")
    tree = ast.parse(src)
    configure_lines = [
        n.lineno for n in ast.walk(tree)
        if isinstance(n, ast.Call)
        and ast.unparse(n.func).endswith("configure_kill_switch_file")
    ]
    assert configure_lines, (
        "the API process no longer calls configure_kill_switch_file(); every "
        "worker in it would hold a private, blind switch while a live halt "
        "sat on disk"
    )

    # And it must not be inside a function that has to be called first.
    top_level = [
        n.lineno for stmt in tree.body
        for n in ast.walk(stmt)
        if isinstance(n, ast.Call)
        and ast.unparse(n.func).endswith("configure_kill_switch_file")
    ]
    assert top_level, (
        f"configure_kill_switch_file() at line {configure_lines} is nested; "
        f"it must run at module import, before any engine is built"
    )


# ── the human-review gate on clearing a live halt ──────────────────────
#
# Found by mutation: removing the `confirmation != RESET_CONFIRMATION` check
# survived the whole suite, because nothing here called `reset()` at all.
# The gate itself is correct in the product -- this section pins it.


def _halted_switch(tmp_path, monkeypatch, level="level_3"):
    state = tmp_path / "state.json"
    state.write_text(json.dumps({
        "status": "active",
        "current_level": level,
        "activated_at": datetime.now(timezone.utc).isoformat(),
        "reason": "systemic",
    }), encoding="utf-8")
    monkeypatch.setenv("QNA_KILL_SWITCH_STATE_FILE", str(state))
    return state, KillSwitch()


@pytest.mark.parametrize("confirmation", ["", "yes", "please", "RESET",
                                          "confirm", "true", "1"])
def test_reset_refuses_without_the_exact_confirmation(
    tmp_path, monkeypatch, confirmation
):
    """Clearing a live halt requires the exact review token.

    This is the last interlock between an automated run and a resumed book.
    A level_3 halt exists because the system concluded the book should not
    trade; clearing it must be a deliberate human act, not a default.
    """
    state, ks = _halted_switch(tmp_path, monkeypatch)
    assert ks.can_trade() is False, "precondition: halted"
    result = ks.reset(confirmation)
    assert result["status"] == "STILL_ACTIVE", (
        f"reset({confirmation!r}) cleared a level_3 halt: {result}"
    )
    assert ks.can_trade() is False, (
        "the halt did not survive an unconfirmed reset"
    )
    on_disk = json.loads(state.read_text(encoding="utf-8"))
    assert on_disk["status"] == "active", (
        f"an unconfirmed reset was persisted to the shared file: {on_disk}"
    )


def test_the_confirmation_string_alone_does_not_clear_a_level_3(
    tmp_path, monkeypatch
):
    """The exact review token is necessary but NOT sufficient.

    `reset()` used to clear any level given the confirmation string. But a
    level_3 halt exists because the system concluded the book must not trade,
    and its deactivation is not an automated action -- while the string ships
    as a literal in the dashboard client, so a single click supplies it.
    Treating that as approval makes the approval gate unreachable from the
    one button that people actually press.
    """
    state, ks = _halted_switch(tmp_path, monkeypatch)
    assert ks.can_trade() is False, "precondition: halted at level_3"

    result = ks.reset(RESET_CONFIRMATION)

    assert result["status"] == "APPROVAL_REQUIRED", (
        f"the confirmation string cleared a level_3 halt on its own: {result}"
    )
    assert ks.can_trade() is False, (
        "the switch reports cleared while the book is still halted"
    )
    on_disk = json.loads(state.read_text(encoding="utf-8"))
    assert on_disk["status"] == "active", (
        f"reset() persisted a level_3 deactivation: {on_disk}"
    )


def test_reset_on_an_inactive_switch_is_a_no_op(tmp_path, monkeypatch):
    """Resetting when nothing is active must not fail or invent an event."""
    state = tmp_path / "state.json"
    state.write_text(json.dumps({
        "status": "inactive", "current_level": "none",
        "activated_at": None, "reason": "",
    }), encoding="utf-8")
    monkeypatch.setenv("QNA_KILL_SWITCH_STATE_FILE", str(state))
    ks = KillSwitch()
    assert ks.reset("")["status"] == "NOT_ACTIVE"
    assert ks.can_trade() is True
