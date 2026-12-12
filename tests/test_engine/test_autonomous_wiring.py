"""Wiring smoke: account auto-detect fail-closed, strategy evaluator review."""
from __future__ import annotations


def test_discover_accounts_fail_closed_no_mt5():
    """discover_accounts returns list (empty if MT5 absent), never raises."""
    from quant_nanggroe.engine.execution.account_discovery import discover_accounts

    accts = discover_accounts()
    assert isinstance(accts, list)


def test_discover_active_account_none_or_object():
    from quant_nanggroe.engine.execution.account_discovery import discover_active_account

    acc = discover_active_account()
    assert acc is None or hasattr(acc, "login")


def test_strategy_evaluator_review_all_returns_list(tmp_path):
    """review_all works against a fresh temp eval DB, returns list."""
    from quant_nanggroe.engine.agentic.strategy_evaluator import StrategyEvaluator

    ev = StrategyEvaluator(
        journal_db=tmp_path / "j.db",
        eval_db=tmp_path / "e.db",
    )
    report = ev.review_all()
    assert isinstance(report, list)
    assert report == []  # empty outcomes -> empty report


def test_strategy_evaluator_is_strategy_enabled_default_false(tmp_path):
    """NEGATIVE CONTROL: no strategy_stats row is missing evidence, not consent.

    The gate used to return True for an empty table, which let an unevaluated
    strategy trade. Missing evidence is DENY.
    """
    from quant_nanggroe.engine.agentic.strategy_evaluator import StrategyEvaluator

    ev = StrategyEvaluator(
        journal_db=tmp_path / "j.db",
        eval_db=tmp_path / "e.db",
    )
    assert ev.is_strategy_enabled("any_strategy") is False
