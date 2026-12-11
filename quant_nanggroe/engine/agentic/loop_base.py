"""
Independent implementation of LoopBase/LoopMeta step framework.

Based on published algorithm descriptions from RD-Agent (MIT).
No source code copied; independent implementation from public documentation.
"""

from __future__ import annotations

import logging
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any, Generic, TypeVar

logger = logging.getLogger(__name__)

TState = TypeVar("TState")
TStepResult = TypeVar("TStepResult")


class StepError(Exception):
    """Raised when a step fails.

    Invariant: the error names the step that failed.
    """

    def __init__(self, step_name: str, message: str, original: Exception | None = None):
        self.step_name = step_name
        self.original = original
        super().__init__(f"Step '{step_name}' failed: {message}")


@dataclass
class StepResult(Generic[TStepResult]):
    """Result of a single step execution."""
    step_name: str
    success: bool
    result: TStepResult | None = None
    error: StepError | None = None
    metadata: dict[str, Any] = field(default_factory=dict)

    @classmethod
    def success_result(cls, step_name: str, result: TStepResult, **metadata) -> "StepResult":
        return cls(step_name=step_name, success=True, result=result, metadata=metadata)

    @classmethod
    def failure_result(cls, step_name: str, error: Exception, **metadata) -> "StepResult":
        step_error = error if isinstance(error, StepError) else StepError(step_name, str(error), error)
        return cls(step_name=step_name, success=False, error=step_error, metadata=metadata)


class Step(ABC, Generic[TState, TStepResult]):
    """Abstract base class for a pipeline step.

    Each step has a name and executes with a state, returning a result.
    """

    def __init__(self, name: str | None = None):
        self.name = name or self.__class__.__name__

    @abstractmethod
    def execute(self, state: TState) -> TStepResult:
        """Execute the step with the given state.

        Args:
            state: Current pipeline state

        Returns:
            Step result
        """
        pass

    def __repr__(self) -> str:
        return f"Step({self.name})"


class LoopMeta(type):
    """Metaclass for LoopBase that collects declared steps.

    Invariant: steps run in declared order.
    """

    def __new__(mcs, name, bases, namespace):
        # Collect steps from class definition
        steps = []
        for key, value in namespace.items():
            if isinstance(value, Step):
                value.name = key  # Use attribute name as step name
                steps.append((key, value))

        # Sort by declaration order (Python 3.7+ preserves dict insertion order)
        namespace["_declared_steps"] = [s[1] for s in steps]

        cls = super().__new__(mcs, name, bases, namespace)
        return cls


class LoopBase(Generic[TState], metaclass=LoopMeta):
    """Base class for step-based loops.

    Steps are declared as class attributes and execute in declaration order.
    A failing step stops the loop and the error names the step.
    """

    _declared_steps: list[Step] = []

    def __init__(self, initial_state: TState | None = None):
        self.state = initial_state
        self.history: list[StepResult] = []
        self._stopped = False
        self._stop_reason: str | None = None

    def run(self, state: TState | None = None) -> TState:
        """Run all declared steps in order.

        Invariant: steps run in declared order; a failing step stops the loop
        and the error names the step.

        Args:
            state: Optional initial state (overrides self.state)

        Returns:
            Final state

        Raises:
            StepError: If a step fails (wrapped with step name)
        """
        if state is not None:
            self.state = state

        self.history = []
        self._stopped = False
        self._stop_reason = None

        for step in self._declared_steps:
            logger.debug("Executing step: %s", step.name)
            try:
                result = step.execute(self.state)
                step_result = StepResult.success_result(step.name, result)
                self.history.append(step_result)
                logger.debug("Step %s succeeded", step.name)
            except Exception as e:
                step_result = StepResult.failure_result(step.name, e)
                self.history.append(step_result)
                self._stopped = True
                self._stop_reason = step.name
                logger.error("Step %s failed: %s", step.name, e)
                # Re-raise as StepError with step name
                if isinstance(e, StepError):
                    raise
                raise StepError(step.name, str(e), e)

        return self.state

    def run_until(self, step_name: str, state: TState | None = None) -> TState:
        """Run steps up to and including the named step."""
        if state is not None:
            self.state = state

        self.history = []
        self._stopped = False

        for step in self._declared_steps:
            logger.debug("Executing step: %s", step.name)
            try:
                result = step.execute(self.state)
                step_result = StepResult.success_result(step.name, result)
                self.history.append(step_result)
            except Exception as e:
                step_result = StepResult.failure_result(step.name, e)
                self.history.append(step_result)
                self._stopped = True
                self._stop_reason = step.name
                if isinstance(e, StepError):
                    raise
                raise StepError(step.name, str(e), e)

            if step.name == step_name:
                break

        return self.state

    @property
    def stopped(self) -> bool:
        """Whether the loop was stopped by a failure."""
        return self._stopped

    @property
    def stop_reason(self) -> str | None:
        """Name of the step that caused the stop."""
        return self._stop_reason

    def get_step_results(self) -> list[StepResult]:
        """Get all step results."""
        return self.history

    def get_successful_results(self) -> list[StepResult]:
        """Get only successful step results."""
        return [r for r in self.history if r.success]

    def get_failed_results(self) -> list[StepResult]:
        """Get only failed step results."""
        return [r for r in self.history if not r.success]


