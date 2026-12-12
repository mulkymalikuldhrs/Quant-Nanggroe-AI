"""Self-evaluation — periodic per-strategy/regime records and expectancy drift.

WHAT THIS ANSWERS
  "Is the edge this strategy was admitted on still there?" Every run measures
  the closed-trade book the same way :mod:`strategy_scorecard` does, writes one
  timestamped record to a JSON state file, and compares the newest expectancy
  against the one recorded by the previous run. A strategy whose recent
  expectancy has fallen below its own baseline by more than ``margin`` is
  reported as decayed, with the two numbers and the sample counts that produced
  the verdict.

FAIL-CLOSED, BECAUSE THE ALTERNATIVE IS A SILENT PASS
  A self-evaluation that answers "fine" when it has nothing to measure is worse
  than none: it converts "we do not know" into "we checked". So:

  * No rows, or fewer than ``required_samples`` in a bucket, yields
    ``state: "insufficient_data"`` -- never ``ok``, never a flag.
  * A bucket whose rows cannot be attributed to the strategy that carries the
    label is ``blocked``, not ``ok`` (:func:`strategy_scorecard.attribution_of`
    is the existing rule; this module reuses it rather than re-deriving it).
  * A missing state file is "first run, no baseline"; a *corrupt* or
    schema-invalid state file raises :class:`SelfEvalError`. A default record
    returned for a corrupt file would present invented baselines as measured.

PROPOSE-ONLY
  This module computes ``proposals`` and never acts on them. It does not import
  the lifecycle manager, the strategy registry, ``trading_permission`` or the
  risk constants, and the only file it writes is the state path it is given.
  Demotion is a decision for the caller that owns those gates.

REGIME BUCKETS
  Rows are also grouped by the regime they were taken in
  (``regime_at_entry`` / ``regime`` / ``market_regime``). The journal's
  ``trades`` table has no regime column today, so live rows land in the
  ``unknown`` bucket -- published, with its sample count, rather than dropped.
"""
from __future__ import annotations

import json
import logging
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Iterable, Mapping, Sequence

from quant_nanggroe.engine.analytics.pnl_evaluator import _atomic_write_json
from quant_nanggroe.engine.analytics.strategy_scorecard import (
    _journal_total_trades,
    _read_trades,
    compute_scorecard,
)

logger = logging.getLogger(__name__)

SCHEMA_VERSION = 1

DEFAULT_STATE_PATH = Path(__file__).resolve().parents[3] / "data" / "self_eval_state.json"
DEFAULT_WINDOW_DAYS = 30
DEFAULT_MIN_SAMPLES = 10
DEFAULT_DRIFT_MARGIN = 0.0
#: A record older than this is not evidence about today.
DEFAULT_MAX_AGE_HOURS = 24.0 * 7

#: ``strategy_scorecard.compute_scorecard`` refuses a verdict below 10 closed
#: trades (its own ``n < 10`` floor, where ``INSUFFICIENT_DATA`` is returned).
#: A bucket cannot be called ``ok`` below that, whatever ``min_samples`` says --
#: otherwise the record's own ``verdict`` would contradict its ``state``.
MIN_SAMPLES_FOR_VERDICT = 10

STATE_OK = "ok"
STATE_BLOCKED = "blocked"
STATE_INSUFFICIENT = "insufficient_data"
_STATES = frozenset({STATE_OK, STATE_BLOCKED, STATE_INSUFFICIENT})

DRIFT_OK = "ok"
DRIFT_DECAYED = "decayed"
DRIFT_NO_BASELINE = "no_baseline"
DRIFT_INSUFFICIENT = "insufficient_data"
_DRIFT_STATUSES = frozenset(
    {DRIFT_OK, DRIFT_DECAYED, DRIFT_NO_BASELINE, DRIFT_INSUFFICIENT}
)

REGIME_UNKNOWN = "unknown"
_REGIME_KEYS = ("regime_at_entry", "regime", "market_regime")

#: Copied verbatim from the scorecard so a record is self-contained: a reader
#: must not need the scorecard to learn what was measured.
_METRIC_KEYS = (
    "expectancy",
    "win_rate",
    "avg_win",
    "avg_loss",
    "avg_rr",
    "profit_factor",
    "sharpe",
    "max_drawdown",
    "t_statistic",
    "total_pnl",
)

