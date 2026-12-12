"""Observability contract: what an operator surface is allowed to render.

The payload exists so an HTTP handler has one shape to serve. Its rule is the
same as the record's: it may say "we do not know", it may never say "fine".

  * missing state file  -> ``state: insufficient_data``, ``usable: False``,
    with the error named (not a 200 that reads as health);
  * corrupt state file  -> same, carrying the schema error text;
  * a valid but old record -> ``stale: True`` and ``usable: False``, even
    though ``state`` is ``ok``. A week-old "everything measured" is not
    evidence about today, and the two facts must not be conflated.
"""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone

from quant_nanggroe.engine.analytics.self_eval import (
    DEFAULT_MAX_AGE_HOURS,
    STATE_INSUFFICIENT,
    STATE_OK,
    api_payload,
    is_stale,
    record,
)

NOW = datetime(2026, 11, 24, 12, 0, tzinfo=timezone.utc)
PNLS = [1.0, 0.5, -0.2, 0.8, 0.3, 1.2, -0.4, 0.6, 0.9, -0.1, 0.7, 0.4]


def _book(now: datetime = NOW) -> list[dict]:
    return [
        {
            "strategy": "trend",
            "symbol": "EURUSD",
            "pnl": pnl,
            "close_time": (now - timedelta(days=i + 1)).timestamp(),
            "magic": 1111,
            "entry": 100.0,
            "sl": 99.0,
            "exit_price": 100.5 if pnl > 0 else 99.5,
        }
        for i, pnl in enumerate(PNLS)
    ]


def test_api_payload_for_missing_state_is_insufficient_not_ok(tmp_path):
    payload = api_payload(tmp_path / "self_eval_state.json", now=NOW)

    assert payload["state"] == STATE_INSUFFICIENT
    assert payload["usable"] is False
    assert payload["error"] == "SelfEvalError"
    assert "missing" in payload["reason"]
    assert payload["strategies"] == {}
    assert payload["flagged"] == []


def test_api_payload_for_corrupt_state_surfaces_the_error_never_ok(tmp_path):
    path = tmp_path / "self_eval_state.json"
    path.write_text("not json at all", encoding="utf-8")
    payload = api_payload(path, now=NOW)
    assert payload["state"] == STATE_INSUFFICIENT
    assert payload["usable"] is False
    assert "not valid JSON" in payload["reason"]

    # Structurally valid JSON, wrong schema: still refused, with the reason.
    path.write_text(json.dumps({"schema_version": 1, "state": "ok"}), encoding="utf-8")
    payload = api_payload(path, now=NOW)
    assert payload["state"] == STATE_INSUFFICIENT
    assert payload["usable"] is False
    assert "does not match schema" in payload["reason"]


def test_api_payload_mirrors_a_fresh_record(tmp_path):
    path = tmp_path / "self_eval_state.json"
    written = record(_book(), path=path, now=NOW)
    payload = api_payload(path, now=NOW + timedelta(hours=1))

    assert payload["state"] == written["state"] == STATE_OK
    assert payload["usable"] is True
    assert payload["stale"] is False
    assert payload["generated_at"] == written["generated_at"]
    assert payload["required_samples"] == written["required_samples"]
    assert payload["strategies"] == written["strategies"]
    assert payload["flagged"] == written["flagged"]
    assert payload["proposals"] == written["proposals"]


def test_stale_record_is_not_usable_even_when_it_measured_ok(tmp_path):
    path = tmp_path / "self_eval_state.json"
    written = record(_book(), path=path, now=NOW)
    assert written["state"] == STATE_OK

    later = NOW + timedelta(hours=DEFAULT_MAX_AGE_HOURS + 1)
    payload = api_payload(path, now=later)
    assert payload["state"] == STATE_OK  # the measurement itself still stands
    assert payload["stale"] is True
    assert payload["usable"] is False  # but it is not evidence about now

    assert is_stale(written, now=NOW + timedelta(hours=DEFAULT_MAX_AGE_HOURS - 1)) is False
    assert is_stale(written, now=later) is True
    # An unparseable timestamp is not fresh: it is unmeasurable.
    assert is_stale({"generated_at": "yesterday-ish"}, now=NOW) is True
