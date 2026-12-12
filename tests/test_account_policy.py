"""The funded account must never be tradable.

## The defect

`build_execution_manager` implements a standing user mandate: *trade whatever
account is already logged into the MT5 terminal*. That mandate fixed a real
problem (orders landing on a stale config-yaml account) but it removed the
config check WITHOUT adding an identity assertion, so the discovery result was
wired as a live primary broker unconditionally.

Measured on this host: the ledger holds four accounts, one of which is login
`214157` on `Fundedelite-Server` — the user's FUNDED account, explicitly
analysis-only. Before `account_policy.py` existed, that login had **exactly two
references in the entire codebase**, both inside its own JSON ledger row.
Nothing in the order path knew it existed.

These tests pin the control. The money-path ones (the `place_order` gate) are
asserted against source, not executed — calling a broker method would open an
MT5 session, which is forbidden on this host.
"""
from __future__ import annotations

import ast
import importlib
import json
import os
from pathlib import Path

import pytest

from quant_nanggroe.engine.execution.account_policy import (
    DEFAULT_DENY_LOGINS,
    AccountStatus,
    evaluate_account,
    is_tradable,
    partition_accounts,
)

REPO = Path(__file__).resolve().parents[1]
FUNDED_LOGIN = 214157
FUNDED_SERVER = "Fundedelite-Server"


# ── The funded account ───────────────────────────────────────────────────────

def test_funded_account_is_refused_by_default():
    """No environment configured at all: the funded account is still refused."""
    v = evaluate_account(FUNDED_LOGIN, FUNDED_SERVER)
    assert v.status is AccountStatus.ANALYSIS_ONLY
    assert not v.may_trade


def test_funded_account_is_refused_even_if_added_to_the_allowlist():
    """An allowlist entry must NOT silently lift a deny.

    This is the failure mode that would actually hurt: someone adds the funded
    login to the allowlist to 'fix' a refusal, and the funded account starts
    trading. The policy has to say no, and say why.
    """
    os.environ["QNA_TRADABLE_ACCOUNTS"] = f"{FUNDED_LOGIN},372044706"
    try:
        v = evaluate_account(FUNDED_LOGIN, FUNDED_SERVER)
        assert not v.may_trade, "an allowlist entry overrode the funded-account deny"
        assert "does NOT override a deny" in v.reason
    finally:
        del os.environ["QNA_TRADABLE_ACCOUNTS"]


def test_funded_account_is_refused_by_server_under_a_different_login():
    """The deny is on the SERVER too, so a re-registered login is still caught."""
    v = evaluate_account(999_999_999, FUNDED_SERVER)
    assert not v.may_trade
    assert "server" in v.reason


@pytest.mark.parametrize(
    "server",
    [
        "Fundedelite-Server",
        "Fundedelite-Server-Demo",
        "FUNDEDELITE-SERVER",
        "fundedelite-server",
        "SomeBroker-Fundedelite-Server-2",
    ],
)
def test_server_deny_is_substring_and_case_insensitive(server):
    """Brokers report the same server under variants; exact match would fail."""
    assert not is_tradable(555_555_555, server), f"{server!r} was not denied"


def test_the_denylist_actually_contains_the_funded_login():
    """Guards against someone editing the constant without noticing."""
    assert FUNDED_LOGIN in DEFAULT_DENY_LOGINS


# ── Fail-closed ──────────────────────────────────────────────────────────────

def test_unknown_account_is_refused_when_no_policy_is_configured(monkeypatch):
    """The old behaviour — no policy means trade it — is the bug itself."""
    monkeypatch.delenv("QNA_TRADABLE_ACCOUNTS", raising=False)
    monkeypatch.delenv("QNA_ANALYSIS_ONLY_ACCOUNTS", raising=False)
    v = evaluate_account(372_044_706, "ValetaxIntl-Live2")
    assert v.status is AccountStatus.UNKNOWN
    assert not v.may_trade, "an unconfigured deployment must trade nothing"