_NEGATIVE_VERDICTS = frozenset({"NEGATIVE_EDGE"})


class SelfEvalError(ValueError):
    """The state file is missing, unreadable, not JSON, or off-schema."""


# ── small helpers ────────────────────────────────────────────────────────


def _is_num(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _iso(moment: datetime) -> str:
    return moment.astimezone(timezone.utc).isoformat()


def _parse_ts(value: Any) -> datetime | None:
    """Epoch seconds/millis, ISO text or datetime -> aware UTC datetime.

    Returns ``None`` when the value carries no usable time. A row that cannot
    be placed in time cannot support a claim about a window, so callers count
    those rows instead of guessing a timestamp for them.
    """
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, datetime):
        moment = value
    elif _is_num(value):
        seconds = float(value)
        if seconds <= 0:
            return None
        if seconds > 1e11:  # milliseconds
            seconds /= 1000.0
        try:
            return datetime.fromtimestamp(seconds, tz=timezone.utc)
        except (OverflowError, OSError, ValueError):
            return None
    elif isinstance(value, str):
        text = value.strip()
        if not text:
            return None
        if text.lstrip("-").isdigit():
            return _parse_ts(int(text))
        try:
            moment = datetime.fromisoformat(text.replace("Z", "+00:00"))
        except ValueError:
            return None
        if moment.tzinfo is None:
            moment = moment.replace(tzinfo=timezone.utc)
    else:
        return None
    return moment.astimezone(timezone.utc)


def _regime_of(row: Mapping[str, Any]) -> str:
    for key in _REGIME_KEYS:
        value = row.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip().lower()
    return REGIME_UNKNOWN


def _pnl_of(row: Mapping[str, Any]) -> float | None:
    value = row.get("pnl")
    if value is None or isinstance(value, bool):
        return None
    try:
        pnl = float(value)
    except (TypeError, ValueError):
        return None
    if pnl == 0.0:
        # A zero PnL is not a measured outcome here: the scorecard's measured
        # set is defined by a non-zero realised PnL, and a 0.0 that came from
        # an unobserved exit would otherwise be averaged in as a flat trade.
        return None
    return pnl


def _validate_args(window_days: int, min_samples: int, drift_margin: float) -> None:
    if not isinstance(window_days, int) or isinstance(window_days, bool) or window_days <= 0:
        raise ValueError(f"window_days must be a positive int, got {window_days!r}")
    if not isinstance(min_samples, int) or isinstance(min_samples, bool) or min_samples <= 0:
        raise ValueError(f"min_samples must be a positive int, got {min_samples!r}")
    if not _is_num(drift_margin) or drift_margin < 0:
        raise ValueError(f"drift_margin must be a non-negative number, got {drift_margin!r}")


def required_samples_for(min_samples: int) -> int:
    """The sample bar a bucket must clear to be called measured."""
    return max(int(min_samples), MIN_SAMPLES_FOR_VERDICT)


# ── drift ────────────────────────────────────────────────────────────────


