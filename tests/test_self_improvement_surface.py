"""Tests for the self-improvement surface: scheduler, endpoints, companion intent.

The orchestrator's decisions are covered in
``test_self_improvement_orchestrator.py``. These pin the parts a caller
touches — that the weekly gate is actually gated on a week, that the endpoints
report rather than fabricate, and that the companion answers questions about
its own learning.
"""
from __future__ import annotations

import inspect
import time
from types import SimpleNamespace

import pytest

from quant_nanggroe.api.routes import assistant
from quant_nanggroe.api.routes import autonomous as routes
from quant_nanggroe.engine.agentic import self_improvement as si
from quant_nanggroe.security.auth import UserRole

# ── The weekly cadence ──────────────────────────────────────────────────────

class _StubPipeline:
    """The smallest thing the scheduler needs, with a countable review."""

    def __init__(self, lifecycle=None):
        self._lifecycle = lifecycle or object()
        self._strategy_evolver = None
        self._last_self_improvement = 0.0
        self.calls = 0

    def run_self_improvement_review(self, force: bool = False):
        return self.run_review_impl(force)

    def run_review_impl(self, force):
        self.calls += 1
        self._last_self_improvement = time.time()
        return {"ran": True, "reviewed": 0}


class TestWeeklyCadence:
    def test_the_gate_is_weekly_by_default(self):
        """A per-cycle gate would let one bad hour retire a strategy."""
        assert si.__doc__ is not None
        src = inspect.getsource(
            __import__(
                "quant_nanggroe.engine.agentic.autonomous",
                fromlist=["AutonomousPipeline"],
            ).AutonomousPipeline.run_self_improvement_review
        )
        assert "604800" in src, "the default interval must be one week in seconds"

    def test_the_batch_loop_actually_calls_the_review(self):
        """A gate nothing calls does not run.

        The method was reachable from the API and defined on the pipeline, and
        still no cycle invoked it — the same "wired" look that a class-name
        grep gives you. This fails if the call is removed from `run_batch`.
        """
        import ast

        from quant_nanggroe.engine.agentic import autonomous as amod

        src = inspect.getsource(amod.AutonomousPipeline.run_batch)
        tree = ast.parse(src.lstrip())
        called = {
            node.func.attr
            for node in ast.walk(tree)
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
        }
        assert "run_self_improvement_review" in called, (
            "run_batch does not call the review — the gate is unreachable"
        )

    def test_the_cadence_check_is_real_not_a_stub(self):
        """The weekly gate must be reached through the real scheduler."""
        from quant_nanggroe.engine.agentic.autonomous import AutonomousPipeline

        pipeline = object.__new__(AutonomousPipeline)
        pipeline._lifecycle = object()
        pipeline._strategy_evolver = None
        pipeline._last_self_improvement = time.time()

        blocked = pipeline.run_self_improvement_review()
        assert blocked["ran"] is False
        assert "reason" in blocked, "a silent skip reads as a clean review"

    def test_force_bypasses_the_cadence(self):
        from quant_nanggroe.engine.agentic.autonomous import AutonomousPipeline

        pipeline = object.__new__(AutonomousPipeline)
        pipeline._lifecycle = object()
        pipeline._strategy_evolver = None
        # Pretend a review just ran.
        pipeline._last_self_improvement = time.time()

        blocked = pipeline.run_self_improvement_review()
        assert blocked["ran"] is False
        assert "reason" in blocked

        # force=True proceeds even though the week has not elapsed.
        ran = pipeline.run_self_improvement_review(force=True)
        assert ran["ran"] is True
        assert "reviewed" in ran


# ── Endpoints report, they do not fabricate ─────────────────────────────────

class TestEndpoints:
    @pytest.mark.asyncio
    async def test_status_without_a_pipeline_says_so(self, monkeypatch):
        monkeypatch.setattr(routes, "get_live_pipeline", lambda: (None, "not built"))
        out = await routes.get_self_improvement()

        assert out["available"] is False
        assert out["reason"] == "not built"

    @pytest.mark.asyncio
    async def test_status_reports_the_next_review_time(self, monkeypatch):
        pipeline = _StubPipeline()
        pipeline._last_self_improvement = time.time()
        monkeypatch.setattr(routes, "get_live_pipeline", lambda: (pipeline, None))

        out = await routes.get_self_improvement()
        assert out["available"] is True
        assert out["interval_seconds"] == 604800
        assert out["seconds_until_due"] > 0

    @pytest.mark.asyncio
    async def test_never_reviewed_is_distinct_from_just_reviewed(self, monkeypatch):
        fresh = _StubPipeline()
        fresh._last_self_improvement = 0.0
        monkeypatch.setattr(routes, "get_live_pipeline", lambda: (fresh, None))

        out = await routes.get_self_improvement()
        assert out["never_reviewed"] is True
        assert out["last_review_epoch"] is None

    @pytest.mark.asyncio
    async def test_review_without_a_pipeline_does_not_run(self, monkeypatch):
        monkeypatch.setattr(routes, "get_live_pipeline", lambda: (None, "not built"))
        out = await routes.run_self_improvement_review(
            SimpleNamespace(
                state=SimpleNamespace(user_id="trader", user_role=UserRole.TRADER)
            )
        )

        assert out["ran"] is False
        assert out["reason"] == "not built"