def test_an_allowlisted_account_is_tradable(monkeypatch):
    monkeypatch.setenv("QNA_TRADABLE_ACCOUNTS", "372044706,374894683")
    assert is_tradable(372_044_706, "ValetaxIntl-Live2")
    assert is_tradable(374_894_683, "ValetaxIntl-Live2")


def test_an_allowlist_is_exhaustive(monkeypatch):
    """With an allowlist set, an account not on it is refused."""
    monkeypatch.setenv("QNA_TRADABLE_ACCOUNTS", "372044706")
    assert not is_tradable(374_894_683, "ValetaxIntl-Live2")


def test_env_denylist_is_honoured(monkeypatch):
    monkeypatch.setenv("QNA_TRADABLE_ACCOUNTS", "111,222")
    monkeypatch.setenv("QNA_ANALYSIS_ONLY_ACCOUNTS", "222")
    assert is_tradable(111, "Broker-Live")
    assert not is_tradable(222, "Broker-Live")


def test_a_garbage_login_is_refused_not_raised():
    """A policy must never raise into a caller that might treat it as 'ok'."""
    v = evaluate_account("not-a-login", "Broker-Live")
    assert v.status is AccountStatus.UNKNOWN
    assert not v.may_trade


def test_a_malformed_allowlist_entry_does_not_widen_trading():
    """`QNA_TRADABLE_ACCOUNTS=*,all` must not match anything."""
    os.environ["QNA_TRADABLE_ACCOUNTS"] = "*,all,ANY"
    try:
        assert not is_tradable(372_044_706, "ValetaxIntl-Live2")
    finally:
        del os.environ["QNA_TRADABLE_ACCOUNTS"]


# ── Partitioning ─────────────────────────────────────────────────────────────

class _Acct:
    def __init__(self, login, server):
        self.login = login
        self.server = server


def test_partition_splits_tradable_from_refused(monkeypatch):
    monkeypatch.setenv("QNA_TRADABLE_ACCOUNTS", "372044706")
    accounts = [
        _Acct(372_044_706, "ValetaxIntl-Live2"),
        _Acct(FUNDED_LOGIN, FUNDED_SERVER),
    ]
    tradable, refused = partition_accounts(accounts)
    assert [a.login for a in tradable] == [372_044_706]
    assert [a.login for a, _ in refused] == [FUNDED_LOGIN]


def test_partition_never_returns_a_refused_account_as_tradable(monkeypatch):
    """The invariant the builder relies on."""
    monkeypatch.setenv("QNA_TRADABLE_ACCOUNTS", f"{FUNDED_LOGIN}")
    tradable, refused = partition_accounts([_Acct(FUNDED_LOGIN, FUNDED_SERVER)])
    assert tradable == []
    assert len(refused) == 1


# ── Wiring: the source must actually call the policy ─────────────────────────

def _src(rel: str) -> str:
    return (REPO / rel).read_text(encoding="utf-8")


def test_builder_filters_discovered_accounts_before_wiring():
    """The WIRING loop must consume the filtered list, not the raw discovery.

    A blanket "no loop may iterate `discovered`" is wrong: the ledger-recording
    loop legitimately iterates every discovered account, because *recording*
    that an account exists is not *trading* it. What must not happen is an
    unfiltered loop calling `_wire_account`, which is what actually opens
    risk. So assert on the call inside the loop.
    """
    src = _src("quant_nanggroe/engine/execution/builder.py")
    tree = ast.parse(src)
    unfiltered = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.For):
            continue
        if getattr(node.iter, "id", None) != "discovered":
            continue
        inner_loop = ast.Module(body=node.body, type_ignores=[])
        for inner in ast.walk(inner_loop):
            if (
                isinstance(inner, ast.Call)
                and getattr(inner.func, "id", None) == "_wire_account"
            ):
                unfiltered.append(node.lineno)
    assert not unfiltered, (
        f"builder.py wires a discovered account without filtering at line(s) "
        f"{unfiltered} — the policy is not on this path"
    )
    assert "partition_accounts(discovered)" in src