def detect_drift(
    recent_expectancy: float | None,
    recent_samples: int | None,
    baseline_expectancy: float | None = None,
    baseline_samples: int | None = None,
    *,
    margin: float = DEFAULT_DRIFT_MARGIN,
    required_samples: int = DEFAULT_MIN_SAMPLES,
) -> dict:
    """Compare recent expectancy against its baseline.

    ``flagged`` is True when ``recent_expectancy < baseline_expectancy - margin``
    -- a genuine decline, not a flat line (margin 0.0 flags any drop). The
    numbers that produced the verdict are returned beside it so the flag can
    never be quoted without them.

    ``insufficient_data`` outranks everything: with too few recent samples, or
    too few baseline samples when a baseline sample count is supplied, there is
    nothing to compare and no flag either way.
    """
    if not _is_num(margin) or margin < 0:
        raise ValueError(f"margin must be a non-negative number, got {margin!r}")

    out: dict[str, Any] = {
        "status": DRIFT_INSUFFICIENT,
        "flagged": False,
        "recent_expectancy": (
            round(float(recent_expectancy), 6) if _is_num(recent_expectancy) else None
        ),
        "recent_samples": int(recent_samples) if _is_num(recent_samples) else None,
        "baseline_expectancy": (
            round(float(baseline_expectancy), 6) if _is_num(baseline_expectancy) else None
        ),
        "baseline_samples": int(baseline_samples) if _is_num(baseline_samples) else None,
        "drop": None,
        "margin": float(margin),
        "required_samples": int(required_samples),
        "reason": "",
    }

    if not _is_num(recent_expectancy) or not _is_num(recent_samples):
        out["reason"] = "no measured recent expectancy for this strategy"
        return out
    if recent_samples < required_samples:
        out["reason"] = (
            f"recent samples {int(recent_samples)} < required {int(required_samples)}"
        )
        return out
    if not _is_num(baseline_expectancy):
        out["status"] = DRIFT_NO_BASELINE
        out["reason"] = "no recorded baseline expectancy to compare against"
        return out
    if _is_num(baseline_samples) and baseline_samples < required_samples:
        out["reason"] = (
            f"baseline samples {int(baseline_samples)} < required "
            f"{int(required_samples)}"
        )
        return out

    base = float(baseline_expectancy)
    recent = float(recent_expectancy)
    drop = base - recent
    flagged = recent < base - margin
    out["status"] = DRIFT_DECAYED if flagged else DRIFT_OK
    out["flagged"] = bool(flagged)
    out["drop"] = round(drop, 6)
    out["reason"] = (
        f"recent expectancy {recent:.6f} vs baseline {base:.6f} "
        f"(drop {drop:.6f}, margin {float(margin):.6f})"
    )
    return out


def _baseline_from_previous(previous: Mapping[str, Any] | None) -> dict[str, dict]:
    """Per-strategy baseline numbers carried by a previous record."""
    if not isinstance(previous, Mapping):
        return {}
    strategies = previous.get("strategies")
    if not isinstance(strategies, Mapping):
        return {}
    out: dict[str, dict] = {}
    for name, entry in strategies.items():
        if not isinstance(entry, Mapping):
            continue
        metrics = entry.get("metrics")
        expectancy = metrics.get("expectancy") if isinstance(metrics, Mapping) else None
        if not _is_num(expectancy):
            continue
        out[str(name)] = {
            "expectancy": float(expectancy),
            "n_trades": entry.get("n_trades"),
            "generated_at": previous.get("generated_at"),
        }
    return out


def _baseline_from_explicit(baseline: Mapping[str, Any] | None) -> dict[str, dict]:
    """Normalise a caller-supplied baseline: ``{name: float}`` or ``{name: {...}}``."""
    if not isinstance(baseline, Mapping):
        return {}
    out: dict[str, dict] = {}
    for name, value in baseline.items():
        if isinstance(value, Mapping):
            expectancy = value.get("expectancy")
            samples = value.get("n_trades", value.get("samples"))
        else:
            expectancy, samples = value, None
        if not _is_num(expectancy):
            continue
        out[str(name)] = {
            "expectancy": float(expectancy),
            "n_trades": samples if _is_num(samples) else None,
            "generated_at": None,
        }
    return out


# ── measurement ──────────────────────────────────────────────────────────


def _window_of(rows: Sequence[Mapping[str, Any]], window_days: int) -> dict:
    stamps = [ts for ts in (_parse_ts(r.get("close_time")) for r in rows) if ts]
    return {
        "days": int(window_days),
        "start": _iso(min(stamps)) if stamps else None,
        "end": _iso(max(stamps)) if stamps else None,
    }


def _state_for(card: Mapping[str, Any], required: int) -> str:
    if int(card.get("n_trades") or 0) < required:
        return STATE_INSUFFICIENT
    if card.get("verdict") == "INSUFFICIENT_DATA":
        return STATE_INSUFFICIENT
    return STATE_OK


def _regime_entries(rows: Sequence[Mapping[str, Any]], required: int) -> dict:
    buckets: dict[str, list[Mapping[str, Any]]] = {}
    for row in rows:
        buckets.setdefault(_regime_of(row), []).append(row)
    out: dict[str, dict] = {}
    for regime, bucket in sorted(buckets.items()):
        card = compute_scorecard(regime, list(bucket))
        out[regime] = {
            "regime": regime,
            "state": _state_for(card, required),
            "n_trades": int(card.get("n_trades") or 0),
            "expectancy": card.get("expectancy"),
            "win_rate": card.get("win_rate"),
            "profit_factor": card.get("profit_factor"),
            "sharpe": card.get("sharpe"),
            "verdict": card.get("verdict"),
        }
    return out


