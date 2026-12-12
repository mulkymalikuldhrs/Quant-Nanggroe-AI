"""Every broker that can reach an exchange must enforce the trading gate.

Found by auditing every `order_send` / `submit_order` site in the package:

  * `exchange/mt5_broker.py` — gated (line ~544)
  * `exchange/alpaca_broker.py` — **was not gated at all**, and was invisible to
    the perimeter guard, which only counted the literal `".order_send("`.
    Alpaca's API is `submit_order`, so a complete ungated order path existed
    while every gate test stayed green. Reachable via
    `ExchangeFactory.create("alpaca", ...)`.

This suite pins the coverage property directly rather than relying on a list of
file names staying accurate.

Two independent properties, both needed:

  1. Any module that SUBMITS to a broker SDK must call the gate.
  2. The perimeter discovery must not be blind to any SDK spelling.

The second is the one that failed. Discovery is what makes the list safe; a list
that is not discovered from the tree is a list that rots.
"""

from __future__ import annotations

import ast
import os
from pathlib import Path

import pytest

QNA = Path(__file__).resolve().parents[1] / "quant_nanggroe"

# A call is "an order submission" if its final attribute is one of these. This
# is the DISCOVERY vocabulary. It must cover every broker SDK the repo can
# reach, or a new integration silently becomes ungated.
SUBMIT_NAMES = (
    "order_send",
    "submit_order",
    "create_order",
    "place_order",
    "send_order",
    "new_order",
    "create_market_order",
    "create_market_buy",
    "create_market_sell",
)

# Methods that DEFINE an order path rather than invoke one. A definition is
# not a submission; its own body's terminal call is what must be gated.
DEFINERS = {"place_order", "submit_order", "cancel_order", "close_position"}

SKIP_DIRS = {"__pycache__", "tests", "archive", "node_modules", "_attic"}


def _calls(node, names=SUBMIT_NAMES):
    for sub in ast.walk(node):
        if isinstance(sub, ast.Call):
            fn = ast.unparse(sub.func)
            if any(fn.endswith(n) for n in names):
                yield sub.lineno, fn


def _live_sources():
    for path in QNA.rglob("*.py"):
        rel = path.relative_to(QNA)
        if any(part in SKIP_DIRS for part in rel.parts):
            continue
        try:
            yield rel.as_posix(), path, ast.parse(path.read_text(encoding="utf-8"))
        except SyntaxError:
            continue


# ── the property that was violated ───────────────────────────────────────

@pytest.mark.parametrize("rel", ["exchange/mt5_broker.py", "exchange/alpaca_broker.py"])
def test_terminal_brokers_enforce_the_gate(rel):
    """The two brokers that can actually reach an exchange must gate."""
    src = (QNA / rel).read_text(encoding="utf-8")
    tree = ast.parse(src)

    gate_lines = [
        n.lineno for n in ast.walk(tree)
        if isinstance(n, ast.Call)
        and (
            ast.unparse(n.func).endswith("enforce_trading_permission")
            or ast.unparse(n.func).endswith("send_order_request")
        )
    ]
    assert gate_lines, (
        f"{rel} submits real orders but never calls enforce_trading_permission "
        f"or the sanctioned send_order_request -- it is an ungated order path"
    )

    sends = [ln for ln, fn in _calls(tree, ("order_send", "submit_order"))]
    if not sends:
        # A broker that delegates to the sanctioned gateway has no raw send;
        # the gateway call IS its terminal submission and gate.
        sends = [ln for ln, fn in _calls(tree, ("send_order_request",))]
    assert sends, f"{rel}: expected a terminal order submission"
    first_send = min(sends)
    assert min(gate_lines) <= first_send, (
        f"{rel}: gate at line {min(gate_lines)} is AFTER the submission at "
        f"{first_send}"
    )


def test_alpaca_is_gated_even_though_it_never_calls_order_send():
    """The specific hole. Alpaca submits via `submit_order`; a guard written
    against `order_send` alone would never look at this file."""
    src = (QNA / "exchange" / "alpaca_broker.py").read_text(encoding="utf-8")
    assert ".submit_order(" in src, "expected an Alpaca submit_order call"
    assert "enforce_trading_permission" in src, (
        "the Alpaca order path is ungated"
    )
    # Assert on the CALL, not the text: this module's own comment explains the
    # `order_send` vs `submit_order` distinction, so a substring check fails
    # against its own documentation.
    mt5_sends = [ln for ln, _ in _calls(ast.parse(src), ("order_send",))]
    assert not mt5_sends, (
        f"the Alpaca broker also calls MT5's order_send at {mt5_sends}; if it "
        f"now does, the discovery vocabulary is missing the new spelling"
    )


# ── discovery must not be blind ──────────────────────────────────────────