def test_builder_does_not_wire_the_deprecated_config_yaml_path():
    """The config-yaml credential path is deprecated; builder must not use it.

    (Regression pin: the funded account was reachable through a yaml entry
    point with no identity policy. That path is gone; if it comes back it must
    be gated like terminal discovery.)
    """
    src = _src("quant_nanggroe/engine/execution/builder.py")
    # The deprecated credential path must not be WIRED (no call to load it).
    # A documentation comment may still name it; that is not a wiring.
    assert "load_mt5_accounts" not in src
    assert "partition_accounts(discovered)" in src


def test_config_yaml_loader_gates_accounts_before_registration():
    """The remaining yaml entry point must pass the same identity policy."""
    src = _src("quant_nanggroe/exchange/mt5_accounts.py")
    assert "evaluate_account(int(acc.get(\"login\")), _cfg_server)" in src
    assert "if not _verdict.may_trade:" in src


def test_place_order_is_the_last_gate():
    """Assert on source — calling place_order would open an MT5 session."""
    src = _src("quant_nanggroe/connectors/mt5_broker.py")
    tree = ast.parse(src)
    fn = next(
        n for n in ast.walk(tree)
        if isinstance(n, ast.FunctionDef) and n.name == "place_order"
    )
    body = ast.unparse(ast.Module(body=fn.body, type_ignores=[]))
    assert "evaluate_account" in body, "place_order does not check the account policy"
    assert "ACCOUNT POLICY REFUSAL" in body
    # The check must come BEFORE order_send, not after.
    assert body.index("evaluate_account") < body.index("order_send")


def test_the_ledger_endpoint_discloses_the_policy_verdict():
    """A control the operator cannot see is a control they cannot verify.

    The ledger lists every account QNA has ever seen. Without a per-row verdict
    the funded account appears as an ordinary row, and "present but not
    tradeable" is indistinguishable from "tradeable" — which is the state a
    silent money bug looks like from the outside.
    """
    src = _src("quant_nanggroe/api/routes/accounts.py")
    tree = ast.parse(src)
    fn = next(
        n for n in ast.walk(tree)
        if isinstance(n, ast.FunctionDef) and n.name == "_composed_row"
    )
    body = ast.unparse(ast.Module(body=fn.body, type_ignores=[]))
    assert "evaluate_account" in body, "the endpoint does not evaluate the policy"
    # `ast.unparse` normalises string quotes to single, so match the key
    # itself rather than a quote style.
    for field in ("tradable", "policy_status", "policy_reason"):
        assert f"[{field!r}]" in body or f'"{field}"' in body, (
            f"{field} is not exposed to the operator"
        )


# ── The funded account in the real ledger ────────────────────────────────────

def test_the_real_ledger_funded_account_is_refused():
    """Read the actual on-disk ledger, not a fixture."""
    ledger = json.loads(
        (REPO / "quant_nanggroe" / "data" / "account_ledger.json").read_text(
            encoding="utf-8"
        )
    )
    funded = [
        v for v in ledger.values()
        if "fundedelite" in str(v.get("server", "")).lower()
    ]
    assert funded, "the funded account is no longer in the ledger — re-check the policy"
    for acct in funded:
        assert not is_tradable(acct["login"], acct["server"]), (
            f"the funded account {acct['login']} is now tradable"
        )


def test_the_policy_module_is_importable_standalone():
    """Guard against a circular import via builder.

    The module must be registered in sys.modules BEFORE exec_module: its
    `@dataclass`-decorated AccountVerdict resolves annotations via
    `sys.modules[cls.__module__].__dict__`, which raises AttributeError on a
    module that was never inserted. That is a defect in this test, not in the
    module under test.
    """
    import sys

    name = "qna_account_policy_standalone"
    spec = importlib.util.spec_from_file_location(
        name, REPO / "quant_nanggroe" / "engine" / "execution" / "account_policy.py",
    )
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    try:
        spec.loader.exec_module(mod)
        assert mod.is_tradable(FUNDED_LOGIN, FUNDED_SERVER) is False
    finally:
        sys.modules.pop(name, None)