def _strategy_entry(
    name: str,
    rows: Sequence[Mapping[str, Any]],
    *,
    window_days: int,
    required: int,
    baseline: Mapping[str, Any] | None,
    margin: float,
) -> dict:
    card = compute_scorecard(name, list(rows))
    n_trades = int(card.get("n_trades") or 0)
    metrics = {key: card.get(key) for key in _METRIC_KEYS}
    metrics["verdict"] = card.get("verdict")
    drift = detect_drift(
        card.get("expectancy"),
        n_trades,
        (baseline or {}).get("expectancy"),
        (baseline or {}).get("n_trades"),
        margin=margin,
        required_samples=required,
    )
    return {
        "strategy": name,
        "state": _state_for(card, required),
        "n_trades": n_trades,
        "window": _window_of(rows, window_days),
        "metrics": metrics,
        "attribution": {
            "attributable": card.get("attributable"),
            "reason": card.get("attribution_reason"),
            "default_magic_rows": card.get("default_magic_rows"),
        },
        "regimes": _regime_entries(rows, required),
        "drift": drift,
    }


def evaluate(
    trades: Iterable[Mapping[str, Any]],
    *,
    now: datetime | None = None,
    window_days: int = DEFAULT_WINDOW_DAYS,
    min_samples: int = DEFAULT_MIN_SAMPLES,
    drift_margin: float = DEFAULT_DRIFT_MARGIN,
    baseline: Mapping[str, Any] | None = None,
    previous: Mapping[str, Any] | None = None,
    baseline_source: str | None = None,
    journal_db: str | None = None,
    journal_total_trades: int | None = None,
) -> dict:
    """Measure ``trades`` and return one self-evaluation record (no I/O).

    ``previous`` is a prior record (as returned by :func:`record`); its
    per-strategy expectancy becomes the baseline. ``baseline`` overrides it.
    """
    _validate_args(window_days, min_samples, drift_margin)
    moment = now or datetime.now(timezone.utc)
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=timezone.utc)
    moment = moment.astimezone(timezone.utc)
    cutoff = moment - timedelta(days=window_days)
    required = required_samples_for(min_samples)

    if baseline is not None:
        baselines, source = _baseline_from_explicit(baseline), "explicit"
    elif previous is not None:
        baselines, source = _baseline_from_previous(previous), "state_file"
    else:
        baselines, source = {}, "none"
    if baseline_source is not None:
        source = baseline_source

    rows_received = 0
    skipped_unmeasured = 0
    skipped_unstamped = 0
    skipped_out_of_window = 0
    binned: dict[str, list[Mapping[str, Any]]] = {}
    used: list[Mapping[str, Any]] = []

    for row in trades:
        rows_received += 1
        if not isinstance(row, Mapping):
            skipped_unmeasured += 1
            continue
        if _pnl_of(row) is None:
            skipped_unmeasured += 1
            continue
        stamp = _parse_ts(row.get("close_time"))
        if stamp is None:
            skipped_unstamped += 1
            continue
        if stamp < cutoff:
            skipped_out_of_window += 1
            continue
        name = str(row.get("strategy") or "").strip() or "unknown"
        binned.setdefault(name, []).append(row)
        used.append(row)

    strategies: dict[str, dict] = {}
    for name in sorted(binned):
        strategies[name] = _strategy_entry(
            name,
            binned[name],
            window_days=window_days,
            required=required,
            baseline=baselines.get(name),
            margin=drift_margin,
        )

    flagged: list[str] = []
    blocked: list[dict] = []
    insufficient: list[str] = []
    proposals: list[dict] = []

    for name, entry in strategies.items():
        drift = entry["drift"]
        attribution = entry["attribution"]
        actionable = attribution.get("attributable") is True
        if entry["state"] == STATE_INSUFFICIENT:
            insufficient.append(name)
        if drift["flagged"]:
            numbers = {
                "baseline_expectancy": drift["baseline_expectancy"],
                "baseline_samples": drift["baseline_samples"],
                "recent_expectancy": drift["recent_expectancy"],
                "recent_samples": drift["recent_samples"],
                "drop": drift["drop"],
                "margin": drift["margin"],
            }
            if actionable:
                flagged.append(name)
                proposals.append(
                    {
                        "strategy": name,
                        "action": "review_decay",
                        "kind": "expectancy_decay",
                        "reason": drift["reason"],
                        "evidence": numbers,
                    }
                )
            else:
                blocked.append(
                    {
                        "strategy": name,
                        "action": "review_decay",
                        "reason": (
                            "expectancy decline measured, but the rows cannot be "
                            "attributed to this strategy: "
                            f"{attribution.get('reason')}"
                        ),
                        "evidence": numbers,
                    }
                )
        if entry["metrics"].get("verdict") in _NEGATIVE_VERDICTS:
            numbers = {
                "expectancy": entry["metrics"].get("expectancy"),
                "n_trades": entry["n_trades"],
                "win_rate": entry["metrics"].get("win_rate"),
                "profit_factor": entry["metrics"].get("profit_factor"),
            }
            if actionable:
                proposals.append(
                    {
                        "strategy": name,
                        "action": "demote",
                        "kind": "negative_edge",
                        "reason": (
                            f"expectancy {numbers['expectancy']} over "
                            f"{numbers['n_trades']} closed trades is negative"
                        ),
                        "evidence": numbers,
                    }
                )
            else:
                blocked.append(
                    {
                        "strategy": name,
                        "action": "demote",
                        "reason": (
                            "negative edge measured, but the rows cannot be "
                            "attributed to this strategy: "
                            f"{attribution.get('reason')}"
                        ),
                        "evidence": numbers,
                    }
                )

    if not strategies:
        state = STATE_INSUFFICIENT
        reason = (
            f"no closed trades with a measured PnL and a timestamp in the last "
            f"{window_days} days ({rows_received} rows received)"
        )
    elif insufficient:
        state = STATE_INSUFFICIENT
        reason = (
            f"{len(insufficient)} of {len(strategies)} strategies below "
            f"{required} samples: {sorted(insufficient)}"
        )
    elif blocked:
        state = STATE_BLOCKED
        reason = (
            f"{len(blocked)} finding(s) suppressed because the rows are "
            "unattributable; the book is not measurable by strategy"
        )
    else:
        state = STATE_OK
        reason = f"every strategy measured with at least {required} samples"

    return {
        "schema_version": SCHEMA_VERSION,
        "generated_at": _iso(moment),
        "window_days": int(window_days),
        "min_samples": int(min_samples),
        "required_samples": required,
        "drift_margin": float(drift_margin),
        "baseline_source": source,
        "state": state,
        "reason": reason,
        "window": _window_of(used, window_days),
        "inputs": {
            "rows_received": rows_received,
            "rows_used": len(used),
            "rows_skipped_unmeasured": skipped_unmeasured,
            "rows_skipped_unstamped": skipped_unstamped,
            "rows_skipped_out_of_window": skipped_out_of_window,
            "journal_db": journal_db,
            "journal_total_trades": journal_total_trades,
        },
        "strategies": strategies,
        "flagged": flagged,
        "blocked": blocked,
        "insufficient": insufficient,
        "proposals": proposals,
    }


