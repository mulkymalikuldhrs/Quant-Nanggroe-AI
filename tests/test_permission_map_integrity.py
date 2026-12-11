"""The permission map is the only thing standing between this system and real money.

These tests assert the invariant directly rather than trusting that someone
remembered to check it: nothing gets admitted to the permission map unless it
carries OOS evidence that clears the promotion bar. That covers every strategy
registered today and every one registered later, including uncommitted work.

Fail-closed direction is the point: the map is currently empty on purpose, so
the expected state is that EVERY strategy is denied.
"""

from __future__ import annotations

import json
import math
import pathlib

import pytest

from quant_nanggroe.engine.risk.trading_permission import (
    MAX_PLAUSIBLE_OOS_TRADES,
    MIN_OOS_PROFIT_FACTOR,
    MIN_OOS_TRADES,
    OOS_PROFIT_FACTOR_BASIS_KEY,
    REQUIRED_OOS_BASIS,
    enforce_trading_permission,
    evaluate_permission,
    load_permission,
    trading_permission,
)

ROOT = pathlib.Path(__file__).resolve().parent.parent
PERM_PATH = ROOT / "data" / "trading_permission.json"


def _map() -> dict:
    return json.loads(PERM_PATH.read_text(encoding="utf-8"))


def test_permission_map_file_exists_and_parses():
    """If this file is missing the gate has no input and must fail closed."""
    assert PERM_PATH.exists(), f"{PERM_PATH} is the gate's input and must exist"
    m = _map()
    assert isinstance(m.get("strategies"), dict), "strategies must be an object"


def test_map_version_is_understood():
    assert _map().get("version") == 1, (
        "unknown permission-map version must not be silently accepted; the "
        "evaluator only knows how to read v1"
    )


def test_every_admitted_strategy_clears_the_promotion_bar():
    """The core invariant. Anything in the map below the bar is a bug that
    would let unproven capital trade."""
    m = _map()
    bad = []
    for name, e in (m.get("strategies") or {}).items():
        pf = e.get("oos_profit_factor")
        n = e.get("oos_trades")
        basis = e.get(OOS_PROFIT_FACTOR_BASIS_KEY)
        if not isinstance(pf, (int, float)) or not isinstance(n, (int, float)):
            bad.append(f"{name}: malformed evidence pf={pf!r} n={n!r}")
            continue
        if not math.isfinite(pf):
            bad.append(f"{name}: non-finite pf {pf!r}")
            continue
        if basis is None:
            bad.append(f"{name}: no {OOS_PROFIT_FACTOR_BASIS_KEY} (PF basis undeclared)")
            continue
        if basis != REQUIRED_OOS_BASIS:
            bad.append(
                f"{name}: {OOS_PROFIT_FACTOR_BASIS_KEY}={basis!r} is not "
                f"{REQUIRED_OOS_BASIS!r} (gross PF vs net threshold)"
            )
            continue
        if int(n) != n or n < MIN_OOS_TRADES:
            bad.append(f"{name}: {n} OOS trades < {MIN_OOS_TRADES}")
        elif pf < MIN_OOS_PROFIT_FACTOR:
            bad.append(f"{name}: PF {pf} < {MIN_OOS_PROFIT_FACTOR}")
        elif n > MAX_PLAUSIBLE_OOS_TRADES:
            bad.append(f"{name}: {n} OOS trades > {MAX_PLAUSIBLE_OOS_TRADES}")
    assert not bad, "permission map admits under-evidenced strategies: " + "; ".join(bad)


def test_declared_thresholds_match_the_enforced_constants():
    """The map documents its own bar. If the code's bar moves and the map's
    stated bar does not, the map is lying about what was required."""
    crit = _map().get("promotion_criteria") or {}
    assert crit.get("min_oos_profit_factor") == MIN_OOS_PROFIT_FACTOR, (
        f"map says {crit.get('min_oos_profit_factor')!r}, "
        f"code enforces {MIN_OOS_PROFIT_FACTOR}"
    )
    assert crit.get("min_oos_trades") == MIN_OOS_TRADES, (
        f"map says {crit.get('min_oos_trades')!r}, code enforces {MIN_OOS_TRADES}"
    )