# ── The companion can talk about its own learning ───────────────────────────

class TestCompanionEvolutionIntent:
    @pytest.mark.parametrize("message", [
        "how are you improving?",
        "what are you doing about my losing strategies",
        "are you self improving",
        "did you kill any strategies",
        "which strategies did you retire",
    ])
    def test_the_question_reaches_the_gate(self, message):
        for pattern, handler_name in assistant._INTENT_PATTERNS:
            import re
            if re.search(pattern, message):
                assert handler_name == "_handle_evolution", (
                    f"{message!r} reached {handler_name}"
                )
                break
        else:
            pytest.fail(f"{message!r} matched no intent")

    @pytest.mark.asyncio
    async def test_the_companion_answers(self, live_pipeline):
        out = await assistant.chat(
            assistant.ChatMessage(message="how are you improving?"), request=None
        )
        assert out["intent"] == "evolution"
        assert "gate" in out["reply"].lower()

    @pytest.mark.asyncio
    async def test_an_unreachable_loop_is_reported_not_guessed(self, monkeypatch, live_pipeline):
        from quant_nanggroe.api.routes import autonomous as aroutes
        monkeypatch.setattr(aroutes, "get_live_pipeline", lambda: (None, "boom"))

        out = await assistant.chat(
            assistant.ChatMessage(message="what are you doing about losing strategies"),
            request=None,
        )
        assert out["intent"] == "evolution"
        assert "boom" in out["reply"]

    def test_the_llm_context_carries_the_lifecycle(self):
        """Without this, a grounded model reads an empty book as 'nothing
        qualified' — the G-29 failure one level up."""
        src = inspect.getsource(assistant._gather_context)
        assert "_handle_evolution" in src


# ── Existing intents are not shadowed ───────────────────────────────────────

class TestOtherIntentsSurvive:
    @pytest.mark.parametrize("message,expected", [
        ("show me positions", "positions"),
        ("what's the pnl", "status"),
        ("strategy scorecard", "scorecard"),
        ("allocation", "allocation"),
    ])
    def test_existing_intents_still_route(self, message, expected):
        import re
        for pattern, handler_name in assistant._INTENT_PATTERNS:
            if re.search(pattern, message):
                assert handler_name == f"_handle_{expected}", (
                    f"{message!r} now routes to {handler_name}"
                )
                break
        else:
            pytest.fail(f"{message!r} matched no intent")


@pytest.fixture
def live_pipeline(monkeypatch):
    """Point the companion at a stub pipeline that answers self-reflection."""
    from quant_nanggroe.api.routes import autonomous as aroutes

    class _P:
        def reflect_self(self):
            class _R:
                verdict = "HEALTHY"
                statements = ["book is flat"]
                metrics = {}
                anomalies = []
            return _R()

    monkeypatch.setattr(aroutes, "get_live_pipeline", lambda: (_P(), None))
    return _P()

# ── The production builder wires the TUNE arm ───────────────────────────────

class TestOrchestratorBuilder:
    def test_builder_supplies_param_access_to_the_tune_arm(self):
        """A builder without param_getter/applier makes TUNE structurally
        impossible: every review degrades to INSUFFICIENT_DATA while the API
        still reports a weekly gate. Pin the wiring, not just the class."""
        orch = si.build_orchestrator_from_pipeline(_StubPipeline())

        assert orch is not None
        assert orch._param_getter is not None
        assert orch._param_applier is not None
        # Negative control: no lifecycle means no evidence source; the builder
        # must refuse instead of returning an orchestrator that reviews nothing.
        assert si.build_orchestrator_from_pipeline(None) is None

        class _NoLifecycle:
            _lifecycle = None
            _strategy_evolver = None

        assert si.build_orchestrator_from_pipeline(_NoLifecycle()) is None