# ── persistence ──────────────────────────────────────────────────────────

_TOP_KEYS = (
    "schema_version",
    "generated_at",
    "window_days",
    "min_samples",
    "required_samples",
    "drift_margin",
    "baseline_source",
    "state",
    "reason",
    "window",
    "inputs",
    "strategies",
    "flagged",
    "blocked",
    "insufficient",
    "proposals",
)
_STRATEGY_KEYS = (
    "strategy",
    "state",
    "n_trades",
    "window",
    "metrics",
    "attribution",
    "regimes",
    "drift",
)
_INPUT_KEYS = (
    "rows_received",
    "rows_used",
    "rows_skipped_unmeasured",
    "rows_skipped_unstamped",
    "rows_skipped_out_of_window",
    "journal_db",
    "journal_total_trades",
)


def _schema_problems(payload: Any) -> list[str]:
    """Every reason ``payload`` is not a record this module wrote.

    Collected rather than short-circuited so one corrupt file reports all of
    its damage instead of one line per run.
    """
    problems: list[str] = []
    if not isinstance(payload, Mapping):
        return [f"top level must be an object, got {type(payload).__name__}"]
    missing = [key for key in _TOP_KEYS if key not in payload]
    if missing:
        problems.append(f"missing keys {missing}")
        return problems
    if payload["schema_version"] != SCHEMA_VERSION:
        problems.append(
            f"schema_version {payload['schema_version']!r} != {SCHEMA_VERSION}"
        )
    if _parse_ts(payload["generated_at"]) is None:
        problems.append(f"generated_at is not a timestamp: {payload['generated_at']!r}")
    if not isinstance(payload["window_days"], int) or payload["window_days"] <= 0:
        problems.append(f"window_days must be a positive int: {payload['window_days']!r}")
    if not isinstance(payload["min_samples"], int) or payload["min_samples"] <= 0:
        problems.append(f"min_samples must be a positive int: {payload['min_samples']!r}")
    if not isinstance(payload["required_samples"], int) or payload["required_samples"] <= 0:
        problems.append(
            f"required_samples must be a positive int: {payload['required_samples']!r}"
        )
    if not _is_num(payload["drift_margin"]) or payload["drift_margin"] < 0:
        problems.append(f"drift_margin must be non-negative: {payload['drift_margin']!r}")
    if not isinstance(payload["baseline_source"], str) or not payload["baseline_source"]:
        problems.append(f"baseline_source must be a non-empty string: {payload['baseline_source']!r}")
    if payload["state"] not in _STATES:
        problems.append(f"state {payload['state']!r} not in {sorted(_STATES)}")
    if not isinstance(payload["reason"], str):
        problems.append("reason must be a string")
    for key, expected in (("flagged", str), ("insufficient", str)):
        seq = payload[key]
        if not isinstance(seq, list) or not all(isinstance(v, expected) for v in seq):
            problems.append(f"{key} must be a list of {expected.__name__}")
    for key in ("blocked", "proposals"):
        seq = payload[key]
        if not isinstance(seq, list) or not all(isinstance(v, Mapping) for v in seq):
            problems.append(f"{key} must be a list of objects")
    window = payload["window"]
    if not isinstance(window, Mapping):
        problems.append("window must be an object")
    else:
        for key in ("days", "start", "end"):
            if key not in window:
                problems.append(f"window missing {key!r}")
        if window.get("start") is not None and _parse_ts(window.get("start")) is None:
            problems.append(f"window.start is not a timestamp: {window.get('start')!r}")
        if window.get("end") is not None and _parse_ts(window.get("end")) is None:
            problems.append(f"window.end is not a timestamp: {window.get('end')!r}")

    inputs = payload["inputs"]
    if not isinstance(inputs, Mapping):
        problems.append("inputs must be an object")
    else:
        missing_inputs = [key for key in _INPUT_KEYS if key not in inputs]
        if missing_inputs:
            problems.append(f"inputs missing keys {missing_inputs}")
        for key in _INPUT_KEYS[:5]:
            if key in inputs and (not isinstance(inputs[key], int) or isinstance(inputs[key], bool)):
                problems.append(f"inputs.{key} must be an int: {inputs[key]!r}")
        if inputs.get("journal_total_trades") is not None and not isinstance(
            inputs.get("journal_total_trades"), int
        ):
            problems.append("inputs.journal_total_trades must be int or null")

    strategies = payload["strategies"]
    if not isinstance(strategies, Mapping):
        problems.append("strategies must be an object")
        return problems
    for name, entry in strategies.items():
        where = f"strategies[{name!r}]"
        if not isinstance(entry, Mapping):
            problems.append(f"{where} must be an object")
            continue
        missing_entry = [key for key in _STRATEGY_KEYS if key not in entry]
        if missing_entry:
            problems.append(f"{where} missing keys {missing_entry}")
            continue
        if entry["state"] not in _STATES:
            problems.append(f"{where}.state {entry['state']!r} not in {sorted(_STATES)}")
        if not isinstance(entry["n_trades"], int) or isinstance(entry["n_trades"], bool):
            problems.append(f"{where}.n_trades must be an int")
        metrics = entry["metrics"]
        if not isinstance(metrics, Mapping):
            problems.append(f"{where}.metrics must be an object")
        else:
            for key in _METRIC_KEYS:
                if key not in metrics:
                    problems.append(f"{where}.metrics missing {key!r}")
                elif metrics[key] is not None and not _is_num(metrics[key]):
                    problems.append(f"{where}.metrics.{key} must be a number or null")
            if not isinstance(metrics.get("verdict"), str):
                problems.append(f"{where}.metrics.verdict must be a string")
        drift = entry["drift"]
        if not isinstance(drift, Mapping):
            problems.append(f"{where}.drift must be an object")
        else:
            if drift.get("status") not in _DRIFT_STATUSES:
                problems.append(
                    f"{where}.drift.status {drift.get('status')!r} not in "
                    f"{sorted(_DRIFT_STATUSES)}"
                )
            if not isinstance(drift.get("flagged"), bool):
                problems.append(f"{where}.drift.flagged must be a bool")
            for key in ("recent_expectancy", "baseline_expectancy", "drop"):
                if drift.get(key) is not None and not _is_num(drift.get(key)):
                    problems.append(f"{where}.drift.{key} must be a number or null")
            for key in ("recent_samples", "baseline_samples"):
                value = drift.get(key)
                if value is not None and not isinstance(value, int):
                    problems.append(f"{where}.drift.{key} must be an int or null")
            if not _is_num(drift.get("margin")):
                problems.append(f"{where}.drift.margin must be a number")
        regimes = entry["regimes"]
        if not isinstance(regimes, Mapping):
            problems.append(f"{where}.regimes must be an object")
        else:
            for regime, bucket in regimes.items():
                if not isinstance(bucket, Mapping):
                    problems.append(f"{where}.regimes[{regime!r}] must be an object")
                    continue
                if bucket.get("state") not in _STATES:
                    problems.append(
                        f"{where}.regimes[{regime!r}].state {bucket.get('state')!r} "
                        "is not a known state"
                    )
                if not isinstance(bucket.get("n_trades"), int):
                    problems.append(f"{where}.regimes[{regime!r}].n_trades must be an int")
        attribution = entry["attribution"]
        if not isinstance(attribution, Mapping):
            problems.append(f"{where}.attribution must be an object")
    return problems