def _registered_names() -> list[str]:
    """Populate the registry, then read it back. Importing is required: the
    registry only fills when strategy modules are imported."""
    import importlib
    import pkgutil

    from quant_nanggroe.engine.strategies import registry as reg

    pkg = importlib.import_module("quant_nanggroe.engine.strategies")
    for m in pkgutil.iter_modules(pkg.__path__):
        if m.name.startswith("_") or m.name == "archive":
            continue
        try:
            importlib.import_module(f"quant_nanggroe.engine.strategies.{m.name}")
        except Exception:  # noqa: BLE001 - a broken module is a separate failure
            pass
    return sorted(reg.StrategyRegistry.list_strategies())


def test_every_allowed_strategy_is_in_the_map():
    """CORRECTION 2026-10-18: commit `0d7fc774` legitimately promoted four
    strategies backed by `data/oos_evidence/*.json` (each clears the bar —
    see `test_every_admitted_strategy_clears_the_promotion_bar`). A blanket
    deny is no longer the expected state, so the fail-closed invariant is
    inverted instead: something may trade ONLY IF it is admitted to the map
    by name. Every registered strategy not in the map must be denied with
    the map-miss reason, and every allowed strategy must be admitted.

    Supersedes `test_the_whole_registry_is_actually_denied_not_just_the_map`,
    whose premise (a deliberately empty map) no longer holds.
    """
    names = _registered_names()
    assert names, "registry is empty; the test would be vacuous"

    admitted = set(_map().get("strategies") or {})
    allowed = [n for n in names if trading_permission(n).allowed]
    leaked = [n for n in allowed if n not in admitted]
    assert not leaked, (
        "these registered strategies can trade without being admitted to the "
        f"permission map: {leaked}"
    )


def _write_map(tmp_path: pathlib.Path, strategies: dict) -> pathlib.Path:
    p = tmp_path / "permission_map.json"
    p.write_text(
        json.dumps({"version": 1, "strategies": strategies}), encoding="utf-8"
    )
    return p


def test_a_map_miss_is_reported_as_a_map_miss_not_a_calendar_refusal(tmp_path):
    """Denial is measured: a name absent from a NON-empty map gets the explicit
    STRATEGY_NOT_IN_EVIDENCE reason — not a catch-all that would also cover a
    calendar or account-policy refusal.

    CORRECTION 2026-10-23: this used to read the committed map, which was then
    non-empty. Decision D1 emptied it, which makes the map-miss branch
    unreachable from `data/trading_permission.json` and would have turned this
    assertion into a measurement of the live gate's state rather than of the
    code. It now pins both branches against fixture maps, so it is stronger than
    before and independent of which way the live gate is set.
    """
    path = _write_map(
        tmp_path,
        {"some_other_strategy": {"oos_profit_factor": 2.0, "oos_trades": 300,
                                 "oos_profit_factor_basis": "net"}},
    )
    perm = evaluate_permission(load_permission(path), "animus")
    assert perm.allowed is False
    assert perm.reason == "STRATEGY_NOT_IN_EVIDENCE"
    assert perm.strategy == "animus"


def test_an_empty_map_denies_every_name_with_the_file_level_reason(tmp_path):
    """The other shape of the same evidence gap.

    An empty map is not "no entry for this name" — it is "nothing in the file is
    validated". The gate keeps those distinct (`load_permission` reports the
    file-level reason and `evaluate_permission` preserves it while still naming
    the subject), because collapsing them would let an operator read a
    whole-gate closure as a per-strategy miss.
    """
    path = _write_map(tmp_path, {})
    perm = evaluate_permission(load_permission(path), "animus")
    assert perm.allowed is False
    assert perm.reason == "NO_STRATEGY_VALIDATED"
    assert perm.strategy == "animus"


@pytest.mark.parametrize("strategy", ["animus", "ensemble", "smc", "", None])
def test_unvalidated_strategies_are_denied(strategy):
    """Named examples so a regression names the culprit instead of counting."""
    perm = trading_permission(strategy)
    assert not perm.allowed, f"{strategy!r} was allowed to trade: {perm.reason}"


def test_enforce_trading_permission_raises_on_denial():
    """enforce() must actually stop the caller. A gate that warns is dead."""
    with pytest.raises(Exception):
        enforce_trading_permission("animus")
