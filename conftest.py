"""Whole-suite isolation from ambient runtime state.

THE ONE RULE THIS ENFORCES
  A `0`, a `VETOED`, or a halt must mean "measured, and measured to be that".
  It must never mean "a file happened to be on disk when the test ran".

WHY THIS EXISTS
  `quant_nanggroe/engine/risk/kill_switch.py:43` reads `QNA_KILL_SWITCH_STATE_FILE`
  in EVERY `KillSwitch()` instance, in any process. The repo's live state file is
  `data/kill_switch_state.json`, which on a real workstation is whatever the last
  halt was — and right now it holds an ACTIVE level_3 "systemic" halt from
  2026-09-30.

  Two tests were failing for that reason alone, not because of any defect:
    * `test_inert_guards.py::test_execution_manager_blocks_when_no_risk_manager_is_attached`
    * `test_config_auth_and_exit_exemptions.py::test_daily_trade_cap_does_not_block_a_close`
  Both reach `check_trade` and are refused at `KILL_SWITCH_ACTIVE` before they
  ever reach the subject they are named for. Pointing the env var at a per-session
  temp file makes all of them pass. Those two tests were not wrong; they were
  measuring the machine, not the code.

  A test that silently inherits live halt state is the exact defect this repo
  exists to eliminate, reproduced one layer up: the assertion reports a property
  of the environment while appearing to assert a property of the code.

WHAT THIS DOES NOT DO
  It does not hide a real halt. `data/kill_switch_state.json` is untouched — this
  is a gitignored runtime file and clearing a live halt on a money path is an
  operator decision, not a test-harness one. Tests that want to assert real halt
  behaviour construct their own switch against their own file; see
  `tests/test_kill_switch_flatten.py`, which pins it per-test.

  It also does not weaken any guard. A test that needs the switch engaged must
  engage it explicitly, and the production default is unchanged.
"""
from __future__ import annotations

import os
from pathlib import Path

import pytest


@pytest.fixture(autouse=True, scope="session")
def _isolate_kill_switch_state(tmp_path_factory: pytest.TempPathFactory) -> None:
    """Point every `KillSwitch()` at a throwaway file for the whole run.

    Session-scoped because the env var is read at instance construction, not per
    call, and some modules resolve it at import time.
    """
    state = tmp_path_factory.mktemp("kill_switch_state") / "state.json"
    os.environ["QNA_KILL_SWITCH_STATE_FILE"] = str(state)


@pytest.fixture(autouse=True, scope="session")
def _isolate_trade_journal_writes(tmp_path_factory: pytest.TempPathFactory) -> None:
    """Point journal WRITES at a throwaway DB for the whole run.

    `ExecutionManager.execute_order` calls `journal_sync.record_open()` on every
    fill, and `record_open()` writes straight into
    `quant_nanggroe/data/qna_trade_journal.db`. Without this, a suite run
    appends fixture fills to the operator's real journal and every downstream
    figure — TRUTH.md's PnL block, the scorecard, evolution attribution — counts
    them as real trades. Measured before the fix: 128 -> 145 rows across one
    full run.

    Scope is WRITE ONLY. `journal_sync.JOURNAL_DB` and
    `canonical_journal_path()` still resolve the real journal, so tests that
    assert on real journal contents (and refuse the 0-row repo-root decoy)
    keep measuring the real file.
    """
    db = tmp_path_factory.mktemp("trade_journal") / "qna_trade_journal.db"
    os.environ["QNA_JOURNAL_DB"] = str(db)


@pytest.fixture(autouse=True, scope="session")
def _set_test_jwt_secret() -> None:
    """Set a strong JWT secret for test runs so the app can boot."""
    os.environ.setdefault("QNAI_JWT_SECRET", "test-secret-strong-enough-for-ci-32-chars-minimum")


@pytest.fixture(autouse=True)
def _isolate_live_trading_opt_in(monkeypatch: pytest.MonkeyPatch) -> None:
    """A test must never inherit an opt-in to trading real capital.

    `.env` on this host sets `QNA_LIVE_TRADING=1` and carries real MT5
    credentials. A test that reads that as "live is permitted" is one refactor
    away from placing a real order. Production behaviour is unchanged — this
    only removes the ambient value from the test environment.

    A test that genuinely needs live mode must set it explicitly for itself.
    """
    # `QNA_ALLOW_PAPER` is a per-test mutation key, not an ambient default.
    # `.env` on this host enables paper mode, which must NOT be inherited by
    # a test asserting real-mode risk limits (the guard doubles the limit and
    # appends "overridden by paper mode" instead of applying the real cap).
    # Production behaviour is unchanged — this only removes the ambient value
    # from the test environment; a test that needs paper mode sets it explicitly.
    for var in ("QNA_LIVE_TRADING", "QNA_MT5_LIVE", "QNA_ALLOW_PAPER"):
        monkeypatch.delenv(var, raising=False)
    os.environ.setdefault("QNA_PAPER_ONLY", "1")