def read_state(
    path: str | Path = DEFAULT_STATE_PATH, *, missing_ok: bool = False
) -> dict | None:
    """Load a state file, fully validated.

    A corrupt or off-schema file raises :class:`SelfEvalError`; it is never
    replaced by a default record. ``missing_ok`` distinguishes "this is the
    first run" from "the state cannot be trusted" -- only the caller that
    intends to write a new record may pass it.
    """
    target = Path(path)
    try:
        raw = target.read_text(encoding="utf-8")
    except FileNotFoundError:
        if missing_ok:
            return None
        raise SelfEvalError(f"self-eval state file missing: {target}") from None
    except OSError as exc:
        raise SelfEvalError(f"self-eval state file unreadable: {target}: {exc}") from exc
    try:
        payload = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise SelfEvalError(
            f"self-eval state file is not valid JSON: {target}: {exc}"
        ) from exc
    problems = _schema_problems(payload)
    if problems:
        raise SelfEvalError(
            f"self-eval state file does not match schema v{SCHEMA_VERSION}: "
            f"{target}: {len(problems)} problem(s): " + "; ".join(problems)
        )
    return payload


def record(
    trades: Iterable[Mapping[str, Any]] | None = None,
    *,
    path: str | Path | None = DEFAULT_STATE_PATH,
    journal_db: str | Path | None = None,
    now: datetime | None = None,
    window_days: int = DEFAULT_WINDOW_DAYS,
    min_samples: int = DEFAULT_MIN_SAMPLES,
    drift_margin: float = DEFAULT_DRIFT_MARGIN,
    baseline: Mapping[str, Any] | None = None,
) -> dict:
    """Measure the book, compare with the previous record, persist atomically.

    ``trades=None`` reads the closed-trade journal the same way the scorecard
    does. ``path=None`` returns the record without writing it. A previous
    record at ``path`` supplies the baselines; a corrupt one raises rather than
    being ignored, because ignoring it would silently reset every baseline to
    "none" and every strategy to unflagged.
    """
    target = Path(path) if path is not None else None
    previous = None
    if baseline is None and target is not None:
        previous = read_state(target, missing_ok=True)

    if trades is None:
        from quant_nanggroe.engine.journal_sync import JOURNAL_DB

        db = Path(journal_db) if journal_db is not None else JOURNAL_DB
        rows = _read_trades(db)
        total = _journal_total_trades(db)
        journal_label = str(db)
    else:
        rows = list(trades)
        total = None
        journal_label = str(journal_db) if journal_db is not None else None

    payload = evaluate(
        rows,
        now=now,
        window_days=window_days,
        min_samples=min_samples,
        drift_margin=drift_margin,
        baseline=baseline,
        previous=previous,
        journal_db=journal_label,
        journal_total_trades=total,
    )

    if payload["flagged"]:
        logger.warning(
            "self-eval: expectancy decay flagged for %s (margin %s)",
            payload["flagged"],
            payload["drift_margin"],
        )
    if target is not None:
        target.parent.mkdir(parents=True, exist_ok=True)
        _atomic_write_json(target, payload)
        logger.info(
            "self-eval record written to %s (state=%s, strategies=%d)",
            target,
            payload["state"],
            len(payload["strategies"]),
        )
    return payload


