"""Contract tests for real token streaming in ``NIMProvider.stream_chat``.

These tests stub at the aiohttp session boundary — no network call is ever
made.  What is pinned here is the *provider iterator contract*:

* deltas arrive incrementally and in order (not buffered-then-dumped);
* an unreachable provider RAISES instead of yielding placeholder text;
* the terminal ``data: [DONE]`` frame ends the stream and its literal text
  is never emitted;
* a chunk whose ``delta.content`` is None/absent is skipped, not emitted.

(The SSE route's wire format is covered separately in
``tests/test_agent_streaming.py``.)
"""

from __future__ import annotations

import inspect
import json
from typing import Any, Dict, List, Optional

import pytest

from quant_nanggroe.engine.nim_provider import NIMProvider

# ── Fakes ───────────────────────────────────────────────────────────────


class FakeContent:
    """Minimal stand-in for ``aiohttp.StreamReader``.

    Yields the raw byte chunks it was built with, exactly as a real
    streaming response would, so line-splitting logic is exercised.
    """

    def __init__(self, chunks: List[bytes]) -> None:
        self._chunks = chunks

    def __aiter__(self):
        return self._iterate()

    async def _iterate(self):
        for chunk in self._chunks:
            yield chunk


class FakeResponse:
    """Minimal stand-in for an ``aiohttp.ClientResponse`` in stream mode."""

    def __init__(
        self,
        status: int = 200,
        chunks: Optional[List[bytes]] = None,
        text: str = "",
        headers: Optional[Dict[str, str]] = None,
    ) -> None:
        self.status = status
        self.content = FakeContent(chunks or [])
        self._text = text
        self.headers = headers or {}

    async def text(self) -> str:
        return self._text

    async def __aenter__(self) -> "FakeResponse":
        return self

    async def __aexit__(self, *exc: Any) -> bool:
        return False


class FakeSession:
    """Records every ``post`` call and replays queued responses."""

    closed = False

    def __init__(self, responses: List[Any]) -> None:
        self._responses = list(responses)
        self.calls: List[Dict[str, Any]] = []

    def post(self, url: str, **kwargs: Any) -> "FakeResponse":
        self.calls.append({"url": url, **kwargs})
        item = self._responses.pop(0) if self._responses else None
        if isinstance(item, Exception):
            raise item
        return item


def sse_bytes(*frames: str) -> List[bytes]:
    """Encode SSE frames as raw wire bytes, one network chunk per frame.

    One frame per chunk is deliberate: it proves the caller handles deltas
    arriving incrementally rather than assuming a single whole-body read.
    """
    return [f"{frame}\n".encode("utf-8") for frame in frames]


def delta_frame(content: Optional[str]) -> str:
    """Build a normal OpenAI-compatible ``delta.content`` SSE frame."""
    return "data: " + json.dumps(
        {"choices": [{"delta": {"content": content}, "index": 0}]}
    )


def build_provider(session: FakeSession, **kwargs: Any) -> NIMProvider:
    """Construct a NIMProvider wired to a fake session."""
    provider = NIMProvider(
        api_key=kwargs.pop("api_key", "test-key"),
        ollama_url=kwargs.pop("ollama_url", "http://ollama.invalid"),
        **kwargs,
    )
    provider._session = session
    return provider


async def _empty_stream(self, **kwargs: Any):  # noqa: ANN001
    if False:  # pragma: no cover - makes this an async generator
        yield ""


def unreachable_ollama(monkeypatch) -> None:
    """Make the Ollama fallback yield nothing, so NIM's result is unambiguous."""
    monkeypatch.setattr(NIMProvider, "_stream_ollama", _empty_stream, raising=True)


async def drain(agen: Any) -> List[str]:
    """Collect every delta from a streaming generator."""
    return [delta async for delta in agen]


# ── (a) Incremental, in-order deltas ───────────────────────────────────


async def test_stream_yields_deltas_incrementally_and_in_order(monkeypatch):
    """Each provider delta is yielded on its own, in arrival order."""
    frames = [
        delta_frame("Hello"),
        delta_frame(", "),
        delta_frame("world"),
        "data: [DONE]",
    ]
    session = FakeSession([FakeResponse(chunks=sse_bytes(*frames))])
    provider = build_provider(session)
    unreachable_ollama(monkeypatch)

    deltas = await drain(provider.stream_chat("hi"))

    # One yield per frame — not a single concatenated blob, which is what a
    # buffered "fake stream" would produce.
    assert deltas == ["Hello", ", ", "world"]


