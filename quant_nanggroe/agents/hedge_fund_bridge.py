"""Hedge Fund Bridge — weighted vote from the REAL hedge_fund provider registry.

WHY THIS MODULE EXISTS (G-06/G-07)
---------------------------------
It used to be a 34-line stub: `get_signal()` was an unconditional
`raise RuntimeError(...)`, `__init__` never assigned `self._providers`, so
`get_stats()` raised `AttributeError`, and `self._vote_history` was never
appended to, making `get_recent_votes()` structurally always `[]`. A raise-only
`get_signal()` cannot vote, so the subsystem could never influence a decision.

It is now wired to `quant_nanggroe.hedge_fund.signals.registry.ALL_PROVIDERS`
— 10 core providers plus every `@StrategyRegistry` strategy, the same list the
live `hedge_fund/portfolio/main.py::_pipeline_vote` votes over via
`aggregator.aggregate()`. No provider is invented here: `self._providers` IS the
registry, and `get_stats()` reports its real length.

HONESTY CONTRACT
----------------
* A missing provider does NOT fabricate a vote. `get_signal()` calls the real
  aggregator and returns whatever it measured.
* With no providers wired it does not RAISE (a per-symbol warning every cycle is
  noise, not a guardrail) and it does not invent a signal: it returns an explicit
  ABSTENTION — `bias="neutral"`, `available=False`, with a reason. Neutral can
  never produce a buy/sell override at the call site
  (`engine/agentic/autonomous.py:835`), so the abstention is fail-closed: a
  dead voter cannot move a trade.
* "No providers configured" and "providers ran and every one of them said
  neutral" are DIFFERENT states and are reported differently (`available` False
  vs True). A measured 0 is never rendered as an unmeasured value.

Import safety: resolving the registry instantiates strategy objects but opens no
MT5 session (verified — `mt5.terminal_info()` is None after import). The
import is therefore done lazily and cached, so merely importing this module (as
`engine/agentic/autonomous.py` does at module load) costs nothing.
"""

from __future__ import annotations

import logging
import threading
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Optional

logger = logging.getLogger(__name__)

# The aggregator fans out over a thread pool and self-bounds via
# `as_completed(timeout=45)`; this is the ceiling we advertise so a caller can
# see how long get_signal() may block.
DEFAULT_VOTE_TIMEOUT = 45.0

# Bounded vote. Cache miss resolves the registry (once per process).
_PROVIDERS_LOCK = threading.Lock()
_CACHED_PROVIDERS: Optional[list] = None


@dataclass
class ProviderVote:
    """One provider's measured contribution to a vote."""

    provider: str
    bias: str
    confidence: float
    weight: float
    timestamp: str = ""

    def __post_init__(self) -> None:
        if not self.timestamp:
            self.timestamp = datetime.now(timezone.utc).isoformat()
        # confidence/weight come from aggregator arithmetic; a provider that
        # reported nonsense must not become a nonsense weight downstream.
        self.confidence = _clamp01(self.confidence)
        self.weight = _clamp01(self.weight)


def _clamp01(value: Any) -> float:
    try:
        out = float(value)
    except (TypeError, ValueError):
        return 0.0
    if out != out:  # NaN
        return 0.0
    return max(0.0, min(1.0, out))


def resolved_provider_count() -> Optional[int]:
    """Provider count ONLY if the registry has already been resolved in-process.

    Returns None when it has not — and None means "not measured", which is not
    the same as 0. A health probe uses this to report a measured count without
    paying the registry import (~12s: it instantiates 85 strategy objects)
    inside an HTTP request.
    """
    return None if _CACHED_PROVIDERS is None else len(_CACHED_PROVIDERS)


def resolve_providers() -> list:
    """Return the real provider list, resolved once per process.

    Returns an EMPTY list (never a fabricated one) when the registry cannot be
    imported. Callers must treat empty as "cannot vote".
    """
    global _CACHED_PROVIDERS
    with _PROVIDERS_LOCK:
        if _CACHED_PROVIDERS is not None:
            return _CACHED_PROVIDERS
        try:
            from quant_nanggroe.hedge_fund.signals.registry import ALL_PROVIDERS

            _CACHED_PROVIDERS = list(ALL_PROVIDERS)
        except Exception as exc:
            logger.warning(
                "hedge_fund_bridge: provider registry unavailable (%s: %s) — "
                "vote subsystem abstains",
                type(exc).__name__,
                exc,
            )
            _CACHED_PROVIDERS = []
        return _CACHED_PROVIDERS


def provider_count() -> int:
    """Number of providers that can actually be called. A measurement, not a claim."""
    return len(resolve_providers())


def has_providers() -> bool:
    return provider_count() > 0


