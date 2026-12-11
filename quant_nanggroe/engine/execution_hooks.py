"""
Independent implementation of ExecutionHooks lifecycle observer.

Based on published algorithm descriptions from Financial-Orchestrator (MIT).
No source code copied; independent implementation from public documentation.
"""

from __future__ import annotations

import logging
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Any, Callable

import pytest

logger = logging.getLogger(__name__)


class HookEvent(Enum):
    """Execution lifecycle events."""
    PRE_VALIDATE = "pre_validate"
    POST_VALIDATE = "post_validate"
    PRE_RISK_CHECK = "pre_risk_check"
    POST_RISK_CHECK = "post_risk_check"
    PRE_BUILD = "pre_build"
    POST_BUILD = "post_build"
    PRE_SEND = "pre_send"
    POST_SEND = "post_send"
    PRE_FILL = "pre_fill"
    POST_FILL = "post_fill"
    ERROR = "error"


@dataclass
class HookContext:
    """Context passed to hooks."""
    event: HookEvent
    order: Any = None
    result: Any = None
    error: Exception | None = None
    metadata: dict[str, Any] = field(default_factory=dict)
    timestamp: datetime = field(default_factory=datetime.utcnow)


class ExecutionHook(ABC):
    """Abstract base class for execution hooks.

    Invariant: a hook that raises does not abort the order path but is recorded.
    """

    @abstractmethod
    def on_event(self, context: HookContext) -> None:
        """Handle an execution event.

        Args:
            context: Event context with order, result, error info

        Note:
            Exceptions raised here are caught and logged but do NOT
            abort the order execution path.
        """
        pass


class ExecutionHooks:
    """Lifecycle observer for order execution.

    Manages a collection of hooks and fires them at appropriate points
    in the order lifecycle.

    Invariant: a hook that raises does not abort the order path but is recorded.
    """

    def __init__(self):
        self._hooks: list[ExecutionHook] = []
        self._hook_errors: list[tuple[str, HookEvent, Exception]] = []

    def register(self, hook: ExecutionHook) -> None:
        """Register a hook."""
        self._hooks.append(hook)
        logger.debug("Registered hook: %s", hook.__class__.__name__)

    def unregister(self, hook: ExecutionHook) -> bool:
        """Unregister a hook. Returns True if it was registered."""
        try:
            self._hooks.remove(hook)
            return True
        except ValueError:
            return False

    def fire(self, event: HookEvent, **context_kwargs) -> HookContext:
        """Fire an event to all registered hooks.

        Args:
            event: The event type
            **context_kwargs: Additional context (order, result, error, etc.)

        Returns:
            The context that was passed to hooks
        """
        context = HookContext(event=event, **context_kwargs)

        for hook in self._hooks:
            try:
                hook.on_event(context)
            except Exception as e:
                # Invariant: hook errors don't abort the order path
                hook_name = getattr(hook, "name", None) or hook.__class__.__name__
                self._hook_errors.append((hook_name, event, e))
                logger.warning(
                    "Hook %s raised during %s: %s (order path continues)",
                    hook_name, event.value, e
                )

        return context

    def get_hook_errors(self) -> list[tuple[str, HookEvent, Exception]]:
        """Get recorded hook errors."""
        return self._hook_errors.copy()

    def clear_hook_errors(self) -> None:
        """Clear recorded hook errors."""
        self._hook_errors.clear()


# ──────────────────────────────────────────────────────────────────────
# Convenience hook implementations
# ──────────────────────────────────────────────────────────────────────

class FunctionHook(ExecutionHook):
    """Hook that wraps a callable."""

    def __init__(self, func: Callable[[HookContext], None], name: str | None = None):
        self.func = func
        self.name = name

    def on_event(self, context: HookContext) -> None:
        self.func(context)


class LoggingHook(ExecutionHook):
    """Hook that logs execution events."""

    def __init__(self, level: int = logging.INFO):
        self.level = level

    def on_event(self, context: HookContext) -> None:
        logger.log(
            self.level,
            "Execution %s: order=%s result=%s error=%s",
            # The enum NAME (PRE_SEND), not its value: this line is read by a
            # human tailing the log, and the name is what the operator greps.
            context.event.name,
            getattr(context.order, "id", context.order),
            getattr(context.result, "id", context.result),
            context.error
        )


class MetricsHook(ExecutionHook):
    """Hook that collects execution metrics."""

    def __init__(self):
        self.events_count: dict[HookEvent, int] = {}
        self.errors_count: dict[HookEvent, int] = {}
        self.latencies: dict[HookEvent, list[float]] = {}

    def on_event(self, context: HookContext) -> None:
        self.events_count[context.event] = self.events_count.get(context.event, 0) + 1

        if context.error:
            self.errors_count[context.event] = self.errors_count.get(context.event, 0) + 1

        # Track latency if available
        if "start_time" in context.metadata and "end_time" in context.metadata:
            latency = (context.metadata["end_time"] - context.metadata["start_time"]).total_seconds()
            self.latencies.setdefault(context.event, []).append(latency)

    def get_summary(self) -> dict[str, Any]:
        return {
            "events": {e.value: c for e, c in self.events_count.items()},
            "errors": {e.value: c for e, c in self.errors_count.items()},
            "avg_latency": {
                e.value: sum(l) / len(l) if l else 0
                for e, l in self.latencies.items()
            }
        }


class ValidationHook(ExecutionHook):
    """Hook that validates orders at specific points."""

    def __init__(self, validators: dict[HookEvent, Callable[[Any], bool]]):
        self.validators = validators

    def on_event(self, context: HookContext) -> None:
        if context.event in self.validators and context.order:
            validator = self.validators[context.event]
            if not validator(context.order):
                raise ValueError(f"Validation failed for {context.event.value}")


# ──────────────────────────────────────────────────────────────────────
# Global hooks instance
# ──────────────────────────────────────────────────────────────────────

_execution_hooks = ExecutionHooks()


def get_execution_hooks() -> ExecutionHooks:
    """Get the global execution hooks instance."""
    return _execution_hooks


def register_execution_hook(hook: ExecutionHook) -> None:
    """Register a hook globally."""
    _execution_hooks.register(hook)


def fire_execution_event(event: HookEvent, **context_kwargs) -> HookContext:
    """Fire an execution event globally."""
    return _execution_hooks.fire(event, **context_kwargs)