"""
Tests for D10: LoopBase/LoopMeta step framework.
"""

import pytest

from quant_nanggroe.engine.agentic.loop_base import (
    ConditionalStep,
    FunctionStep,
    LoopBase,
    Step,
    StepError,
    StepResult,
    TryStep,
)


class TestStepExecutionOrder:
    """Test that steps run in declared order."""

    def test_steps_run_in_declaration_order(self):
        """Invariant: steps run in declared order."""
        execution_order = []

        class OrderedPipeline(LoopBase[dict]):
            step1 = FunctionStep(lambda s: execution_order.append("step1"))
            step2 = FunctionStep(lambda s: execution_order.append("step2"))
            step3 = FunctionStep(lambda s: execution_order.append("step3"))

        pipeline = OrderedPipeline()
        pipeline.run({})

        assert execution_order == ["step1", "step2", "step3"]

    def test_failing_step_stops_loop(self):
        """Invariant: a failing step stops the loop."""
        execution_order = []

        class FailingPipeline(LoopBase[dict]):
            step1 = FunctionStep(lambda s: execution_order.append("step1"))
            step2 = FunctionStep(lambda s: (_ for _ in ()).throw(ValueError("fail")))
            step3 = FunctionStep(lambda s: execution_order.append("step3"))

        pipeline = FailingPipeline()
        with pytest.raises(StepError):
            pipeline.run({})

        # step3 should not have executed
        assert execution_order == ["step1"]
        assert pipeline.stopped
        assert pipeline.stop_reason == "step2"

    def test_error_names_the_step(self):
        """Invariant: the error names the step that failed."""
        class NamedErrorPipeline(LoopBase[dict]):
            failing_step = FunctionStep(lambda s: (_ for _ in ()).throw(ValueError("something went wrong")))

        pipeline = NamedErrorPipeline()
        with pytest.raises(StepError) as exc_info:
            pipeline.run({})

        assert exc_info.value.step_name == "failing_step"
        assert "failing_step" in str(exc_info.value)


class TestStepResults:
    """Test step result tracking."""

    def test_history_records_all_steps(self):
        class ResultPipeline(LoopBase[dict]):
            step1 = FunctionStep(lambda s: "result1")
            step2 = FunctionStep(lambda s: "result2")

        pipeline = ResultPipeline()
        pipeline.run({})

        history = pipeline.get_step_results()
        assert len(history) == 2
        assert history[0].step_name == "step1"
        assert history[0].success
        assert history[0].result == "result1"
        assert history[1].step_name == "step2"
        assert history[1].success
        assert history[1].result == "result2"

    def test_failed_step_in_history(self):
        class FailPipeline(LoopBase[dict]):
            step1 = FunctionStep(lambda s: "ok")
            step2 = FunctionStep(lambda s: (_ for _ in ()).throw(ValueError("fail")))

        pipeline = FailPipeline()
        with pytest.raises(StepError):
            pipeline.run({})

        history = pipeline.get_step_results()
        assert len(history) == 2
        assert history[0].success
        assert not history[1].success
        assert history[1].error is not None
        assert history[1].error.step_name == "step2"

    def test_get_successful_and_failed_results(self):
        class MixedPipeline(LoopBase[dict]):
            step1 = FunctionStep(lambda s: "ok")
            step2 = FunctionStep(lambda s: (_ for _ in ()).throw(ValueError("fail")))

        pipeline = MixedPipeline()
        with pytest.raises(StepError):
            pipeline.run({})

        successful = pipeline.get_successful_results()
        failed = pipeline.get_failed_results()

        assert len(successful) == 1
        assert successful[0].step_name == "step1"
        assert len(failed) == 1
        assert failed[0].step_name == "step2"


class TestRunUntil:
    """Test run_until functionality."""

    def test_run_until_stops_at_named_step(self):
        execution_order = []

        class UntilPipeline(LoopBase[dict]):
            step1 = FunctionStep(lambda s: execution_order.append("step1"))
            step2 = FunctionStep(lambda s: execution_order.append("step2"))
            step3 = FunctionStep(lambda s: execution_order.append("step3"))

        pipeline = UntilPipeline()
        pipeline.run_until("step2", {})

        assert execution_order == ["step1", "step2"]
        assert not pipeline.stopped