class HedgeFundBridge:
    """Weighted vote over the real hedge_fund provider registry."""

    def __init__(self, config: Optional[dict[str, Any]] = None):
        self.config = config or {}
        self._vote_history: list[dict[str, Any]] = []
        self._providers: list = resolve_providers()
        self._tracker = None
        self._vote_timeout = float(
            self.config.get("vote_timeout", DEFAULT_VOTE_TIMEOUT)
        )
        logger.info(
            "HedgeFundBridge initialized with %d real providers", len(self._providers)
        )

    # ── voting ────────────────────────────────────────────────────────

    def _get_tracker(self):
        """SignalTracker gives the aggregator its Bayesian performance weights.

        Constructed lazily and cached: it reads a JSON file, so it must not run
        at import time.
        """
        if self._tracker is None:
            try:
                from quant_nanggroe.hedge_fund.signals.tracker import SignalTracker

                self._tracker = SignalTracker()
            except Exception as exc:
                logger.debug(
                    "hedge_fund_bridge: SignalTracker unavailable (%s) — "
                    "aggregator falls back to its default weights",
                    exc,
                )
        return self._tracker

    def get_signal(self, symbol: str) -> dict[str, Any]:
        """Run the real weighted vote for `symbol`.

        Returns a dict with `bias`, `confidence`, `votes` and `source` — the
        shape the caller already consumes.

        Never raises for a missing subsystem: it abstains explicitly. Never
        fabricates: the numbers come from `aggregator.aggregate()`.
        """
        if not self._providers:
            return self._record_abstention(symbol, "no_providers_wired")

        try:
            from quant_nanggroe.hedge_fund.signals.aggregator import aggregate

            result = aggregate(
                symbol,
                tracker=self._get_tracker(),
                providers=self._providers,
            )
        except Exception as exc:
            # Fail closed and LOUDLY: an aggregator that crashed must not read
            # as a measured neutral. available=False distinguishes it from a
            # real unanimous-neutral vote.
            logger.warning(
                "hedge_fund_bridge: vote failed for %s (%s: %s) — abstaining",
                symbol,
                type(exc).__name__,
                exc,
            )
            return self._record_abstention(
                symbol, f"aggregator_error:{type(exc).__name__}"
            )

        if not isinstance(result, dict):
            return self._record_abstention(symbol, "aggregator_returned_non_dict")

        votes = list(result.get("votes") or [])
        signal = {
            "bias": result.get("bias", "neutral"),
            "confidence": _clamp01(result.get("confidence")),
            "votes": votes,
            "source": "hedge_fund_bridge",
            # True: providers were called and this is what they actually said.
            "available": True,
            "providers_consulted": len(self._providers),
            "providers_voting": len(votes),
        }
        self._append_history(symbol, signal)
        return signal

    # ── history ───────────────────────────────────────────────────────

    def _record_abstention(self, symbol: str, reason: str) -> dict[str, Any]:
        """An explicit NOT-MEASURED result.

        `available=False` plus a reason is what keeps "we could not ask anyone"
        visually and programmatically distinct from "we asked and they all said
        neutral".
        """
        signal = {
            "bias": "neutral",
            "confidence": 0.0,
            "votes": [],
            "source": "hedge_fund_bridge",
            "available": False,
            "providers_consulted": 0,
            "providers_voting": 0,
            "reason": reason,
        }
        self._append_history(symbol, signal)
        logger.info("hedge_fund_bridge abstained for %s: %s", symbol, reason)
        return signal

    def _append_history(self, symbol: str, signal: dict[str, Any]) -> None:
        provider_votes = [
            ProviderVote(
                provider=str(v.get("source", "unknown")),
                bias=str(v.get("bias", "neutral")),
                confidence=v.get("confidence", 0.0),
                weight=v.get("weight", 0.0),
            )
            for v in (signal.get("votes") or [])
            if isinstance(v, dict)
        ]
        self._vote_history.append(
            {
                "symbol": symbol,
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "bias": signal.get("bias", "neutral"),
                "confidence": signal.get("confidence", 0.0),
                "available": signal.get("available", False),
                "providers_consulted": signal.get("providers_consulted", 0),
                "providers_voting": len(provider_votes),
                "provider_votes": provider_votes,
            }
        )

    def get_recent_votes(self, limit: int = 10) -> list[dict[str, Any]]:
        if limit <= 0:
            return []
        return self._vote_history[-limit:]

    # ── reporting ─────────────────────────────────────────────────────

    def get_stats(self) -> dict[str, Any]:
        """Real counts. This used to raise AttributeError on `self._providers`."""
        cast = [h for h in self._vote_history if h.get("available")]
        abstained = [h for h in self._vote_history if not h.get("available")]
        return {
            "providers": len(self._providers),
            "provider_names": [
                getattr(p, "__name__", str(p)) for p in self._providers
            ],
            "active_providers": len(self._providers),
            "total_votes_cast": len(self._vote_history),
            "votes_measured": len(cast),
            "votes_abstained": len(abstained),
            "last_bias": self._vote_history[-1]["bias"] if self._vote_history else None,
            "last_timestamp": (
                self._vote_history[-1]["timestamp"] if self._vote_history else None
            ),
        }


__all__ = [
    "HedgeFundBridge",
    "ProviderVote",
    "resolved_provider_count",
    "resolve_providers",
    "provider_count",
    "has_providers",
    "DEFAULT_VOTE_TIMEOUT",
]