async def test_stream_is_lazy_not_buffered(monkeypatch):
    """The generator yields before the response body is exhausted.

    A fake stream that buffered the whole body and dumped it at the end
    would fail this: the first delta must be observable while the upstream
    body still has un-yielded frames pending.
    """
    body_finished = False

    class TrackedContent(FakeContent):
        async def _iterate(self):
            nonlocal body_finished
            yield b'data: {"choices":[{"delta":{"content":"first"}}]}\n'
            yield b'data: {"choices":[{"delta":{"content":"second"}}]}\n'
            yield b"data: [DONE]\n"
            body_finished = True

    response = FakeResponse(chunks=[])
    response.content = TrackedContent([])

    session = FakeSession([response])
    provider = build_provider(session)
    unreachable_ollama(monkeypatch)

    agen = provider.stream_chat("hi")
    try:
        first = await agen.__anext__()

        assert first == "first"
        assert body_finished is False, (
            "first delta was emitted only after the upstream body finished — "
            "the stream is buffered, not live"
        )
    finally:
        await agen.aclose()


async def test_stream_requests_streaming_from_provider(monkeypatch):
    """The outgoing payload asks the provider for a stream.

    Asserted on the observable outbound request, not on internals.
    """
    session = FakeSession(
        [FakeResponse(chunks=sse_bytes(delta_frame("ok"), "data: [DONE]"))]
    )
    provider = build_provider(session)
    unreachable_ollama(monkeypatch)

    await drain(provider.stream_chat("hi"))

    nim_call = session.calls[0]
    assert nim_call["url"].endswith("/chat/completions")
    assert nim_call["json"]["stream"] is True


async def test_stream_builds_messages_like_chat(monkeypatch):
    """System message first, then the user prompt — same as ``chat()``."""
    session = FakeSession(
        [FakeResponse(chunks=sse_bytes(delta_frame("ok"), "data: [DONE]"))]
    )
    provider = build_provider(session)
    unreachable_ollama(monkeypatch)

    await drain(provider.stream_chat("what now?", system="be terse"))

    messages = session.calls[0]["json"]["messages"]
    assert messages == [
        {"role": "system", "content": "be terse"},
        {"role": "user", "content": "what now?"},
    ]


async def test_stream_selects_model_by_task(monkeypatch):
    """Task type drives model selection, same as ``chat()``."""
    session = FakeSession(
        [FakeResponse(chunks=sse_bytes(delta_frame("ok"), "data: [DONE]"))]
    )
    provider = build_provider(session)
    unreachable_ollama(monkeypatch)

    await drain(provider.stream_chat("hi", task="reasoning"))

    assert session.calls[0]["json"]["model"] == "deepseek-ai/deepseek-r1"


# ── (b) Fail closed ────────────────────────────────────────────────────


async def test_stream_raises_when_no_api_key_and_ollama_unreachable(monkeypatch):
    """No API key + dead Ollama ⇒ RuntimeError, never fabricated text."""
    session = FakeSession([])
    provider = build_provider(session, api_key="")
    unreachable_ollama(monkeypatch)

    # NIM is skipped entirely (no key) and the Ollama fallback is dead, so
    # the iterator must raise before producing anything.
    collected: List[str] = []
    with pytest.raises(RuntimeError):
        async for delta in provider.stream_chat("hi"):
            collected.append(delta)

    assert collected == [], "no key and no Ollama, but text was emitted"
    assert session.calls == [], "an unconfigured provider must not dial out"


async def test_stream_raises_rather_than_yielding_placeholder(monkeypatch):
    """A dead NIM connection raises instead of yielding a canned string.

    Guards the specific regression where an unreachable provider is papered
    over with placeholder text that renders as a healthy agent.
    """
    session = FakeSession([ConnectionError("network down")] * 5)
    provider = build_provider(session)
    unreachable_ollama(monkeypatch)

    collected: List[str] = []
    with pytest.raises(RuntimeError) as excinfo:
        async for delta in provider.stream_chat("hi"):
            collected.append(delta)

    assert collected == []
    assert "all streaming backends failed" in str(excinfo.value)


