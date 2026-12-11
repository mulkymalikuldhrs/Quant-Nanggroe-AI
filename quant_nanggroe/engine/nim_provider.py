"""NVIDIA NIM Provider — Full Integration with Circuit Breaker and Fallback.

Implements a production-grade NVIDIA NIM provider supporting free-tier
models via the OpenAI-compatible API.  Features include:

* Model selection by task type (reasoning, analysis, quick, vision)
* Circuit breaker: 3 failures → 5 min cooldown
* Cost tracking per model
* Fallback chain: NIM → local Ollama → raise (REAL-ONLY, no mock)
* Async throughout using aiohttp
* Token usage tracking

Supported Free Models
---------------------
* deepseek-ai/deepseek-r1 (reasoning)
* meta/llama-3.3-70b-instruct (general)
* nvidia/llama-3.1-nemotron-70b-instruct (analysis)
* mistralai/mixtral-8x22b-instruct-v0.1 (quick)
* google/gemma-3-27b-it (multimodal)

Usage::

    from quant_nanggroe.engine.nim_provider import NIMProvider

    provider = NIMProvider(api_key="nvapi-...")
    response = await provider.chat("Analyze AAPL", task="analysis")
    print(response.content)

    # With fallback:
    response = await provider.chat("Quick analysis", task="quick")
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
import time
from collections import defaultdict
from dataclasses import dataclass
from enum import Enum
from typing import Any, AsyncIterator, Dict, List, Optional

from pydantic import BaseModel, ConfigDict, Field

logger = logging.getLogger(__name__)

# ── Optional aiohttp import ─────────────────────────────────────────────

try:
    import aiohttp

    _AIOHTTP_AVAILABLE = True
except ImportError:
    _AIOHTTP_AVAILABLE = False
    aiohttp = None  # type: ignore[assignment]


# ── Enums ───────────────────────────────────────────────────────────────


class TaskType(str, Enum):
    """Task type for model selection."""

    REASONING = "reasoning"
    ANALYSIS = "analysis"
    QUICK = "quick"
    VISION = "vision"
    GENERAL = "general"


class ProviderState(str, Enum):
    """NIM provider state."""

    AVAILABLE = "AVAILABLE"
    CIRCUIT_OPEN = "CIRCUIT_OPEN"
    COOLDOWN = "COOLDOWN"
    UNAVAILABLE = "UNAVAILABLE"
    MOCK = "MOCK"


# ── Model Configuration ─────────────────────────────────────────────────

# Free NVIDIA NIM models with their task specializations
NIM_MODELS: Dict[str, Dict[str, Any]] = {
    "deepseek-ai/deepseek-r1": {
        "task": TaskType.REASONING,
        "description": "Deep reasoning model",
        "max_tokens": 8192,
        "context_length": 65536,
    },
    "meta/llama-3.3-70b-instruct": {
        "task": TaskType.GENERAL,
        "description": "General purpose instruction following",
        "max_tokens": 4096,
        "context_length": 131072,
    },
    "nvidia/llama-3.1-nemotron-70b-instruct": {
        "task": TaskType.ANALYSIS,
        "description": "Analysis and structured reasoning",
        "max_tokens": 4096,
        "context_length": 131072,
    },
    "mistralai/mixtral-8x22b-instruct-v0.1": {
        "task": TaskType.QUICK,
        "description": "Fast inference for quick tasks",
        "max_tokens": 4096,
        "context_length": 65536,
    },
    "google/gemma-3-27b-it": {
        "task": TaskType.VISION,
        "description": "Multimodal (text + image)",
        "max_tokens": 4096,
        "context_length": 131072,
    },
}

# Task → model mapping (primary + fallbacks)
TASK_MODEL_MAP: Dict[TaskType, List[str]] = {
    TaskType.REASONING: [
        "deepseek-ai/deepseek-r1",
        "nvidia/llama-3.1-nemotron-70b-instruct",
        "meta/llama-3.3-70b-instruct",
    ],
    TaskType.ANALYSIS: [
        "nvidia/llama-3.1-nemotron-70b-instruct",
        "meta/llama-3.3-70b-instruct",
        "mistralai/mixtral-8x22b-instruct-v0.1",
    ],
    TaskType.QUICK: [
        "mistralai/mixtral-8x22b-instruct-v0.1",
        "meta/llama-3.3-70b-instruct",
    ],
    TaskType.VISION: [
        "google/gemma-3-27b-it",
        "meta/llama-3.3-70b-instruct",
    ],
    TaskType.GENERAL: [
        "meta/llama-3.3-70b-instruct",
        "mistralai/mixtral-8x22b-instruct-v0.1",
    ],
}


# ── Pydantic Models ─────────────────────────────────────────────────────


class NIMResponse(BaseModel):
    """Response from NIM provider.

    Attributes:
        content: Generated text content.
        model: Model used for generation.
        task_type: Task type that triggered the call.
        source: Source of the response (nim/ollama/mock).
        is_mock: Whether this is a mock response.
        tool_calls: Tool calls the model requested, in OpenAI shape
            (``{"id", "name", "args"}``). Empty both when the model asked for
            no tools and when tools were never offered — the caller cannot
            distinguish those from this field alone, which is precisely why
            only a request that actually carried a ``tools`` payload may
            read it as "the model chose not to call anything".
    """

    model_config = ConfigDict(frozen=False)

    content: str = ""
    model: str = ""
    task_type: TaskType = TaskType.GENERAL
    usage: Dict[str, int] = Field(default_factory=lambda: {
        "prompt_tokens": 0,
        "completion_tokens": 0,
        "total_tokens": 0,
    })
    latency_ms: float = 0.0
    cost_usd: float = 0.0
    source: str = "mock"
    is_mock: bool = True
    tool_calls: List[Dict[str, Any]] = Field(default_factory=list)

    def to_api_dict(self) -> Dict[str, Any]:
        """Convert to API-safe dictionary."""
        return {
            "content": self.content,
            "model": self.model,
            "task_type": self.task_type.value,
            "usage": self.usage,
            "latency_ms": round(self.latency_ms, 2),
            "cost_usd": round(self.cost_usd, 6),
            "source": self.source,
            "is_mock": self.is_mock,
            "tool_calls": self.tool_calls,
        }


class ModelUsage(BaseModel):
    """Token usage tracking for a single model."""

    model_config = ConfigDict(frozen=False)

    model: str = ""
    total_requests: int = 0
    total_prompt_tokens: int = 0
    total_completion_tokens: int = 0
    total_cost_usd: float = 0.0
    total_latency_ms: float = 0.0
    failures: int = 0


# ── Circuit Breaker ─────────────────────────────────────────────────────


@dataclass
class CircuitBreaker:
    """Circuit breaker for NIM API calls.

    Opens after ``failure_threshold`` consecutive failures,
    then enters cooldown for ``cooldown_seconds`` before
    allowing retry.

    Attributes:
        failure_threshold: Consecutive failures before opening.
        cooldown_seconds: Seconds to wait before retry.
        consecutive_failures: Current consecutive failure count.
        state: Current circuit state.
        last_failure_at: Timestamp of last failure.
    """

    failure_threshold: int = 3
    cooldown_seconds: float = 300.0  # 5 minutes
    consecutive_failures: int = 0
    state: ProviderState = ProviderState.AVAILABLE
    last_failure_at: float = 0.0

    def record_success(self) -> None:
        """Record a successful call — resets failure count."""
        self.consecutive_failures = 0
        self.state = ProviderState.AVAILABLE

    def record_failure(self) -> None:
        """Record a failed call — increments failure count."""
        self.consecutive_failures += 1
        self.last_failure_at = time.time()

        if self.consecutive_failures >= self.failure_threshold:
            self.state = ProviderState.CIRCUIT_OPEN
            logger.warning(
                "circuit_breaker_opened",
                extra={
                    "failures": self.consecutive_failures,
                    "cooldown": self.cooldown_seconds,
                },
            )

    @property
    def is_available(self) -> bool:
        """Check if the circuit allows requests."""
        if self.state == ProviderState.AVAILABLE:
            return True

        if self.state == ProviderState.CIRCUIT_OPEN:
            # Check if cooldown has elapsed
            elapsed = time.time() - self.last_failure_at
            if elapsed >= self.cooldown_seconds:
                self.state = ProviderState.COOLDOWN
                logger.info("circuit_breaker_half_open_retry_allowed")
                return True
            return False

        if self.state == ProviderState.COOLDOWN:
            return True

        return False


# ── SSE Chunk Parsing ──────────────────────────────────────────────────

# Sentinel returned by _parse_sse_line for the terminal "data: [DONE]"
# frame, so callers can break out without re-parsing the marker text.
_SSE_DONE = object()


def _parse_sse_line(line: str) -> Optional[Any]:
    """Parse one line of a Server-Sent Events stream.

    Args:
        line: A single raw line (newline already stripped).

    Returns:
        The ``_SSE_DONE`` sentinel for the terminal ``data: [DONE]``
        frame, the decoded dict for a JSON ``data:`` frame, or ``None``
        for blank lines, comments, and non-data frames to skip.
    """
    if not line:
        return None
    if line.startswith(":"):  # SSE comment / keep-alive
        return None
    if not line.startswith("data:"):
        return None

    data = line[len("data:"):].strip()
    if not data:
        return None
    if data == "[DONE]":
        return _SSE_DONE

    try:
        chunk = json.loads(data)
    except (ValueError, TypeError):
        return None

    return chunk if isinstance(chunk, dict) else None


def _parse_ndjson_line(line: str) -> Optional[Dict[str, Any]]:
    """Parse one line of an Ollama NDJSON stream.

    Ollama's ``/api/chat`` streaming endpoint does NOT use the SSE
    ``data:`` prefix — each line is a bare JSON object terminated by a
    newline, and the stream simply ends (there is no ``[DONE]`` sentinel).

    Args:
        line: A single raw line (newline already stripped).

    Returns:
        The decoded dict, or ``None`` for blank lines and undecodable
        frames, which the caller skips.
    """
    if not line:
        return None

    try:
        chunk = json.loads(line)
    except (ValueError, TypeError):
        return None

    return chunk if isinstance(chunk, dict) else None


# ── NIM Provider ────────────────────────────────────────────────────────


class NIMProvider:
    """NVIDIA NIM provider with circuit breaker and fallback chain.

    Provides async access to NVIDIA NIM free-tier models with:
    * Model selection by task type
    * Circuit breaker pattern for resilience
    * Cost tracking per model
    * Fallback chain: NIM → Ollama → Mock

    Args:
        api_key: NVIDIA NIM API key (or set QNAI_NVIDIA_NIM_API_KEY env var).
        base_url: NIM API base URL.
        default_model: Default model when no task specified.
        timeout: Request timeout in seconds.
        max_retries: Maximum retry attempts.
        ollama_url: Local Ollama URL for fallback.

    Usage::

        provider = NIMProvider(api_key="nvapi-...")
        response = await provider.chat(
            "Analyze AAPL market conditions",
            task="analysis"
        )
    """

    def __init__(
        self,
        api_key: Optional[str] = None,
        base_url: str = "https://integrate.api.nvidia.com/v1",
        default_model: str = "meta/llama-3.3-70b-instruct",
        timeout: int = 60,
        max_retries: int = 3,
        ollama_url: str = "http://localhost:11434",
    ) -> None:
        self.api_key = api_key or os.environ.get("QNAI_NVIDIA_NIM_API_KEY", "")
        self.base_url = base_url
        self.default_model = default_model
        self.timeout = timeout
        self.max_retries = max_retries
        self.ollama_url = ollama_url

        # Circuit breaker
        self._circuit = CircuitBreaker()

        # Usage tracking
        self._usage: Dict[str, ModelUsage] = defaultdict(
            lambda: ModelUsage(model="")
        )

        # Session management
        self._session: Optional[Any] = None

    # ── Core Chat Method ─────────────────────────────────────────────

    async def chat(
        self,
        prompt: str,
        system: Optional[str] = None,
        task: str = "general",
        model: Optional[str] = None,
        temperature: float = 0.1,
        max_tokens: int = 4096,
        tools: Optional[List[Dict[str, Any]]] = None,
    ) -> NIMResponse:
        """Send a chat completion request via the NIM API.

        Follows the fallback chain: NIM → Ollama.

        ``tools`` is an OpenAI-compatible list of ``{"type": "function",
        "function": {...}}`` schemas. When it is ``None`` (the default) the
        request payload is byte-identical to what this method has always
        sent: the ``tools`` and ``tool_choice`` keys are omitted entirely
        rather than sent empty, because a backend that sees ``tools: []``
        may legitimately answer 400 and every existing caller would then
        break on an unrelated change. Callers that pass ``None`` cannot
        distinguish "no tools offered" from "model declined to call", and
        must not read ``NIMResponse.tool_calls`` as a decision.

        Args:
            prompt: User message content.
            system: Optional system message.
            task: Task type for model selection ("reasoning", "analysis",
                "quick", "vision", "general").
            model: Override model selection.
            temperature: Sampling temperature.
            max_tokens: Maximum output tokens.
            tools: Optional OpenAI-compatible tool schemas to offer.

        Returns:
            NIMResponse with generated content and any requested tool calls.
        """
        task_type = TaskType(task)

        # Build messages
        messages: List[Dict[str, str]] = []
        if system:
            messages.append({"role": "system", "content": system})
        messages.append({"role": "user", "content": prompt})

        # Select model
        selected_model = model or self._select_model(task_type)

        # Try NIM API first
        if self._circuit.is_available and self.api_key:
            response = await self._call_nim(
                messages=messages,
                model=selected_model,
                temperature=temperature,
                max_tokens=max_tokens,
                task_type=task_type,
                tools=tools,
            )
            if response is not None:
                return response

        # Try Ollama fallback
        ollama_response = await self._call_ollama(
            messages=messages,
            model=selected_model,
            temperature=temperature,
            task_type=task_type,
            tools=tools,
        )
        if ollama_response is not None:
            return ollama_response

        # All providers failed — raise, do not mock
        raise RuntimeError(
            f"NIM provider: all backends failed for model={selected_model} "
            f"task={task_type}. Set NVIDIA_API_KEY or start local Ollama."
        )

    # ── Streaming Chat ──────────────────────────────────────────────

    async def stream_chat(
        self,
        prompt: str,
        system: Optional[str] = None,
        task: str = "general",
        model: Optional[str] = None,
        temperature: float = 0.1,
        max_tokens: int = 4096,
    ) -> AsyncIterator[str]:
        """Stream a chat completion, yielding text deltas as they arrive.

        Follows the same fallback chain as :meth:`chat` (NIM → Ollama) but
        reads the response body as a live stream instead of buffering it
        into a single JSON body.  Each yielded string is one provider
        delta, in arrival order.

        This method FAILS CLOSED.  If neither backend can be reached it
        raises :class:`RuntimeError`; it never yields a canned,
        placeholder, or mock response.  An empty stream that renders as
        a healthy agent is exactly the failure mode this path exists to
        prevent.

        Args:
            prompt: User message content.
            system: Optional system message.
            task: Task type for model selection ("reasoning", "analysis",
                "quick", "vision", "general").
            model: Override model selection.
            temperature: Sampling temperature.
            max_tokens: Maximum output tokens.

        Yields:
            Successive non-empty text deltas.

        Raises:
            RuntimeError: If no backend could stream any content.
        """
        task_type = TaskType(task)

        # Build messages — identical construction to chat().
        messages: List[Dict[str, str]] = []
        if system:
            messages.append({"role": "system", "content": system})
        messages.append({"role": "user", "content": prompt})

        selected_model = model or self._select_model(task_type)

        # Try streaming NIM first.
        if self._circuit.is_available and self.api_key:
            streamed = False
            async for delta in self._stream_nim(
                messages=messages,
                model=selected_model,
                temperature=temperature,
                max_tokens=max_tokens,
                task_type=task_type,
            ):
                streamed = True
                yield delta
            if streamed:
                return

        # Try streaming Ollama fallback.
        streamed = False
        async for delta in self._stream_ollama(
            messages=messages,
            model=selected_model,
            temperature=temperature,
        ):
            streamed = True
            yield delta
        if streamed:
            return

        # All providers failed — raise, do not fabricate output.
        raise RuntimeError(
            f"NIM provider: all streaming backends failed for "
            f"model={selected_model} task={task_type}. "
            f"Set NVIDIA_API_KEY or start local Ollama."
        )

    @staticmethod
    def _extract_delta(chunk: Dict[str, Any]) -> Optional[str]:
        """Extract the text delta from one streamed chunk.

        Supports both the OpenAI-compatible NIM shape
        (``choices[0].delta.content``) and Ollama's NDJSON shape
        (``message.content``).  Chunks with no text delta (role-only
        preambles, tool-call fragments, keep-alives) return ``None`` so
        the caller skips them instead of emitting a bogus value.

        Args:
            chunk: Decoded JSON chunk from the stream.

        Returns:
            The delta text, or ``None`` if this chunk carries no text.
        """
        choices = chunk.get("choices")
        if isinstance(choices, list) and choices:
            first = choices[0]
            if isinstance(first, dict):
                delta = first.get("delta")
                if isinstance(delta, dict):
                    content = delta.get("content")
                    if isinstance(content, str):
                        return content

        # Ollama /api/chat streaming frames.
        message = chunk.get("message")
        if isinstance(message, dict):
            content = message.get("content")
            if isinstance(content, str):
                return content

        return None

    @staticmethod
    def _parse_tool_calls(message: Dict[str, Any]) -> List[Dict[str, Any]]:
        """Normalise a backend's tool_calls into ``{"id","name","args"}``.

        Both supported backends return ``arguments`` as a JSON *string*, but
        neither guarantees it parses, and a caller that received the raw
        string would hand a model's argument blob to a tool expecting a
        dict. An unparsable blob is therefore surfaced as an entry with
        ``args`` empty and the raw text kept under ``raw_arguments`` — the
        model asked for something we could not understand, and dropping it
        silently would turn a broken request into "no tool call".

        Args:
            message: One decoded ``message`` object from a chat response.

        Returns:
            Normalised tool calls; empty when the model requested none.
        """
        raw_calls = message.get("tool_calls")
        if not isinstance(raw_calls, list):
            return []

        parsed: List[Dict[str, Any]] = []
        for index, call in enumerate(raw_calls):
            if not isinstance(call, dict):
                continue
            fn = call.get("function")
            fn = fn if isinstance(fn, dict) else {}
            name = fn.get("name") or call.get("name") or ""
            arguments = fn.get("arguments", call.get("arguments"))

            args: Dict[str, Any] = {}
            unparsed_arguments: Optional[str] = None
            if isinstance(arguments, dict):
                args = arguments
            elif isinstance(arguments, str) and arguments.strip():
                try:
                    decoded = json.loads(arguments)
                except (TypeError, ValueError):
                    decoded = None
                # An empty dict is a legitimate parse of "{}"; only a decode
                # that did not yield an object counts as unparsed. Testing
                # `not args` instead would mislabel every no-argument call
                # as broken.
                if isinstance(decoded, dict):
                    args = decoded
                else:
                    unparsed_arguments = arguments

            entry: Dict[str, Any] = {
                # A missing id must not become a shared empty string that
                # collides across parallel calls, so synthesise a stable
                # positional one.
                "id": call.get("id") or f"call_{index}",
                "name": name,
                "args": args,
            }
            if unparsed_arguments is not None:
                entry["raw_arguments"] = unparsed_arguments
            parsed.append(entry)
        return parsed

    async def _stream_nim(
        self,
        messages: List[Dict[str, str]],
        model: str,
        temperature: float,
        max_tokens: int,
        task_type: TaskType,
    ) -> AsyncIterator[str]:
        """Stream from the NVIDIA NIM API, yielding text deltas.

        Mirrors :meth:`_call_nim` bookkeeping (retry loop, circuit
        breaker, usage tracking) but reads the body incrementally.

        Yields:
            Successive text deltas, or nothing if the call failed.
        """
        if not _AIOHTTP_AVAILABLE:
            logger.warning("aiohttp_not_available")
            return

        url = f"{self.base_url}/chat/completions"
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }
        payload = {
            "model": model,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
            "stream": True,
        }

        for attempt in range(self.max_retries):
            produced = False
            try:
                start_time = time.time()
                session = await self._get_session()
                async with session.post(
                    url, json=payload, headers=headers
                ) as resp:
                    if resp.status != 200:
                        error_text = await resp.text()
                        logger.warning(
                            "nim_stream_api_error",
                            extra={
                                "status": resp.status,
                                "error": error_text[:200],
                                "attempt": attempt,
                            },
                        )
                        self._circuit.record_failure()
                        if attempt < self.max_retries - 1:
                            await asyncio.sleep(2 ** attempt)
                            continue
                        return

                    # Stream chunk-by-chunk.  Once any delta has been
                    # yielded we must not retry — the caller has
                    # already seen partial output.
                    async for line in self._iter_lines(resp):
                        chunk = _parse_sse_line(line)
                        if chunk is _SSE_DONE:
                            break
                        if chunk is None:
                            continue
                        delta = self._extract_delta(chunk)
                        if not delta:
                            continue
                        produced = True
                        yield delta

                    if produced:
                        latency_ms = (time.time() - start_time) * 1000
                        self._track_usage(
                            model=model,
                            prompt_tokens=0,
                            completion_tokens=0,
                            latency_ms=latency_ms,
                        )
                        self._circuit.record_success()
                        return

                    # 200 with no usable deltas — treat as a failure.
                    logger.warning(
                        "nim_stream_empty",
                        extra={"model": model, "attempt": attempt},
                    )
                    self._circuit.record_failure()
                    if attempt < self.max_retries - 1:
                        await asyncio.sleep(2 ** attempt)
                        continue
                    return

            except asyncio.TimeoutError:
                logger.warning("nim_stream_timeout", extra={"attempt": attempt})
                self._circuit.record_failure()

            except Exception as exc:
                if produced:
                    # Partial output already delivered; surface the
                    # error rather than silently truncating.
                    raise RuntimeError(
                        f"NIM provider: stream interrupted mid-response: {exc}"
                    ) from exc
                logger.warning(
                    "nim_stream_failed",
                    extra={"error": str(exc), "attempt": attempt},
                )
                self._circuit.record_failure()

            if attempt < self.max_retries - 1 and not produced:
                await asyncio.sleep(2 ** attempt)
                continue
            return

    async def _stream_ollama(
        self,
        messages: List[Dict[str, str]],
        model: str,
        temperature: float,
    ) -> AsyncIterator[str]:
        """Stream from local Ollama, yielding text deltas.

        Ollama's ``/api/chat`` streams NDJSON frames when ``"stream": True``
        is set.  Failures are swallowed (debug-logged) so the caller can
        fail closed with a clear error rather than a stack trace.

        Yields:
            Successive text deltas, or nothing if Ollama is unreachable.
        """
        if not _AIOHTTP_AVAILABLE:
            return

        ollama_model = self._map_to_ollama_model(model)
        url = f"{self.ollama_url}/api/chat"
        payload = {
            "model": ollama_model,
            "messages": messages,
            "temperature": temperature,
            "stream": True,
        }

        produced = False
        try:
            start_time = time.time()
            session = await self._get_session()
            async with session.post(
                url,
                json=payload,
                timeout=aiohttp.ClientTimeout(total=self.timeout),
            ) as resp:
                if resp.status == 200:
                    async for line in self._iter_lines(resp):
                        chunk = _parse_ndjson_line(line)
                        if chunk is None:
                            continue
                        delta = self._extract_delta(chunk)
                        if not delta:
                            continue
                        produced = True
                        yield delta

                    if produced:
                        self._track_usage(
                            model=f"ollama/{ollama_model}",
                            prompt_tokens=0,
                            completion_tokens=0,
                            latency_ms=(time.time() - start_time) * 1000,
                        )

        except Exception as exc:
            logger.debug(
                "ollama_stream_fallback_failed",
                extra={"error": str(exc)},
            )

    @staticmethod
    async def _iter_lines(resp: Any) -> AsyncIterator[str]:
        """Yield raw lines from a streaming HTTP response body.

        Iterates ``resp.content`` chunk-by-chunk, splitting on newlines and
        carrying a partial trailing line over to the next chunk, so that
        both multi-frame chunks and frames split across chunks decode
        correctly.  The output is protocol-agnostic text lines; the caller
        decides whether they are SSE frames or NDJSON frames.

        Yields:
            Decoded text lines with the trailing newline stripped.
        """
        buffer = ""
        async for chunk in resp.content:
            if not chunk:
                continue
            buffer += chunk.decode("utf-8", errors="replace")
            while "\n" in buffer:
                line, buffer = buffer.split("\n", 1)
                yield line.strip()
        tail = buffer.strip()
        if tail:
            yield tail

    # ── NIM API Call ─────────────────────────────────────────────────

    async def _call_nim(
        self,
        messages: List[Dict[str, str]],
        model: str,
        temperature: float,
        max_tokens: int,
        task_type: TaskType,
        tools: Optional[List[Dict[str, Any]]] = None,
    ) -> Optional[NIMResponse]:
        """Call the NVIDIA NIM API.

        Args:
            messages: Chat messages.
            model: Model identifier.
            temperature: Sampling temperature.
            max_tokens: Maximum output tokens.
            task_type: Task type for the request.
            tools: Optional OpenAI-compatible tool schemas. Omitted from the
                wire payload entirely when None.

        Returns:
            NIMResponse or None if call fails.
        """
        if not _AIOHTTP_AVAILABLE:
            logger.warning("aiohttp_not_available")
            return None

        url = f"{self.base_url}/chat/completions"
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }
        payload: Dict[str, Any] = {
            "model": model,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
        }
        # Only advertise capability that was actually asked for. Sending
        # `tools: []` is not the same as sending no `tools` key at all: some
        # backends reject an empty array, and every pre-existing caller
        # depends on this payload being exactly what it was.
        if tools:
            payload["tools"] = tools
            payload["tool_choice"] = "auto"

        for attempt in range(self.max_retries):
            try:
                start_time = time.time()

                session = await self._get_session()
                async with session.post(
                    url, json=payload, headers=headers
                ) as resp:
                    latency_ms = (time.time() - start_time) * 1000

                    if resp.status == 200:
                        data = await resp.json()

                        message = (
                            data["choices"][0].get("message", {})
                            if data.get("choices")
                            else {}
                        )
                        content = message.get("content") or ""
                        tool_calls = self._parse_tool_calls(message)
                        usage = data.get("usage", {})
                        prompt_tokens = usage.get("prompt_tokens", 0)
                        completion_tokens = usage.get("completion_tokens", 0)
                        total_tokens = usage.get("total_tokens", 0)

                        # Track usage
                        self._track_usage(
                            model=model,
                            prompt_tokens=prompt_tokens,
                            completion_tokens=completion_tokens,
                            latency_ms=latency_ms,
                        )

                        self._circuit.record_success()

                        return NIMResponse(
                            content=content,
                            model=model,
                            task_type=task_type,
                            usage={
                                "prompt_tokens": prompt_tokens,
                                "completion_tokens": completion_tokens,
                                "total_tokens": total_tokens,
                            },
                            latency_ms=round(latency_ms, 2),
                            cost_usd=0.0,  # Free tier
                            source="nim",
                            is_mock=False,
                            tool_calls=tool_calls,
                        )

                    elif resp.status == 429:
                        # Rate limited
                        retry_after = float(resp.headers.get("Retry-After", "5"))
                        logger.warning(
                            "nim_rate_limited",
                            extra={"retry_after": retry_after, "attempt": attempt},
                        )
                        await asyncio.sleep(retry_after)
                        continue

                    else:
                        error_text = await resp.text()
                        logger.warning(
                            "nim_api_error",
                            extra={
                                "status": resp.status,
                                "error": error_text[:200],
                                "attempt": attempt,
                            },
                        )
                        self._circuit.record_failure()

                        if attempt < self.max_retries - 1:
                            await asyncio.sleep(2 ** attempt)
                            continue

            except asyncio.TimeoutError:
                logger.warning("nim_timeout", extra={"attempt": attempt})
                self._circuit.record_failure()

            except Exception as exc:
                logger.warning(
                    "nim_call_failed",
                    extra={"error": str(exc), "attempt": attempt},
                )
                self._circuit.record_failure()

                if attempt < self.max_retries - 1:
                    await asyncio.sleep(2 ** attempt)
                    continue

        return None

    # ── Ollama Fallback ──────────────────────────────────────────────

    async def _call_ollama(
        self,
        messages: List[Dict[str, str]],
        model: str,
        temperature: float,
        task_type: TaskType,
        tools: Optional[List[Dict[str, Any]]] = None,
    ) -> Optional[NIMResponse]:
        """Try local Ollama as fallback.

        ``stream`` stays hardcoded False: this path buffers one JSON body and
        the streaming variant lives in :meth:`_stream_ollama`. Adding tool
        support did not change that.

        Args:
            messages: Chat messages.
            model: Model identifier (mapped to Ollama model).
            temperature: Sampling temperature.
            task_type: Task type.
            tools: Optional OpenAI-compatible tool schemas. Omitted from the
                wire payload entirely when None.

        Returns:
            NIMResponse or None if Ollama unavailable.
        """
        if not _AIOHTTP_AVAILABLE:
            return None

        # Map NIM model names to Ollama equivalents
        ollama_model = self._map_to_ollama_model(model)
        url = f"{self.ollama_url}/api/chat"

        payload: Dict[str, Any] = {
            "model": ollama_model,
            "messages": messages,
            "temperature": temperature,
            "stream": False,
        }
        if tools:
            payload["tools"] = tools

        try:
            start_time = time.time()
            session = await self._get_session()
            async with session.post(
                url, json=payload, timeout=aiohttp.ClientTimeout(total=self.timeout)
            ) as resp:
                latency_ms = (time.time() - start_time) * 1000

                if resp.status == 200:
                    data = await resp.json()
                    message = data.get("message", {}) or {}
                    content = message.get("content") or ""
                    tool_calls = self._parse_tool_calls(message)

                    self._track_usage(
                        model=f"ollama/{ollama_model}",
                        prompt_tokens=0,
                        completion_tokens=0,
                        latency_ms=latency_ms,
                    )

                    return NIMResponse(
                        content=content,
                        model=f"ollama/{ollama_model}",
                        task_type=task_type,
                        usage={
                            "prompt_tokens": 0,
                            "completion_tokens": 0,
                            "total_tokens": 0,
                        },
                        latency_ms=round(latency_ms, 2),
                        cost_usd=0.0,
                        source="ollama",
                        is_mock=False,
                        tool_calls=tool_calls,
                    )

        except Exception as exc:
            logger.debug(
                "ollama_fallback_failed",
                extra={"error": str(exc)},
            )

        return None

    # ── Model Selection ──────────────────────────────────────────────

    def _select_model(self, task_type: TaskType) -> str:
        """Select the best model for a given task type.

        Args:
            task_type: Task type for model selection.

        Returns:
            Model identifier string.
        """
        models = TASK_MODEL_MAP.get(task_type, [self.default_model])
        return models[0] if models else self.default_model

    @staticmethod
    def _map_to_ollama_model(nim_model: str) -> str:
        """Map a NIM model name to an Ollama equivalent.

        Args:
            nim_model: NIM model identifier.

        Returns:
            Ollama model name.
        """
        mapping = {
            "deepseek-ai/deepseek-r1": "deepseek-r1:latest",
            "meta/llama-3.3-70b-instruct": "llama3.3:70b",
            "nvidia/llama-3.1-nemotron-70b-instruct": "llama3.1:70b",
            "mistralai/mixtral-8x22b-instruct-v0.1": "mixtral:8x22b",
            "google/gemma-3-27b-it": "gemma3:27b",
        }
        return mapping.get(nim_model, "llama3.3:70b")

    # ── Session Management ───────────────────────────────────────────

    async def _get_session(self) -> Any:
        """Get or create the aiohttp session."""
        if self._session is None or self._session.closed:
            if _AIOHTTP_AVAILABLE and aiohttp is not None:
                self._session = aiohttp.ClientSession(
                    timeout=aiohttp.ClientTimeout(total=self.timeout)
                )
        return self._session

    async def close(self) -> None:
        """Close the aiohttp session."""
        if self._session and not self._session.closed:
            await self._session.close()
            self._session = None

    # ── Usage Tracking ───────────────────────────────────────────────

    def _track_usage(
        self,
        model: str,
        prompt_tokens: int,
        completion_tokens: int,
        latency_ms: float,
    ) -> None:
        """Track token usage for a model.

        Args:
            model: Model identifier.
            prompt_tokens: Input token count.
            completion_tokens: Output token count.
            latency_ms: Request latency.
        """
        if model not in self._usage or self._usage[model].model == "":
            self._usage[model] = ModelUsage(model=model)

        usage = self._usage[model]
        usage.total_requests += 1
        usage.total_prompt_tokens += prompt_tokens
        usage.total_completion_tokens += completion_tokens
        usage.total_latency_ms += latency_ms

    # ── Health Check ─────────────────────────────────────────────────

    async def health_check(self) -> Dict[str, Any]:
        """Check NIM API health.

        Returns:
            Health status dictionary.
        """
        nim_available = False
        ollama_available = False

        # Check NIM
        if self._circuit.is_available and self.api_key and _AIOHTTP_AVAILABLE:
            try:
                session = await self._get_session()
                async with session.get(
                    f"{self.base_url}/models",
                    headers={"Authorization": f"Bearer {self.api_key}"},
                    timeout=aiohttp.ClientTimeout(total=10),
                ) as resp:
                    nim_available = resp.status == 200
            except Exception:
                nim_available = False

        # Check Ollama
        if _AIOHTTP_AVAILABLE:
            try:
                session = await self._get_session()
                async with session.get(
                    f"{self.ollama_url}/api/tags",
                    timeout=aiohttp.ClientTimeout(total=5),
                ) as resp:
                    ollama_available = resp.status == 200
            except Exception:
                ollama_available = False

        return {
            "nim_available": nim_available,
            "ollama_available": ollama_available,
            "circuit_state": self._circuit.state.value,
            "aiohttp_available": _AIOHTTP_AVAILABLE,
            "api_key_configured": bool(self.api_key),
        }

    # ── Properties ───────────────────────────────────────────────────

    @property
    def stats(self) -> Dict[str, Any]:
        """Provider statistics."""
        return {
            "circuit_state": self._circuit.state.value,
            "consecutive_failures": self._circuit.consecutive_failures,
            "total_requests": sum(u.total_requests for u in self._usage.values()),
            "total_prompt_tokens": sum(u.total_prompt_tokens for u in self._usage.values()),
            "total_completion_tokens": sum(u.total_completion_tokens for u in self._usage.values()),
            "per_model_usage": {
                model: usage.model_dump()
                for model, usage in self._usage.items()
            },
            "available_models": list(NIM_MODELS.keys()),
        }

    @property
    def available_models(self) -> List[str]:
        """List available NIM model identifiers."""
        return list(NIM_MODELS.keys())

    @property
    def circuit_state(self) -> ProviderState:
        """Current circuit breaker state."""
        return self._circuit.state


# ═══════════════════════════════════════════════════════════════════════
# Demo
# ═══════════════════════════════════════════════════════════════════════