# ── observability ────────────────────────────────────────────────────────


def is_stale(
    state: Mapping[str, Any],
    *,
    now: datetime | None = None,
    max_age_hours: float = DEFAULT_MAX_AGE_HOURS,
) -> bool:
    """True when the record is older than ``max_age_hours``.

    A week-old "everything measured" record is not evidence about today, so
    staleness travels with the payload instead of being inferred by readers.
    """
    if not _is_num(max_age_hours) or max_age_hours < 0:
        raise ValueError(f"max_age_hours must be non-negative, got {max_age_hours!r}")
    generated = _parse_ts(state.get("generated_at")) if isinstance(state, Mapping) else None
    if generated is None:
        # No usable timestamp is not "fresh"; it is unmeasurable.
        return True
    moment = now or datetime.now(timezone.utc)
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=timezone.utc)
    return (moment.astimezone(timezone.utc) - generated) > timedelta(hours=max_age_hours)


def unavailable_payload(reason: str, *, error: str = "SelfEvalError") -> dict:
    """The contract response when there is no trustworthy record to serve.

    One key list, used by :func:`api_payload`'s failure path and by any HTTP
    handler that needs a last-resort body. ``state`` is never ``ok`` here and
    ``usable`` is never true: "we could not measure" is an answer about the
    book, not a backend failure, and it must not be rendered as health.
    """
    return {
        "state": STATE_INSUFFICIENT,
        "usable": False,
        "stale": None,
        "reason": reason,
        "error": error,
        "generated_at": None,
        "window_days": None,
        "min_samples": None,
        "required_samples": None,
        "flagged": [],
        "blocked": [],
        "insufficient": [],
        "proposals": [],
        "strategies": {},
    }


