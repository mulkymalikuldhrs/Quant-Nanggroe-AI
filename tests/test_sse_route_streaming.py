"""The assistant SSE endpoint must carry REAL provider deltas — or fail loudly.

THE INVARIANT
  Every byte the browser renders during a "stream" came from a provider delta
  frame. Nothing else is permitted to reach the screen. A stream that opens,
  reports 200, and then says nothing is the exact failure this endpoint was
  written to prevent: it renders in the UI as a healthy agent that went quiet,
  and a user cannot tell it apart from a model that chose to be terse.

  So the contract is not "it returns text/event-stream". It is:

    1. deltas arrive, in order, and their concatenation is the reply;
    2. the body ALWAYS terminates in exactly one terminal frame — `done` or
       `error` — and never in silence;
    3. an unreachable provider is an `error` frame, never an empty 200.

WHY THESE TESTS STUB AT `NIMProvider`
  `stream_chat` reaches the network. The subject here is the ROUTE — its wire
  format, its ordering, and its failure behaviour — so the provider is
  replaced at the class boundary with a stub whose deltas are fixed literals.
  Nothing here opens a socket, and the stub makes the expected byte sequence
  knowable in advance, which is what lets the assertions be falsifiable rather
  than "something was rendered".

MUTATION NOTE
  Each failure-path test here was mutation-checked: swallowing the provider
  exception and returning an empty 200 stream makes it FAIL. A mutation that
  matches nothing produces a vacuous green, so the mutation is asserted to
  have applied before its result is believed.
"""
from __future__ import annotations

import json
from typing import Any, Dict, List

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from quant_nanggroe.api.routes import assistant as assistant_routes