async def test_stream_raises_on_200_with_no_text_deltas(monkeypatch):
    """A 200 response carrying zero text deltas is a failure, not success.

    An empty stream that renders as a silent, healthy agent is precisely the
    failure mode this path exists to prevent.
    """
    frames = [
        "data: " + json.dumps({"choices": [{"delta": {"role": "assistant"}}]}),
        "data: " + json.dumps({"choices": [{"delta": {"content": None}}]}),
        "data: [DONE]",
    ]
    session = FakeSession([FakeResponse(chunks=sse_bytes(*frames))] * 3)
    provider = build_provider(session)
    unreachable_ollama(monkeypatch)

    collected: List[str] = []
    with pytest.raises(RuntimeError):
        async for delta in provider.stream_chat("hi"):
            collected.append(delta)

    assert collected == []


async def test_non_200_stream_raises(monkeypatch):
    """An API error status raises rather than yielding anything."""
    session = FakeSession([FakeResponse(status=500, text="boom")] * 3)
    provider = build_provider(session)
    unreachable_ollama(monkeypatch)

    collected: List[str] = []
    with pytest.raises(RuntimeError):
        async for delta in provider.stream_chat("hi"):
            collected.append(delta)

    assert collected == []


# ── (c) [DONE] terminates ──────────────────────────────────────────────


async def test_done_terminates_stream_and_is_not_yielded(monkeypatch):
    """``data: [DONE]`` ends the stream; its text is never emitted."""
    frames = [
        delta_frame("before"),
        "data: [DONE]",
        delta_frame("AFTER-SHOULD-NOT-APPEAR"),
    ]
    session = FakeSession([FakeResponse(chunks=sse_bytes(*frames))])
    provider = build_provider(session)
    unreachable_ollama(monkeypatch)

    deltas = await drain(provider.stream_chat("hi"))

    assert deltas == ["before"]
    assert not any("DONE" in d for d in deltas)
    assert not any("AFTER" in d for d in deltas)


# ── (d) None / absent delta.content is skipped ─────────────────────────


async def test_none_delta_content_is_skipped_not_emitted(monkeypatch):
    """A ``delta.content: null`` chunk is skipped, not yielded as text."""
    frames = [
        # role-only preamble
        "data: " + json.dumps({"choices": [{"delta": {"role": "assistant"}}]}),
        delta_frame("alpha"),
        # explicit null content (tool-call-only style chunk)
        delta_frame(None),
        delta_frame("beta"),
        "data: [DONE]",
    ]
    session = FakeSession([FakeResponse(chunks=sse_bytes(*frames))])
    provider = build_provider(session)
    unreachable_ollama(monkeypatch)

    deltas = await drain(provider.stream_chat("hi"))

    assert deltas == ["alpha", "beta"]
    assert not any(d == "None" for d in deltas)


async def test_absent_delta_key_is_skipped(monkeypatch):
    """A chunk missing ``delta.content`` entirely is skipped, not crashed on."""
    frames = [
        "data: " + json.dumps({"choices": [{"finish_reason": "stop"}]}),
        delta_frame("gamma"),
        "data: [DONE]",
    ]
    session = FakeSession([FakeResponse(chunks=sse_bytes(*frames))])
    provider = build_provider(session)
    unreachable_ollama(monkeypatch)

    deltas = await drain(provider.stream_chat("hi"))

    assert deltas == ["gamma"]


async def test_empty_delta_string_is_skipped(monkeypatch):
    """A zero-length delta is not yielded as an empty delta."""
    frames = [delta_frame(""), delta_frame("delta"), "data: [DONE]"]
    session = FakeSession([FakeResponse(chunks=sse_bytes(*frames))])
    provider = build_provider(session)
    unreachable_ollama(monkeypatch)

    deltas = await drain(provider.stream_chat("hi"))

    assert deltas == ["delta"]


async def test_multi_frame_single_chunk_is_split(monkeypatch):
    """Several frames packed into one network chunk are all decoded."""
    packed = (
        delta_frame("one") + "\n" + delta_frame("two") + "\n" + "data: [DONE]\n"
    ).encode("utf-8")
    session = FakeSession([FakeResponse(chunks=[packed])])
    provider = build_provider(session)
    unreachable_ollama(monkeypatch)

    deltas = await drain(provider.stream_chat("hi"))

    assert deltas == ["one", "two"]


async def test_frame_split_across_chunks_is_reassembled(monkeypatch):
    """A frame split mid-JSON across chunks is buffered until complete."""
    whole = delta_frame("reassembled") + "\n"
    split_at = len(whole) // 2
    session = FakeSession(
        [
            FakeResponse(
                chunks=[
                    whole[:split_at].encode("utf-8"),
                    whole[split_at:].encode("utf-8"),
                ]
            )
        ]
    )
    provider = build_provider(session)
    unreachable_ollama(monkeypatch)

    deltas = await drain(provider.stream_chat("hi"))

    assert deltas == ["reassembled"]