def api_payload(
    path: str | Path = DEFAULT_STATE_PATH,
    *,
    now: datetime | None = None,
    max_age_hours: float = DEFAULT_MAX_AGE_HOURS,
) -> dict:
    """The read-only shape an operator surface serves -- never ``ok`` by default.

    When the state file is missing, unreadable or corrupt the payload still
    returns, with ``state: "insufficient_data"``, ``usable: False`` and the
    error detail. A dashboard may render that; it may not render it as health.
    Total function: no input makes it raise, because its callers serve it.
    """
    try:
        state = read_state(path)
    except Exception as exc:  # SelfEvalError, plus anything a broken path raises
        return unavailable_payload(str(exc), error=type(exc).__name__)
    if state is None:
        # read_state without missing_ok raises rather than returning None; this
        # branch exists so the payload can never be built from a missing record.
        return unavailable_payload(f"self-eval state file missing: {path}")
    stale = is_stale(state, now=now, max_age_hours=max_age_hours)
    return {
        "state": state["state"],
        "usable": state["state"] == STATE_OK and not stale,
        "stale": stale,
        "reason": state["reason"],
        "error": None,
        "generated_at": state["generated_at"],
        "window_days": state["window_days"],
        "min_samples": state["min_samples"],
        "required_samples": state["required_samples"],
        "flagged": list(state["flagged"]),
        "blocked": list(state["blocked"]),
        "insufficient": list(state["insufficient"]),
        "proposals": list(state["proposals"]),
        "strategies": state["strategies"],
    }