# Live-system context is irrelevant to the wire contract and would reach MT5
# and the journal on every call. Replaced once, here, so the tests measure the
# route rather than this workstation's account state.
@pytest.fixture(autouse=True)
def _no_live_context(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(assistant_routes, "_gather_context", lambda: "LIVE CONTEXT")


DELTAS = ["Net ", "P&L ", "is ", "+412.55", "."]

BODY = {"message": "what is the P&L", "history": []}


class StubProvider:
    """Replaces NIMProvider.stream_chat with a fixed, ordered delta sequence."""

    def __init__(self, deltas: List[str]) -> None:
        self._deltas = deltas
        self.calls: List[Dict[str, Any]] = []

    async def stream_chat(self, prompt: str, **kwargs: Any):
        self.calls.append({"prompt": prompt, **kwargs})
        for delta in self._deltas:
            yield delta


def _client() -> TestClient:
    """Mount only the assistant router — no app boot, no services, no MT5."""
    app = FastAPI()
    app.include_router(assistant_routes.router, prefix="/api")
    return TestClient(app)


def _frames(text: str) -> List[Dict[str, Any]]:
    """Parse an SSE body into its frames.

    Deliberately written against the wire bytes, not against the route's
    internals: it splits on the blank-line record separator and strips the
    literal `data: ` prefix, so a change to the frame encoding breaks this
    parser rather than being silently accommodated.
    """
    frames = []
    for record in text.split("\n\n"):
        record = record.strip()
        if not record:
            continue
        assert record.startswith("data: "), f"frame is not a data frame: {record!r}"
        frames.append(json.loads(record[len("data: "):]))
    return frames


def _install(monkeypatch: pytest.MonkeyPatch, provider: Any) -> None:
    """Bind a stub in place of NIMProvider, at the module the route imports."""
    import quant_nanggroe.engine.nim_provider as nim

    monkeypatch.setattr(nim, "NIMProvider", lambda *a, **k: provider)


# ── Contract 1: real deltas, in order, terminated by `done` ───────────

def test_stream_returns_event_stream_content_type(monkeypatch: pytest.MonkeyPatch):
    """Asserted from the response header, not by reading the source."""
    _install(monkeypatch, StubProvider(DELTAS))

    resp = _client().post("/api/assistant/chat_stream", json=BODY)

    assert resp.status_code == 200
    assert resp.headers["content-type"].startswith("text/event-stream")


def test_delta_frames_carry_provider_text_in_arrival_order(monkeypatch: pytest.MonkeyPatch):
    """The concatenation of the delta frames IS the reply, in order.

    A page that animated text the server never sent could not satisfy this: it
    would have to invent the fragment boundaries.
    """
    _install(monkeypatch, StubProvider(DELTAS))

    frames = _frames(_client().post("/api/assistant/chat_stream", json=BODY).text)

    deltas = [f["text"] for f in frames if f["type"] == "delta"]
    assert deltas == DELTAS, "deltas reordered or dropped"
    assert "".join(deltas) == "Net P&L is +412.55."


def test_stream_ends_with_done_after_the_deltas(monkeypatch: pytest.MonkeyPatch):
    _install(monkeypatch, StubProvider(DELTAS))

    frames = _frames(_client().post("/api/assistant/chat_stream", json=BODY).text)

    assert frames[-1] == {"type": "done"}
    assert [f["type"] for f in frames].count("done") == 1
    assert not any(f["type"] == "error" for f in frames)


def test_stream_forwards_history_and_system_prompt_to_the_provider(
    monkeypatch: pytest.MonkeyPatch,
):
    """The route must actually pass the user's words on, not drop them."""
    provider = StubProvider(DELTAS)
    _install(monkeypatch, provider)

    _client().post("/api/assistant/chat_stream", json=BODY)

    call = provider.calls[0]
    assert "what is the P&L" in call["prompt"]
    assert call["system"] == assistant_routes._SYSTEM_PROMPT


def test_blank_deltas_are_skipped_not_forwarded(monkeypatch: pytest.MonkeyPatch):
    """An empty delta renders as nothing but wastes a frame; drop it.

    Asserted on the wire because that is where the defect would show.
    """
    _install(monkeypatch, StubProvider(["a", "", "b"]))

    frames = _frames(_client().post("/api/assistant/chat_stream", json=BODY).text)

    assert [f["text"] for f in frames if f["type"] == "delta"] == ["a", "b"]


# ── Contract 2: unreachable provider must be visible ─────────────────

def test_unreachable_provider_emits_error_frame_not_empty_stream(
    monkeypatch: pytest.MonkeyPatch,
):
    """The falsifiable core: a raising provider is NOT silence.

    `stream_chat` fails closed by raising (nim_provider.py:510). If the route
    swallowed that, the response would be 200 with no frames — the healthy-
    looking silent agent. This asserts an error frame is actually on the wire.
    """

    class Unreachable:
        async def stream_chat(self, prompt: str, **kwargs: Any):
            raise RuntimeError("NIM provider: all streaming backends failed")
            yield  # pragma: no cover - unreachable; makes this an async generator

    _install(monkeypatch, Unreachable())

    resp = _client().post("/api/assistant/chat_stream", json=BODY)
    frames = _frames(resp.text)

    assert frames, "empty 200 stream: the failure the UI cannot distinguish"
    assert frames[-1]["type"] == "error"
    assert "backends failed" in frames[-1]["error"]
    assert not any(f["type"] == "delta" for f in frames), "error stream carried text"
    assert not any(f["type"] == "done" for f in frames), "failed stream claimed success"


def test_midstream_failure_still_terminates_with_an_error_frame(
    monkeypatch: pytest.MonkeyPatch,
):
    """Deltas already sent are real and must not be retracted; the failure
    after them must still be reported, so the UI can mark the turn failed
    instead of presenting a truncated reply as a finished one."""

    class FailsLate:
        async def stream_chat(self, prompt: str, **kwargs: Any):
            yield "partial "
            raise RuntimeError("connection reset")

    _install(monkeypatch, FailsLate())

    frames = _frames(_client().post("/api/assistant/chat_stream", json=BODY).text)

    assert [f["text"] for f in frames if f["type"] == "delta"] == ["partial "]
    assert frames[-1]["type"] == "error"
    assert "connection reset" in frames[-1]["error"]


def test_provider_that_yields_nothing_is_an_error_not_a_short_answer(
    monkeypatch: pytest.MonkeyPatch,
):
    """Zero deltas is indistinguishable from a dead backend. It is reported
    as the failure it is, rather than rendered as an empty confident answer."""
    _install(monkeypatch, StubProvider([]))

    frames = _frames(_client().post("/api/assistant/chat_stream", json=BODY).text)

    assert frames[-1]["type"] == "error"
    assert "no text deltas" in frames[-1]["error"]
    assert not any(f["type"] == "done" for f in frames)


def test_unconstructed_backend_emits_status_then_error(
    monkeypatch: pytest.MonkeyPatch,
):
    """A backend that cannot even be built is a different fact from one that
    failed mid-stream, and the client is given the `status` frame to say so."""

    import quant_nanggroe.engine.nim_provider as nim

    def _boom(*a: Any, **k: Any):
        raise RuntimeError("no NVIDIA_API_KEY configured")

    monkeypatch.setattr(nim, "NIMProvider", _boom)

    frames = _frames(_client().post("/api/assistant/chat_stream", json=BODY).text)

    assert frames[0]["type"] == "status"
    assert "no model backend" in frames[0]["detail"]
    assert frames[-1]["type"] == "error"


# ── Wire format ─────────────────────────────────────────────────────

def test_every_frame_is_a_single_data_line_with_json_body(
    monkeypatch: pytest.MonkeyPatch,
):
    """`event:` names are not used; `type` inside the JSON is the discriminator.
    Pinned so a client parsing on `type` cannot be broken by a reformat."""
    _install(monkeypatch, StubProvider(DELTAS))

    body = _client().post("/api/assistant/chat_stream", json=BODY).text

    assert "event:" not in body
    assert body.endswith("\n\n")
    for record in body.split("\n\n"):
        if record.strip():
            assert record.count("\n") == 0, f"frame spans multiple lines: {record!r}"
            json.loads(record[len("data: "):])  # must be valid JSON


def test_unicode_delta_is_not_mangled_on_the_wire(monkeypatch: pytest.MonkeyPatch):
    """Providers emit real prose. ensure_ascii must not turn it into escapes
    the page would then have to decode by hand."""
    _install(monkeypatch, StubProvider(["P&L ✓ 412€"]))

    body = _client().post("/api/assistant/chat_stream", json=BODY).text

    assert "✓" in body
    frames = _frames(body)
    assert [f["text"] for f in frames if f["type"] == "delta"] == ["P&L ✓ 412€"]