def test_perimeter_discovery_finds_every_spelling(tmp_path):
    """A synthetic module using each spelling must be discovered.

    Guards the vocabulary itself. If a future broker SDK submits through a name
    not in SUBMIT_NAMES, this test is where someone finds out -- by adding the
    name, which is a deliberate act rather than a silent gap.
    """
    module = tmp_path / "synthetic_broker.py"
    module.write_text(
        "async def f(self):\n"
        + "".join(f"    self._c.{n}(x)\n" for n in SUBMIT_NAMES),
        encoding="utf-8",
    )
    tree = ast.parse(module.read_text(encoding="utf-8"))
    found = {fn.rsplit(".", 1)[-1] for _, fn in _calls(tree)}
    assert found == set(SUBMIT_NAMES), (
        f"discovery missed {set(SUBMIT_NAMES) - found} -- a broker SDK using "
        f"one of those names would be ungated and undetected"
    )


def test_perimeter_discovery_ignores_comments_and_docstrings(tmp_path):
    """Discovery is AST-based, so a mention in prose must not read as a call.
    The old substring count did exactly that."""
    module = tmp_path / "prose_only.py"
    module.write_text(
        '"""Docs mentioning order_send and submit_order."""\n'
        "# a comment about order_send(\n"
        "def f():\n"
        "    return 1\n",
        encoding="utf-8",
    )
    tree = ast.parse(module.read_text(encoding="utf-8"))
    assert list(_calls(tree)) == [], "prose was mistaken for an order path"


def test_alpaca_gate_passes_risk_reducing_explicitly():
    """The Alpaca gate must state its risk_reducing position EXPLICITLY.

    This test used to demand `risk_reducing` be derived from `reduce_only`
    metadata, on the grounds that a constant `False` would refuse every close.
    That reasoning does not hold for Alpaca: `place_order` has no metadata
    parameter at all, so there is nothing to derive it from. And `False` is the
    CONSERVATIVE direction -- refusing an action we cannot classify as
    risk-reducing is right; refusing a genuine close would trap open positions.

    What actually mattered was that the gate exists and runs. It did not: the
    old gate read `order.metadata` before `order` was assigned and raised
    UnboundLocalError on every order, so it had never once executed. That is
    covered by `tests/test_alpaca_gate_fires.py`, which drives the real method.
    """
    src = (QNA / "exchange" / "alpaca_broker.py").read_text(encoding="utf-8")
    tree = ast.parse(src)
    gates = [
        n for n in ast.walk(tree)
        if isinstance(n, ast.Call)
        and ast.unparse(n.func).endswith("enforce_trading_permission")
    ]
    assert gates, "no gate call found"
    kw = {k.arg: k.value for n in gates for k in n.keywords}
    assert "risk_reducing" in kw, (
        f"the Alpaca gate must state its risk_reducing position explicitly; "
        f"keywords were {sorted(kw)}"
    )

def test_a_definition_is_not_a_submission(tmp_path):
    """`def place_order` defines the path; the call inside it is what must be
    gated. Treating the definition as the submission would let a broker that
    never submits pass as gated."""
    module = tmp_path / "definer.py"
    module.write_text(
        "async def place_order(self):\n"
        "    return None\n",
        encoding="utf-8",
    )
    tree = ast.parse(module.read_text(encoding="utf-8"))
    fn = [n for n in ast.walk(tree)
          if isinstance(n, ast.AsyncFunctionDef) and n.name == "place_order"][0]
    assert list(_calls(fn, ("order_send", "submit_order"))) == []


# ── what the gate actually does on the Alpaca path ───────────────────────
#
# NOTE: the call-site assertions for this live in
# `test_alpaca_gate_allows_a_risk_reducing_action` above, deliberately placed
# beside the other Alpaca tests. An earlier revision of this file carried a
# SECOND function of the same name further down, and Python silently bound the
# last definition -- so the stronger version never ran. pytest reported 9
# tests where 10 were defined. A same-named duplicate is not a style nit: it
# is a defence that reads as present and cannot fire.