# ──────────────────────────────────────────────────────────────────────
# Convenience step implementations
# ──────────────────────────────────────────────────────────────────────

class FunctionStep(Step[TState, TStepResult]):
    """Step that wraps a callable."""

    def __init__(self, func, name: str | None = None):
        super().__init__(name or func.__name__)
        self.func = func

    def execute(self, state: TState) -> TStepResult:
        return self.func(state)


class ConditionalStep(Step[TState, TStepResult]):
    """Step that only executes if a condition is met."""

    def __init__(self, step: Step[TState, TStepResult], condition, name: str | None = None):
        super().__init__(name or f"conditional_{step.name}")
        self.step = step
        self.condition = condition

    def execute(self, state: TState) -> TStepResult:
        if self.condition(state):
            return self.step.execute(state)
        return None  # type: ignore


class TryStep(Step[TState, TStepResult]):
    """Step that catches exceptions and returns a default."""

    def __init__(
        self,
        step: Step[TState, TStepResult],
        default: TStepResult | None = None,
        on_error=None,
        name: str | None = None
    ):
        super().__init__(name or f"try_{step.name}")
        self.step = step
        self.default = default
        self.on_error = on_error

    def execute(self, state: TState) -> TStepResult:
        try:
            return self.step.execute(state)
        except Exception as e:
            if self.on_error:
                self.on_error(e, state)
            return self.default


# ──────────────────────────────────────────────────────────────────────
# Example usage pattern
# ──────────────────────────────────────────────────────────────────────

@dataclass
class PipelineState:
    """Example pipeline state."""
    data: Any = None
    processed: bool = False
    result: Any = None
    error: str | None = None


class DataLoadStep(Step[PipelineState, dict]):
    def execute(self, state: PipelineState) -> dict:
        state.data = {"values": [1, 2, 3, 4, 5]}
        return state.data


class ProcessStep(Step[PipelineState, list]):
    def execute(self, state: PipelineState) -> list:
        if state.data is None:
            raise StepError(self.name, "No data loaded")
        processed = [x * 2 for x in state.data["values"]]
        state.processed = True
        return processed


class SaveStep(Step[PipelineState, str]):
    def execute(self, state: PipelineState) -> str:
        if not state.processed:
            raise StepError(self.name, "Data not processed")
        state.result = "saved"
        return state.result


class ExamplePipeline(LoopBase[PipelineState]):
    """Example pipeline demonstrating step declaration order."""
    load = DataLoadStep()
    process = ProcessStep()
    save = SaveStep()


if __name__ == "__main__":
    pipeline = ExamplePipeline()
    final_state = pipeline.run(PipelineState())
    print(f"Final state: {final_state}")
    print(f"History: {pipeline.get_step_results()}")