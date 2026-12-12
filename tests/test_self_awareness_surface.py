"""Self-awareness must be reachable, and its refusals must be distinguishable.

`GET /api/autonomous/self-awareness` answered **500 on every call** while a
working implementation sat unreachable behind it: `AutonomousPipeline` carries
a live `SelfAware` (`reflect_self()`, `engine/agentic/autonomous.py:435`) and
the route called `get_orchestrator()`, which raises 501 unconditionally.

Two defects, one cause — nothing tested these routes:

1. **The working path was unreachable.** A capability that runs every cycle had
   no HTTP surface, so the dashboard's self-awareness panel could only ever
   render its error branch.
2. **A deliberate 501 rendered as a 500.** Every handler did
   `except (ImportError, ModuleNotFoundError): raise 501` followed by
   `except Exception: raise 500`. `HTTPException` IS an `Exception`, so the
   broad handler swallowed the 501 and told the caller "broken". That is the
   exact confusion `get_orchestrator`'s own docstring says to avoid — the
   archived orchestrator reported as a defect.

The distinction asserted here is between three facts that all used to look like
one: *the pipeline has not run yet*, *the pipeline says it is degraded*, and
*this capability was deliberately archived*.
"""

from __future__ import annotations

import pytest
from fastapi import HTTPException

from quant_nanggroe.api.routes import autonomous as routes


class _Pipeline:
    """Stands in for the live pipeline. `reflect_self()` is the real seam."""

    def __init__(self, verdict="HEALTHY", statements=("I am fine because it is true",),
                 anomalies=()):
        self._reflection = types.SimpleNamespace(
            verdict=verdict, statements=list(statements),
            metrics={"equity": 1000.0}, anomalies=list(anomalies),
        )

    def reflect_self(self):
        return self._reflection


import types  # noqa: E402  (used by the stub above)


@pytest.fixture
def no_pipeline(monkeypatch):
    monkeypatch.setattr(routes, "get_live_pipeline", lambda: (None, "not built"))


@pytest.fixture
def live_pipeline(monkeypatch):
    pipe = _Pipeline()
    monkeypatch.setattr(routes, "get_live_pipeline", lambda: (pipe, None))
    return pipe
class TestSelfAwarenessIsReachable:
    @pytest.mark.asyncio
    async def test_a_running_pipeline_answers_with_its_own_reflection(self, live_pipeline):
        """The whole point: the live capability must be readable.

        This returned 500 on every call while `reflect_self()` ran on every
        cycle in the trading pipeline.
        """
        out = await routes.get_self_awareness()
        assert out["available"] is True
        assert out["reflection"]["verdict"] == "HEALTHY"
        assert out["reflection"]["statements"]
        assert out["reflection"]["metrics"] == {"equity": 1000.0}
        assert "timestamp" in out

    @pytest.mark.asyncio
    async def test_anomalies_survive_the_transport(self, monkeypatch):
        """An anomaly dropped in transit is an anomaly never reported."""
        pipe = _Pipeline(verdict="DEGRADED", anomalies=["losing streak of 5"])
        monkeypatch.setattr(routes, "get_live_pipeline", lambda: (pipe, None))
        out = await routes.get_self_awareness()
        assert out["reflection"]["verdict"] == "DEGRADED"
        assert out["reflection"]["anomalies"] == ["losing streak of 5"]

    @pytest.mark.asyncio
    async def test_an_unbuilt_pipeline_is_not_reported_as_a_failure(self, no_pipeline):
        """'Nothing has run yet' and 'reflection is broken' are different facts.

        Collapsing them teaches an operator to ignore this endpoint.
        """
        out = await routes.get_self_awareness()
        assert out["available"] is False
        assert out["reflection"] is None
        assert "could not be reached" in out["detail"]
        assert out["reason"] == "not built", "the reason must travel with the refusal"


class TestArchivedIsNotBroken:
    def test_the_orchestrator_still_refuses_deliberately(self):
        """The archive decision stands — 501, and never an ImportError."""
        with pytest.raises(HTTPException) as exc:
            routes.get_orchestrator()
        assert exc.value.status_code == 501
    def test_a_501_is_not_downgraded_to_500(self):
        """The defect: `HTTPException` IS an `Exception`.

        Every handler's broad `except Exception` swallowed the deliberate 501
        and answered 500, reporting an archived capability as broken. Each
        remaining archived handler is asserted individually, because fixing
        one and leaving the rest is how this shape survives.
        """
        import ast
        import inspect
        import textwrap

        tree = ast.parse(textwrap.dedent(inspect.getsource(routes)))
        checked = 0
        for node in ast.walk(tree):
            if not isinstance(node, ast.AsyncFunctionDef):
                continue
            body = ast.dump(ast.Module(body=node.body, type_ignores=[]))
            if "get_orchestrator" not in body:
                continue
            checked += 1
            handlers = [
                h for h in ast.walk(node)
                if isinstance(h, ast.ExceptHandler)
            ]
            order = [ast.unparse(h.type) if h.type else "bare" for h in handlers]
            if "HTTPException" not in order:
                raise AssertionError(
                    f"{node.name} downgrades a deliberate 501 to a 500"
                )
            # The re-raise must come BEFORE the broad handler, or it is dead code.
            if order.index("HTTPException") > order.index("Exception"):
                raise AssertionError(
                    f"{node.name} catches Exception before re-raising "
                    "HTTPException, so the 501 is still swallowed"
                )
        # Four endpoints still route through the archived orchestrator; the
        # rest now use the live agentic pipeline. The floor keeps this check
        # non-vacuous if those routes are ever refactored away entirely.
        assert checked >= 4, f"expected the archived-route handlers, found {checked}"




class TestPipelineLookupNeverRaises:
    def test_a_missing_module_yields_none_and_a_reason(self, monkeypatch):
        """An unreachable pipeline is a state, not an exception.

        The reason travels with it. A bare `None` for both "not built" and
        "broken" is the failure-rendered-as-a-status defect this repo has now
        produced four times.
        """
        import builtins

        real_import = builtins.__import__

        def _boom(name, *a, **k):
            if "engine.agentic.autonomous" in name:
                raise ImportError("simulated")
            return real_import(name, *a, **k)

        monkeypatch.setattr(builtins, "__import__", _boom)
        pipeline, reason = routes.get_live_pipeline()
        assert pipeline is None
        assert "ImportError" in reason and "simulated" in reason

    def test_a_pipeline_that_cannot_be_built_reports_why(self, monkeypatch):
        """Construction failure must not become a 500, and must not vanish."""
        import quant_nanggroe.engine.agentic.autonomous as mod

        def _raise():
            raise RuntimeError("pipeline construction failed")

        monkeypatch.setattr(mod, "get_autonomous_pipeline", _raise)
        pipeline, reason = routes.get_live_pipeline()
        assert pipeline is None
        assert "RuntimeError" in reason
        assert "construction failed" in reason


class TestRoleGateUnchanged:
    def test_self_awareness_is_read_only_and_needs_no_trader_role(self):
        """Reading one's own state must not require trade authority.

        This is a GET that observes. Gating it would hide the system's
        condition from exactly the operator diagnosing it.
        """
        import inspect

        assert "_require_trader" not in inspect.getsource(routes.get_self_awareness)