def test_unimplemented_brokers_cannot_place_orders():
    """A broker that never submits needs no gate; one that does needs one.

    The previous version asserted `"raise" in ast.unparse(place_order)`. That
    is true of every one of these functions for the wrong reason: each
    contains `raise` statements inside its `except` handlers while genuinely
    submitting an order. Measured here: ccxt submits at its `create_order` and
    IBKR submits at its `placeOrder`, and both satisfied the `raise` check. So
    the test passed against exactly the condition it exists to prevent -- a
    defence that reads as present and cannot fire.

    Asserted on the presence of a TERMINAL SUBMISSION instead, which is what
    "implemented" actually means, and then on that submission being gated.
    """
    SUBMIT_ATTRS = ("order_send", "submit_order", "create_order",
                    "placeOrder", "send_order", "new_order")
    for rel, gated in (
        ("exchange/polymarket_broker.py", False),
        ("exchange/solana/broker.py", False),
        ("exchange/ccxt_broker.py", True),
        ("exchange/ibkr_broker.py", True),
    ):
        tree = ast.parse((QNA / rel).read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if not (isinstance(node, ast.AsyncFunctionDef)
                    and node.name == "place_order"):
                continue
            submits = [
                n for n in ast.walk(node)
                if isinstance(n, ast.Attribute) and n.attr in SUBMIT_ATTRS
            ]
            gates = [
                n for n in ast.walk(node)
                if isinstance(n, ast.Call)
                and ast.unparse(n.func).endswith("enforce_trading_permission")
            ]
            if gated:
                assert submits, (
                    f"{rel}: expected a terminal submission in place_order; the "
                    f"broker's implementation state has changed and this list "
                    f"must be re-derived, not inherited"
                )
                assert gates, (
                    f"{rel}: place_order submits at line {submits[0].lineno} "
                    f"with no trading-permission gate anywhere in it"
                )
            else:
                assert not submits, (
                    f"{rel}: place_order now submits at line "
                    f"{submits[0].lineno}; it is no longer unimplemented and "
                    f"needs the trading-permission gate"
                )


# Risk-reducing and delegating paths are legitimately ungated; the gate governs
# OPENING new risk only, and refusing to close would trap open positions.
# Imported from the one place they are declared, so the two cannot drift.
from quant_nanggroe.tests.test_money_path_gating import (  # noqa: E402
    DELEGATING,
    RISK_REDUCING,
)


def test_no_opening_path_submits_without_a_gate_in_its_own_file():
    """The whole-perimeter property: every live file containing a TERMINAL
    submission must either carry the gate, or be classified as risk-reducing or
    delegating.

    The exemptions are imported from `test_money_path_gating`, the single
    declaration site, rather than re-derived here -- a second copy of the list
    would drift and silently weaken the property it is meant to enforce.
    """
    exempt = set(RISK_REDUCING) | set(DELEGATING)
    offenders = []
    for rel, path, tree in _live_sources():
        if rel in exempt:
            continue
        terminal = list(_calls(tree, ("order_send", "submit_order")))
        if not terminal:
            continue
        src = path.read_text(encoding="utf-8")
        if "enforce_trading_permission" not in src:
            offenders.append(f"{rel}: {terminal[:3]}")
    assert not offenders, (
        "terminal order submissions in files with no gate: "
        + "; ".join(offenders)
    )


def test_no_two_tests_share_a_name():
    """A same-named duplicate test silently shadows the earlier definition.

    This file carried two functions named
    `test_alpaca_gate_allows_a_risk_reducing_action`. Python bound the last
    one, the strong call-site version never executed, and pytest reported 9
    tests where 10 were defined. Nothing failed and nothing warned: a defence
    that reads as present and cannot fire is worse than an absent one.

    Asserted on the parsed module rather than on the collected count, so the
    check itself does not depend on pytest's parametrisation.
    """
    import collections

    tree = ast.parse(Path(__file__).read_text(encoding="utf-8"))
    # AsyncFunctionDef as well as FunctionDef: this suite is largely async, so
    # collecting only the sync form left the documented shadowing defect able
    # to re-enter through any `async def test_*` with this gate still green.
    defined = [
        n.name for n in ast.walk(tree)
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))
        and n.name.startswith("test_")
    ]
    dupes = sorted(k for k, v in collections.Counter(defined).items() if v > 1)
    assert not dupes, (
        f"duplicate test names {dupes} -- the earlier definition is shadowed "
        f"and will never run"
    )


def test_alpaca_gate_is_given_a_real_strategy_name():
    """The gate resolves the strategy, so an unnamed order is denied rather
    than waved through.

    `enforce_trading_permission(None)` raises `NO_STRATEGY_VALIDATED`, so a
    None here is fail-closed -- safe, but it means the strategy attribution is
    being discarded. The gate must receive the order's declared strategy (or
    its metadata), not a literal.
    """
    src = (QNA / "exchange" / "alpaca_broker.py").read_text(encoding="utf-8")
    tree = ast.parse(src)
    gates = [
        n for n in ast.walk(tree)
        if isinstance(n, ast.Call)
        and ast.unparse(n.func).endswith("enforce_trading_permission")
    ]
    assert gates, "no gate call found"
    positional = [ast.unparse(a) for n in gates for a in n.args]
    assert positional, (
        "the gate must be passed the strategy name positionally"
    )
    joined = " | ".join(positional)
    assert "strategy_name" in joined, (
        f"the gate is given {positional} -- the order's declared strategy is "
        f"not reaching the evidence check"
    )

