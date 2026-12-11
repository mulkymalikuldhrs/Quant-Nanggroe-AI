"""An idle engine must still heartbeat.

Guardian reads `paper_state/state.json` and calls a stale or missing file
CRITICAL. The only writer was the post-fill snapshot, so a pipeline that ran
every candle and deliberately placed no order looked dead. Liveness belongs to
the cycle, not to a fill.
"""

from __future__ import annotations

import asyncio
import json
from datetime import datetime, timezone

import pytest

from quant_nanggroe.engine.state_writer import PaperStateWriter


def _payload(path):
    return json.loads(path.read_text(encoding="utf-8"))


class TestTouchHeartbeat:
    def test_refreshes_timestamp_and_preserves_account_fields(self, tmp_path):
        writer = PaperStateWriter(tmp_path)
        state = tmp_path / "state.json"
        old = "2026-12-01T00:00:00Z"
        state.write_text(
            json.dumps({"timestamp": old, "total_value": 12345.67, "drawdown": 4.2}),
            encoding="utf-8",
        )

        writer.touch_heartbeat()

        after = _payload(state)
        assert after["timestamp"] != old
        assert after["total_value"] == 12345.67, "heartbeat must not rewrite equity"
        assert after["drawdown"] == 4.2
        # Parses as ISO-8601 UTC — what Guardian's measurement expects.
        parsed = datetime.fromisoformat(after["timestamp"].replace("Z", "+00:00"))
        assert parsed.tzinfo is not None

    def test_missing_file_writes_timestamp_without_inventing_equity(self, tmp_path):
        writer = PaperStateWriter(tmp_path)

        writer.touch_heartbeat()

        after = _payload(tmp_path / "state.json")
        assert "timestamp" in after
        assert "total_value" not in after, (
            "a liveness touch must not fabricate a zero account balance"
        )

    def test_unreadable_file_is_not_clobbered(self, tmp_path):
        writer = PaperStateWriter(tmp_path)
        state = tmp_path / "state.json"
        state.write_text("{not json", encoding="utf-8")

        with pytest.raises(json.JSONDecodeError):
            writer.touch_heartbeat()

        assert state.read_text(encoding="utf-8") == "{not json"


def test_pipeline_writes_heartbeat_before_data_fetch(monkeypatch):
    """The cycle touches the heartbeat even when the data step fails."""
    from quant_nanggroe.engine.agentic.autonomous import AutonomousPipeline
    import quant_nanggroe.engine.state_writer as state_writer

    calls = []
    monkeypatch.setattr(state_writer, "touch_heartbeat", lambda: calls.append(1))

    class _Correction:
        def record(self, *args, **kwargs):
            pass

    pipeline = AutonomousPipeline.__new__(AutonomousPipeline)
    pipeline._run_lock = asyncio.Lock()
    pipeline.correction = _Correction()
    pipeline._cot_guard_invocations = 0
    pipeline._cot_guard_failures = 0

    async def _no_data(*args, **kwargs):
        return None

    monkeypatch.setattr(pipeline, "_fetch_data", _no_data)

    result = asyncio.run(pipeline.run("EURUSD"))

    assert not result.success
    assert calls, "heartbeat must be written before the first network/data step"