async def test_non_data_sse_lines_are_ignored(monkeypatch):
    """Comments, keep-alives and non-``data:`` frames are skipped."""
    frames = [
        ": keep-alive",
        "event: message",
        delta_frame("payload"),
        "data: not-json",
        "data: [DONE]",
    ]
    session = FakeSession([FakeResponse(chunks=sse_bytes(*frames))])
    provider = build_provider(session)
    unreachable_ollama(monkeypatch)

    deltas = await drain(provider.stream_chat("hi"))

    assert deltas == ["payload"]


# ── Bookkeeping mirrors _call_nim ──────────────────────────────────────


async def test_clean_stream_records_circuit_success(monkeypatch):
    """A finished stream resets the circuit breaker like ``_call_nim``."""
    session = FakeSession(
        [FakeResponse(chunks=sse_bytes(delta_frame("ok"), "data: [DONE]"))]
    )
    provider = build_provider(session)
    unreachable_ollama(monkeypatch)
    provider._circuit.consecutive_failures = 2

    await drain(provider.stream_chat("hi"))

    assert provider._circuit.consecutive_failures == 0


async def test_failed_stream_records_circuit_failure(monkeypatch):
    """A non-200 stream counts as a failure against the breaker."""
    session = FakeSession([FakeResponse(status=500, text="boom")] * 3)
    provider = build_provider(session)
    unreachable_ollama(monkeypatch)

    with pytest.raises(RuntimeError):
        await drain(provider.stream_chat("hi"))

    assert provider._circuit.consecutive_failures >= 1


async def test_clean_stream_tracks_usage(monkeypatch):
    """A finished stream records usage for the model it used."""
    session = FakeSession(
        [FakeResponse(chunks=sse_bytes(delta_frame("ok"), "data: [DONE]"))]
    )
    provider = build_provider(session)
    unreachable_ollama(monkeypatch)

    await drain(provider.stream_chat("hi"))

    assert provider.stats["total_requests"] == 1


async def test_ollama_fallback_streams_real_deltas():
    """When NIM is skipped, Ollama NDJSON frames stream as real deltas."""
    ndjson = [
        json.dumps({"message": {"content": "ollama "}}).encode() + b"\n",
        json.dumps({"message": {"content": "says hi"}}).encode() + b"\n",
    ]
    session = FakeSession([FakeResponse(chunks=ndjson)])
    provider = build_provider(session, api_key="")  # force fallback

    deltas = await drain(provider.stream_chat("hi"))

    assert deltas == ["ollama ", "says hi"]
    assert session.calls[0]["json"]["stream"] is True


async def test_nim_failure_falls_through_to_ollama():
    """NIM down ⇒ Ollama streams, rather than the whole call failing."""
    nim_500 = FakeResponse(status=500, text="down")
    ndjson = [json.dumps({"message": {"content": "fallback text"}}).encode() + b"\n"]

    class TwoUrlSession(FakeSession):
        def post(self, url: str, **kwargs: Any) -> FakeResponse:
            self.calls.append({"url": url, **kwargs})
            return nim_500 if "integrate.api" in url else FakeResponse(chunks=ndjson)

    provider = build_provider(TwoUrlSession([]))

    deltas = await drain(provider.stream_chat("hi"))

    assert deltas == ["fallback text"]


# ── Signature contract ─────────────────────────────────────────────────


def test_stream_chat_signature_is_stable():
    """The public signature Slice 2 codes against."""
    sig = inspect.signature(NIMProvider.stream_chat)

    assert list(sig.parameters) == [
        "self",
        "prompt",
        "system",
        "task",
        "model",
        "temperature",
        "max_tokens",
    ]
    defaults = {
        name: p.default
        for name, p in sig.parameters.items()
        if p.default is not p.empty
    }
    assert defaults == {
        "system": None,
        "task": "general",
        "model": None,
        "temperature": 0.1,
        "max_tokens": 4096,
    }
    assert inspect.isasyncgenfunction(NIMProvider.stream_chat)


def test_existing_chat_surface_unchanged():
    """``chat()`` keeps returning a NIMResponse, not a generator."""
    assert inspect.iscoroutinefunction(NIMProvider.chat)
    assert not inspect.isasyncgenfunction(NIMProvider.chat)
