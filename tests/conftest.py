"""Global test isolation: protect real ledger and config from test writes."""

from __future__ import annotations

import os
import secrets
import tempfile

import pytest

# The repository's data/kill_switch_state.json is LIVE runtime state: it holds
# an owner-issued level_3 halt and is not a test fixture. Order-path code calls
# configure_kill_switch_file() at import/call time, which adopts that file
# unless QNA_KILL_SWITCH_STATE_FILE is already set. Point every test process at
# a private empty state file so suite results do not depend on live halts;
# tests that exercise file-mode isolation set the variable themselves.
if not os.environ.get("QNA_KILL_SWITCH_STATE_FILE"):
    _KS_TEST_DIR = tempfile.mkdtemp(prefix="qna-ks-test-")
    os.environ["QNA_KILL_SWITCH_STATE_FILE"] = os.path.join(
        _KS_TEST_DIR, "kill_switch_state.json"
    )
@pytest.fixture(autouse=True)
def _isolate_kill_switch_state(tmp_path):
    """Give every test its own kill-switch state file.

    `configure_kill_switch_file()` writes `os.environ` directly (not through
    monkeypatch), and a test that activates the switch persists the halt to
    whatever file the process points at. A per-test path keeps a halt written
    by one test from halting the rest of the session, and keeps the live
    `data/kill_switch_state.json` untouched either way.
    """
    os.environ["QNA_KILL_SWITCH_STATE_FILE"] = str(
        tmp_path / "kill_switch_state.json"
    )
    yield

# Module-level test modules call create_app() during collection, before any
# fixture runs. Seed a strong secret here so the production boot guard is
# exercised with a valid value; the session fixture below still restores the
# caller's environment afterwards.
if os.environ.get("QNAI_JWT_SECRET") in {
    None,
    "",
    "__UNSET_QNAI_JWT_SECRET__",
    "change-me-in-production",
    "qna-local-jwt-secret-change-me",
}:
    os.environ["QNAI_JWT_SECRET"] = secrets.token_hex(32)


@pytest.fixture(autouse=True, scope="session")
def _protect_real_account_ledger():
    """Ensure no test writes to the real quant_nanggroe/data/account_ledger.json.

    The module quant_nanggroe.engine.execution.account_ledger.record_account
    persists accounts. Tests must not mutate the canonical ledger.
    """
    import quant_nanggroe.engine.execution.account_ledger as ledger_mod

    original = ledger_mod.record_account
    ledger_mod.record_account = lambda *a, **k: None
    try:
        yield
    finally:
        ledger_mod.record_account = original

@pytest.fixture(autouse=True, scope="session")
def _deterministic_jwt_secret():
    """Production refuses to boot on an unset/default JWT secret.

    Tests must exercise the production boot path, not silently run with a
    default that masks a deployment failure. A per-session random value keeps
    the contract (secret present) without committing a shared literal.
    """
    import os
    import secrets

    original = os.environ.get("QNAI_JWT_SECRET")
    os.environ["QNAI_JWT_SECRET"] = secrets.token_hex(32)
    try:
        yield
    finally:
        if original is None:
            os.environ.pop("QNAI_JWT_SECRET", None)
        else:
            os.environ["QNAI_JWT_SECRET"] = original


@pytest.fixture(autouse=True)
def _pin_legacy_broker_backend(monkeypatch):
    """An exported QNA_BROKER_BACKEND=mt5x must not leak into unrelated tests.

    MT5X-specific tests set the variable themselves; every other test runs on
    the legacy backend so the suite is environment-independent.
    """
    monkeypatch.delenv("QNA_BROKER_BACKEND", raising=False)
    monkeypatch.delenv("QNA_MT5X_ENABLED", raising=False)