class TestConvenienceSteps:
    """Test convenience step implementations."""

    def test_function_step(self):
        def my_func(state):
            return state.get("value", 0) * 2

        step = FunctionStep(my_func, name="double")
        result = step.execute({"value": 5})
        assert result == 10

    def test_conditional_step_executes_when_true(self):
        inner = FunctionStep(lambda s: "executed", name="inner")
        cond = ConditionalStep(inner, lambda s: s.get("flag", False), name="cond")

        result = cond.execute({"flag": True})
        assert result == "executed"

    def test_conditional_step_skips_when_false(self):
        inner = FunctionStep(lambda s: "executed", name="inner")
        cond = ConditionalStep(inner, lambda s: s.get("flag", False), name="cond")

        result = cond.execute({"flag": False})
        assert result is None

    def test_try_step_catches_exception(self):
        failing = FunctionStep(lambda s: (_ for _ in ()).throw(ValueError("fail")), name="fail")
        try_step = TryStep(failing, default="fallback", name="try")

        result = try_step.execute({})
        assert result == "fallback"

    def test_try_step_calls_on_error(self):
        errors = []
        failing = FunctionStep(lambda s: (_ for _ in ()).throw(ValueError("fail")), name="fail")
        try_step = TryStep(failing, on_error=lambda e, s: errors.append(str(e)), name="try")

        result = try_step.execute({})
        assert result is None
        assert len(errors) == 1
        assert "fail" in errors[0]


class TestStateManagement:
    """Test state passing through steps."""

    def test_state_mutated_across_steps(self):
        class StatePipeline(LoopBase[dict]):
            step1 = FunctionStep(lambda s: s.update({"a": 1}) or s)
            step2 = FunctionStep(lambda s: s.update({"b": s["a"] + 1}) or s)

        pipeline = StatePipeline()
        final = pipeline.run({})

        assert final == {"a": 1, "b": 2}

    def test_initial_state_passed_to_run(self):
        class StatePipeline(LoopBase[dict]):
            step1 = FunctionStep(lambda s: s["value"])

        pipeline = StatePipeline()
        result = pipeline.run({"value": 42})
        # step1 returns the value, but state is preserved
        assert pipeline.state == {"value": 42}


class TestInvariantBreakingMutations:
    """Tests that demonstrate failure when invariants are broken."""

    def test_step_order_enforced(self):
        """If steps run out of order, this test fails."""
        execution_order = []

        class OrderedPipeline(LoopBase[dict]):
            step1 = FunctionStep(lambda s: execution_order.append("step1"))
            step2 = FunctionStep(lambda s: execution_order.append("step2"))
            step3 = FunctionStep(lambda s: execution_order.append("step3"))

        pipeline = OrderedPipeline()
        pipeline.run({})

        assert execution_order == ["step1", "step2", "step3"], (
            f"Steps executed out of order: {execution_order}"
        )

    def test_failing_step_stops_execution(self):
        """If a failing step doesn't stop the loop, this test fails."""
        execution_order = []

        class FailingPipeline(LoopBase[dict]):
            step1 = FunctionStep(lambda s: execution_order.append("step1"))
            step2 = FunctionStep(lambda s: (_ for _ in ()).throw(ValueError("fail")))
            step3 = FunctionStep(lambda s: execution_order.append("step3"))

        pipeline = FailingPipeline()
        with pytest.raises(StepError):
            pipeline.run({})

        assert execution_order == ["step1"], (
            f"Steps after failure should not execute: {execution_order}"
        )

    def test_error_includes_step_name(self):
        """If error doesn't include step name, this test fails."""
        class NamedErrorPipeline(LoopBase[dict]):
            my_failing_step = FunctionStep(lambda s: (_ for _ in ()).throw(ValueError("fail")))

        pipeline = NamedErrorPipeline()
        try:
            pipeline.run({})
            pytest.fail("Should have raised StepError")
        except StepError as e:
            assert e.step_name == "my_failing_step", (
                f"Error doesn't name the step: {e}"
            )


if __name__ == "__main__":
    pytest.main([__file__, "-v"])