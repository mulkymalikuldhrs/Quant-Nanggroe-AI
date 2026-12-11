"""The companion must be able to describe itself, and must not swallow other intents.

`/api/assistant/chat` could report positions, P&L and strategy scorecards, and
could not report **its own condition**. The most natural question an owner asks
a companion — "how are you?", "why can't you trade?" — matched the `help` or
`status` patterns and was answered with a command list or a balance.

Two properties are pinned:

1. **Self-knowledge is reachable**, and when the system cannot reach its own
   loop it says so *with the reason* instead of pretending to be fine.
2. **Adding that intent did not steal the others.** A new regex placed after
   `help` would answer "I didn't understand" to the most natural thing an
   owner says, so each pre-existing intent is asserted alongside it.
"""

from __future__ import annotations

import types

import pytest

from quant_nanggroe.api.routes import assistant


class _Pipeline:
    def __init__(self, verdict="HEALTHY", statements=("I am flat because nothing qualified",),
                 anomalies=()):
        self._r = types.SimpleNamespace(
            verdict=verdict, statements=list(statements),
            metrics={"equity": 1000.0}, anomalies=list(anomalies),
        )

    def reflect_self(self):
        return self._r


@pytest.fixture
def live(monkeypatch):
    pipe = _Pipeline()
    import quant_nanggroe.api.routes.autonomous as auto
    monkeypatch.setattr(auto, "get_live_pipeline", lambda: (pipe, None))
    return pipe


@pytest.fixture
def unreachable(monkeypatch):
    import quant_nanggroe.api.routes.autonomous as auto
    monkeypatch.setattr(
        auto, "get_live_pipeline",
        lambda: (None, "RuntimeError: no MT5 account connected"),
    )


class TestCompanionKnowsItself:
    def test_it_reports_its_own_verdict(self, live):
        out = assistant._handle_self()
        assert out["intent"] == "self"
        assert "HEALTHY" in out["reply"]

    def test_it_surfaces_anomalies_it_detected_in_itself(self, monkeypatch):
        import quant_nanggroe.api.routes.autonomous as auto
        pipe = _Pipeline(verdict="DEGRADED", anomalies=["losing streak of 5"])
        monkeypatch.setattr(auto, "get_live_pipeline", lambda: (pipe, None))
        out = assistant._handle_self()
        assert "DEGRADED" in out["reply"]
        assert "losing streak of 5" in out["reply"]

    def test_an_unreachable_loop_is_named_not_hidden(self, unreachable):
        """The honest case, and the one that matters most right now.

        The system is blocked by operator configuration. A companion that
        reported "all fine" here would be actively misleading.
        """
        out = assistant._handle_self()
        assert "no MT5 account connected" in out["reply"]
        assert "HEALTHY" not in out["reply"]

    @pytest.mark.asyncio
    async def test_the_question_reaches_it(self, live):
        out = await assistant.chat(
            assistant.ChatMessage(message="how are you?"),
            request=None,
        )
        assert out["intent"] == "self", (
            "'how are you?' must not fall through to help or status"
        )

    @pytest.mark.asyncio
    async def test_why_cant_you_trade_reaches_it(self, unreachable):
        out = await assistant.chat(
            assistant.ChatMessage(message="why can't you trade?"),
            request=None,
        )
        assert out["intent"] == "self"
        assert "no MT5 account connected" in out["reply"]


class TestOtherIntentsSurvive:
    """The regression this addition could cause: a greedy self-pattern.

    Each case is the pre-existing behaviour. If the new pattern is ordered
    wrong, these fail — which is why they are asserted here rather than
    assumed.
    """

    @pytest.mark.asyncio
    @pytest.mark.parametrize("message,expected", [
        ("show me positions", "positions"),
        ("what's the pnl", "status"),
        ("strategy scorecard", "scorecard"),
        ("allocation", "allocation"),
    ])
    async def test_existing_intents_still_route(self, message, expected, live, monkeypatch):
        # Neutralise the other handlers so the ROUTE is what is under test.
        for name, intent in (("_handle_positions", "positions"),
                             ("_handle_status", "status"),
                             ("_handle_scorecard", "scorecard"),
                             ("_handle_allocation", "allocation")):
            monkeypatch.setattr(
                assistant, name,
                (lambda _i: (lambda _m: {"reply": "x", "intent": _i}))(intent),
            )

        out = await assistant.chat(assistant.ChatMessage(message=message), request=None)
        assert out["intent"] == expected, f"{message!r} was stolen by the self intent"

    @pytest.mark.asyncio
    async def test_help_still_answers_help(self, live):
        out = await assistant.chat(assistant.ChatMessage(message="help"), request=None)
        assert out["intent"] == "help"

    @pytest.mark.asyncio
    async def test_close_still_reaches_its_special_case(self, live):
        """`close EURUSD` is matched by no pattern and handled before the loop."""
        import asyncio
        import inspect

        src = inspect.getsource(assistant.chat)
        close_at = src.index("close_match")
        patterns_at = src.index("_INTENT_PATTERNS")
        assert close_at < patterns_at, (
            "the close special-case must run before the regex router"
        )


class TestSelfIsInTheLLMContext:
    def test_the_model_is_told_the_system_condition(self, live):
        """Otherwise the model answers "why no trades?" from an empty book.

        An empty position list reads as "nothing qualified", when the truth is
        that the system could not trade at all.
        """
        ctx = assistant._gather_context()
        assert "self-assessment" in ctx or "cannot reach" in ctx

    def test_context_gathering_never_raises_on_a_dead_pipeline(self, unreachable):
        """The LLM path must not 500 because self-knowledge failed."""
        assert isinstance(assistant._gather_context(), str)