"""Lessons must reach both the operator surface and the LLM prompt.

The store existed, but nothing read it: `SelfCorrection.get_prompt` had zero
callers and no HTTP route exposed `list_lessons`. Advisory memory that no
surface can see is indistinguishable from no memory at all.
"""

from __future__ import annotations

import asyncio

from quant_nanggroe.engine.agentic.self_correction import LessonSeverity, SelfCorrection


def test_lessons_route_is_mounted():
    from quant_nanggroe.api.app import create_app

    paths = create_app().openapi()["paths"]
    assert "/api/lessons" in paths
    assert "/api/export/trades" in paths or any(p.startswith("/api/export") for p in paths)


def test_list_lessons_returns_recorded_items(monkeypatch, tmp_path):
    from quant_nanggroe.api.routes import lessons as route

    store = SelfCorrection(tmp_path / "lessons.json")
    store.record("risk", "Stop widened twice", severity=LessonSeverity.WARNING)
    monkeypatch.setattr(route, "_store", lambda: store)

    payload = asyncio.run(route.list_lessons())
    assert payload["available"] is True
    assert payload["lessons"][0]["summary"] == "Stop widened twice"
    assert payload["stats"]["total"] == 1


def test_lesson_context_is_empty_when_store_raises():
    from quant_nanggroe.engine.agentic.autonomous import AutonomousPipeline

    class _Broken:
        def get_prompt(self):
            raise OSError("disk gone")

    pipeline = AutonomousPipeline()
    pipeline.correction = _Broken()
    assert pipeline._lesson_context() == ""


def test_llm_prompt_carries_lesson_text(tmp_path):
    from quant_nanggroe.engine.agentic.autonomous import AutonomousPipeline

    seen: list[str] = []

    class _Router:
        async def chat(self, prompt, tier=None, temperature=0.0):
            seen.append(prompt)

            class _R:
                content = '{"action":"hold","reason":"lesson applied","confidence":0.5}'

            return _R()

    store = SelfCorrection(tmp_path / "lessons.json")
    store.record("entry", "Do not chase gap opens", severity=LessonSeverity.WARNING)

    pipeline = AutonomousPipeline()
    pipeline.correction = store
    pipeline._llm_router = _Router()

    result = asyncio.run(pipeline._llm_reason("EURUSD", "buy", 0.7))
    assert seen and "Do not chase gap opens" in seen[0]
    assert "[END LESSONS]" in seen[0]
    assert result["reason"] == "lesson applied"
