"""
Tests for D13: ExecutionHooks lifecycle observer.
"""

import logging

import pytest

from quant_nanggroe.engine.execution_hooks import (
    ExecutionHook,
    ExecutionHooks,
    FunctionHook,
    HookContext,
    HookEvent,
    LoggingHook,
    MetricsHook,
    ValidationHook,
    fire_execution_event,
    get_execution_hooks,
    register_execution_hook,
)


class TestExecutionHooksInvariant:
    """Test the core invariant: hook errors don't abort order path."""

    def test_hook_error_does_not_abort(self):
        """Invariant: a hook that raises does not abort the order path but is recorded."""
        hooks = ExecutionHooks()
        errors = []

        def failing_hook(context):
            errors.append("hook_called")
            raise ValueError("Hook failed!")

        hooks.register(FunctionHook(failing_hook))

        # This should not raise
        context = hooks.fire(HookEvent.PRE_SEND, order={"id": "123"})

        # Hook was called
        assert "hook_called" in errors
        # Error was recorded
        hook_errors = hooks.get_hook_errors()
        assert len(hook_errors) == 1
        assert hook_errors[0][0] == "FunctionHook"
        assert hook_errors[0][1] == HookEvent.PRE_SEND
        assert isinstance(hook_errors[0][2], ValueError)

    def test_multiple_hooks_all_called_even_if_one_fails(self):
        """All hooks should be called even if one fails."""
        hooks = ExecutionHooks()
        calls = []

        def hook1(context):
            calls.append("hook1")

        def hook2(context):
            calls.append("hook2")
            raise ValueError("Hook2 failed!")

        def hook3(context):
            calls.append("hook3")

        hooks.register(FunctionHook(hook1))
        hooks.register(FunctionHook(hook2))
        hooks.register(FunctionHook(hook3))

        hooks.fire(HookEvent.PRE_SEND)

        assert calls == ["hook1", "hook2", "hook3"]

    def test_hook_error_recorded_with_context(self):
        """Hook errors are recorded with hook name and event."""
        hooks = ExecutionHooks()

        def failing_hook(context):
            raise RuntimeError("Specific error")

        hooks.register(FunctionHook(failing_hook, name="MyFailingHook"))

        hooks.fire(HookEvent.POST_VALIDATE, order={"id": "456"})

        hook_errors = hooks.get_hook_errors()
        assert len(hook_errors) == 1
        name, event, error = hook_errors[0]
        assert name == "MyFailingHook"
        assert event == HookEvent.POST_VALIDATE
        assert str(error) == "Specific error"


class TestExecutionHooksBasic:
    """Test basic hooks functionality."""

    def test_register_unregister(self):
        hooks = ExecutionHooks()
        hook = FunctionHook(lambda c: None)

        hooks.register(hook)
        assert hook in hooks._hooks

        hooks.unregister(hook)
        assert hook not in hooks._hooks

    def test_fire_passes_context(self):
        hooks = ExecutionHooks()
        received_context = []

        def capturing_hook(context):
            received_context.append(context)

        hooks.register(FunctionHook(capturing_hook))
        context = hooks.fire(HookEvent.PRE_BUILD, order={"id": "789"}, result="built")

        assert len(received_context) == 1
        assert received_context[0].event == HookEvent.PRE_BUILD
        assert received_context[0].order == {"id": "789"}
        assert received_context[0].result == "built"

    def test_clear_hook_errors(self):
        hooks = ExecutionHooks()

        def failing_hook(context):
            raise ValueError("fail")

        hooks.register(FunctionHook(failing_hook))
        hooks.fire(HookEvent.PRE_SEND)
        assert len(hooks.get_hook_errors()) == 1

        hooks.clear_hook_errors()
        assert len(hooks.get_hook_errors()) == 0


class TestConvenienceHooks:
    """Test convenience hook implementations."""

    def test_function_hook(self):
        calls = []

        def my_func(context):
            calls.append(context.event)

        hook = FunctionHook(my_func, name="my_hook")
        hook.on_event(HookContext(event=HookEvent.PRE_SEND))

        assert calls == [HookEvent.PRE_SEND]

    def test_logging_hook(self, caplog):
        # The hook logs at INFO; the root logger defaults to WARNING, so the
        # capture level has to be opened or the record is dropped before it
        # reaches the handler.
        caplog.set_level(logging.INFO)
        hook = LoggingHook(level=logging.INFO)
        hook.on_event(HookContext(
            event=HookEvent.PRE_SEND,
            order={"id": "123"},
            result={"id": "fill_1"}
        ))

        # Check log was emitted
        assert any("PRE_SEND" in record.getMessage() for record in caplog.records)

    def test_metrics_hook(self):
        hook = MetricsHook()

        hook.on_event(HookContext(event=HookEvent.PRE_SEND))
        hook.on_event(HookContext(event=HookEvent.PRE_SEND))
        hook.on_event(HookContext(event=HookEvent.POST_SEND, error=ValueError("fail")))

        summary = hook.get_summary()
        assert summary["events"]["pre_send"] == 2
        assert summary["events"]["post_send"] == 1
        assert summary["errors"]["post_send"] == 1

    def test_validation_hook_passes(self):
        hook = ValidationHook({
            HookEvent.PRE_VALIDATE: lambda o: o.get("valid", False)
        })

        # Should not raise
        hook.on_event(HookContext(event=HookEvent.PRE_VALIDATE, order={"valid": True}))

    def test_validation_hook_fails(self):
        hook = ValidationHook({
            HookEvent.PRE_VALIDATE: lambda o: o.get("valid", False)
        })

        with pytest.raises(ValueError, match="Validation failed"):
            hook.on_event(HookContext(event=HookEvent.PRE_VALIDATE, order={"valid": False}))


class TestGlobalHooks:
    """Test global hooks functions."""

    def test_global_hooks_singleton(self):
        hooks1 = get_execution_hooks()
        hooks2 = get_execution_hooks()
        assert hooks1 is hooks2

    def test_register_global_hook(self):
        hooks = get_execution_hooks()
        hooks.clear_hook_errors()

        hook = FunctionHook(lambda c: None, name="global_test")
        register_execution_hook(hook)

        # Fire event
        fire_execution_event(HookEvent.PRE_SEND)

        # Hook should be called (no error means it worked)
        assert len(hooks.get_hook_errors()) == 0


class TestInvariantBreakingMutations:
    """Tests that demonstrate failure when invariants are broken."""

    def test_hook_exception_not_propagated(self):
        """If hook exception propagates, this test fails."""
        hooks = ExecutionHooks()

        def failing_hook(context):
            raise RuntimeError("This should not propagate!")

        hooks.register(FunctionHook(failing_hook))

        # This must NOT raise
        try:
            hooks.fire(HookEvent.PRE_SEND)
        except RuntimeError:
            pytest.fail("Hook exception propagated - order path aborted!")

    def test_hook_errors_recorded(self):
        """If hook errors not recorded, this test fails."""
        hooks = ExecutionHooks()

        def failing_hook(context):
            raise ValueError("record me")

        hooks.register(FunctionHook(failing_hook))
        hooks.fire(HookEvent.PRE_SEND)

        errors = hooks.get_hook_errors()
        assert len(errors) == 1, "Hook error not recorded"
        assert isinstance(errors[0][2], ValueError)


if __name__ == "__main__":
    pytest.main([__file__, "-v"])