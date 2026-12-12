"""Self-Improvement Orchestrator — the weekly KEEP / TUNE / KILL / ARCHIVE gate.

This module is the thing the other pieces were waiting for. All of its
primitives already existed and are individually tested:

  * ``strategy_scorecard``  — real per-strategy metrics + a verdict
  * ``StrategyEvolver``     — mutate, then re-validate by walk-forward (+DSR)
  * ``StrategyLifecycleManager`` — ACTIVE / HIBERNATING / KILLED
  * ``WalkForwardAnalyzer`` — anchored / rolling / CPCV folds

What did not exist is the thing that decides WHAT TO DO with those verdicts.
Every part was reachable; the decision was not. A positive verdict reactivated a
strategy, a negative one killed it, and nothing in between ever fired — so a
strategy that was merely drifting was killed outright rather than tuned, and
nothing was ever retired with a record.

The loop this implements, per strategy, per weekly review:

    measured? ──no──▶ INSUFFICIENT_DATA   (leave it alone; not evidence)
        │
       yes
        │
    PROVEN_GOOD ──▶ KEEP      (already ACTIVE; record the evidence)
        │
   MARGINAL_POSITIVE or NEUTRAL
        │                    a tune that did not beat the baseline
        ├─▶ TUNE ──▶ walk-forward-validated mutation
        │        │
        │     beats baseline ──▶ KEEP (promote, back to ACTIVE)
        │        │
        │     no improvement ──▶ KILL (KILLED, tunable again next cycle)
        │
    NEGATIVE_EDGE
        │
        └─▶ KILL ──▶ if already tuned-and-failed ──▶ ARCHIVE (terminal)

Two rules this module refuses to break:

1. **A promotion is never inferred from the same sample that justified it.**
   Tuning is accepted only on an out-of-sample walk-forward result from
   ``StrategyEvolver``, which already fails closed when the backtest cannot run.
   The live scorecard reading is evidence ABOUT the current parameters; it is
   never evidence that a NEW set of parameters is better.

2. **Absence of data is not a verdict.** A strategy with no trades stays
   INSUFFICIENT_DATA and is neither killed nor tuned. Killing on zero trades is
   how a good strategy gets deleted during a quiet week.
"""


import json
import logging
import os
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Optional

logger = logging.getLogger(__name__)

# ── Decision log path ───────────────────────────────────────────────────────
DEFAULT_DECISION_LOG_PATH = Path(__file__).resolve().parents[3] / "data" / "self_improvement_decisions.jsonl"
# Tune-attempt counts are the retirement clock: losing them on restart makes
# ARCHIVE unreachable, so the default must not depend on the process cwd.
DEFAULT_STATE_PATH = Path(__file__).resolve().parents[3] / "data" / "self_improvement_state.json"
# The weekly gate's clock must survive a process restart. Keeping it on the
# pipeline object alone re-arms the gate on every restart, so a daemon that
# restarts daily never reaches its review window. This file is the durable
# clock; the state file above remains the tune-attempt ledger.
DEFAULT_CADENCE_PATH = Path(__file__).resolve().parents[3] / "data" / "self_improvement_cadence.json"


def load_cadence_epoch(path: str | Path | None = None) -> float:
    """Return the last completed review epoch, or 0.0 when never reviewed.

    Unreadable or malformed cadence state is treated as "never reviewed" and
    logged. That errs toward running the review, which is safe: the review
    itself still fails closed on missing evidence.
    """
    file_path = Path(path) if path is not None else DEFAULT_CADENCE_PATH
    if not file_path.exists():
        return 0.0
    try:
        data = json.loads(file_path.read_text(encoding="utf-8"))
        value = float(data.get("last_review_epoch", 0.0))
        return value if value > 0 else 0.0
    except Exception as exc:
        logger.warning("self_improvement_cadence_unreadable: %s", exc)
        return 0.0


def persist_cadence_epoch(epoch: float, path: str | Path | None = None) -> None:
    """Durably record a completed review epoch.

    Fail-open on I/O: losing the clock costs at most an extra review, while
    raising here would turn a completed review into a pipeline crash.
    """
    file_path = Path(path) if path is not None else DEFAULT_CADENCE_PATH
    try:
        file_path.parent.mkdir(parents=True, exist_ok=True)
        tmp = file_path.with_suffix(".tmp")
        tmp.write_text(
            json.dumps({"last_review_epoch": float(epoch), "updated": time.time()}, indent=2),
            encoding="utf-8",
        )
        os.replace(tmp, file_path)
    except Exception as exc:
        logger.warning("self_improvement_cadence_unwritable: %s", exc)


def _atomic_append_jsonl(path: Path, record: dict) -> None:
    """Append one JSON line atomically and durably.

    The decision log is append-only history. Rewriting it on every record is
    both O(N^2) and a corruption window: a crash between read and replace can
    lose earlier decisions. One O_APPEND write keeps prior lines untouched; an
    fsync makes the new record durable before the caller reports success.

    Raises on any write failure (fail-closed): the caller must not silently
    swallow the exception, because a missing decision log entry is a gap in
    the audit trail that cannot be reconstructed.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = (json.dumps(record, default=str) + "\n").encode("utf-8")
    fd = os.open(path, os.O_APPEND | os.O_CREAT | os.O_WRONLY, 0o644)
    try:
        os.write(fd, payload)
        os.fsync(fd)
    finally:
        os.close(fd)


def read_decisions(path: str | Path | None, limit: int = 7) -> list[dict]:
    """Return the most recent decision records, newest last.

    Malformed lines are skipped rather than allowed to break the read-only
    status endpoint; a corrupt line is a gap in the audit trail, not a reason
    to hide the valid records around it.
    """
    if path is None or limit <= 0:
        return []
    file_path = Path(path)
    if not file_path.exists():
        return []
    records: list[dict] = []
    try:
        for line in file_path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                value = json.loads(line)
            except json.JSONDecodeError:
                continue
            if isinstance(value, dict):
                records.append(value)
    except OSError as exc:
        logger.warning("self_improvement_decisions_unreadable: %s", exc)
        return []
    return records[-limit:]


def log_decision(
    path: str | Path | None = None,
    *,
    strategy: str,
    decision: str,
    verdict: str,
    reason: str,
    n_trades: int,
    expectancy: float | None,
    tune_attempts: int,
    timestamp: float | None = None,
    baseline_metric: float | None = None,
    mutated_metric: float | None = None,
    promoted: bool | None = None,
) -> None:
    """Append one decision record to the JSONL log.

    This function is fail-closed: any I/O error propagates to the caller.
    The caller (SelfImprovementOrchestrator) does NOT catch it — a review
    that cannot record its decisions is a review that did not happen.
    """
    if path is None:
        return
    record = {
        "timestamp": timestamp or time.time(),
        "strategy": strategy,
        "decision": decision,
        "verdict": verdict,
        "reason": reason,
        "n_trades": n_trades,
        "expectancy": expectancy,
        "tune_attempts": tune_attempts,
    }
    if baseline_metric is not None:
        record["baseline_metric"] = baseline_metric
    if mutated_metric is not None:
        record["mutated_metric"] = mutated_metric
    if promoted is not None:
        record["promoted"] = promoted
    _atomic_append_jsonl(Path(path), record)


# ── The lifecycle decisions this gate can make ───────────────────────────────
KEEP = "KEEP"
TUNE = "TUNE"
KILL = "KILL"
ARCHIVE = "ARCHIVE"
INSUFFICIENT_DATA = "INSUFFICIENT_DATA"

# Verdict → decision. PROVEN_GOOD needs no work; it is already earning.
_VERDICT_TO_DECISION = {
    "PROVEN_GOOD": KEEP,
    "MARGINAL_POSITIVE": TUNE,
    "NEUTRAL": TUNE,
    "NEGATIVE_EDGE": KILL,
    "INSUFFICIENT_DATA": INSUFFICIENT_DATA,
}

# How many failed tunes before a strategy is retired rather than retried.
# One bad week is noise. A strategy that has been re-tuned and still fails is
# not drifting, it is wrong, and retrying it forever hides that from the owner.
DEFAULT_MAX_TUNE_ATTEMPTS = 2


@dataclass
class StrategyDecision:
    """What the weekly gate decided about one strategy, and why.

    ``tune_attempts`` counts FAILED tuning cycles. It is the counter that
    separates "drifting, worth re-fitting" from "wrong, retire it" — it must
    survive across runs, so it is carried in the persisted state rather than
    recomputed from a single review.
    """

    strategy: str
    decision: str
    reason: str
    verdict: str = ""
    n_trades: int = 0
    expectancy: Optional[float] = None
    tune_attempts: int = 0
    promoted: bool = False
    baseline_metric: Optional[float] = None
    mutated_metric: Optional[float] = None
    timestamp: float = 0.0

    def to_dict(self) -> dict[str, Any]:
        return {
            "strategy": self.strategy,
            "decision": self.decision,
            "reason": self.reason,
            "verdict": self.verdict,
            "n_trades": self.n_trades,
            "expectancy": self.expectancy,
            "tune_attempts": self.tune_attempts,
            "promoted": self.promoted,
            "baseline_metric": self.baseline_metric,
            "mutated_metric": self.mutated_metric,
            "timestamp": self.timestamp,
        }


@dataclass
class ReviewResult:
    """The outcome of one weekly review across the whole population."""

    reviewed: list[StrategyDecision] = field(default_factory=list)
    kept: list[str] = field(default_factory=list)
    tuned: list[str] = field(default_factory=list)
    killed: list[str] = field(default_factory=list)
    archived: list[str] = field(default_factory=list)
    skipped: list[str] = field(default_factory=list)

    @property
    def counts(self) -> dict[str, int]:
        return {
            "reviewed": len(self.reviewed),
            "kept": len(self.kept),
            "tuned": len(self.tuned),
            "killed": len(self.killed),
            "archived": len(self.archived),
            "skipped": len(self.skipped),
        }

    def to_dict(self) -> dict[str, Any]:
        return {
            **self.counts,
            "decisions": [d.to_dict() for d in self.reviewed],
            "kept": self.kept,
            "tuned": self.tuned,
            "killed": self.killed,
            "archived": self.archived,
            "skipped": self.skipped,
        }


class SelfImprovementOrchestrator:
    """Runs the weekly review and applies the decision it reaches.

    Every collaborator is injectable so the gate can be driven against real
    measurements in production and against fixed fixtures in tests. None of them
    has a default that fabricates data: a missing collaborator is a refusal, not
    a silent skip.

    Usage:
        orch = SelfImprovementOrchestrator(scorecard_fn=compute_all_strategies)
        result = orch.run_review()
        result.counts  # {'kept': 12, 'tuned': 3, 'killed': 2, ...}
    """

    def __init__(
        self,
        scorecard_fn: Optional[Any] = None,
        lifecycle: Optional[Any] = None,
        evolver: Optional[Any] = None,
        max_tune_attempts: int = DEFAULT_MAX_TUNE_ATTEMPTS,
        state_path: Optional[str] = None,
        param_getter: Optional[Any] = None,
        param_applier: Optional[Any] = None,
        decision_log_path: Optional[str] = None,
    ):
        self._scorecard_fn = scorecard_fn
        self._lifecycle = lifecycle
        self._evolver = evolver
        self._max_tune_attempts = max_tune_attempts
        self._param_getter = param_getter
        self._param_applier = param_applier
        self._state_path = (
            Path(state_path) if state_path else DEFAULT_STATE_PATH
        )
        self._decision_log_path = (
            Path(decision_log_path) if decision_log_path is not None else None
        )
        self._tune_attempts: dict[str, int] = {}
        self._load_state()

    # ── Persistence ──────────────────────────────────────────────────────
    # Only the TUNE ATTEMPT COUNT is persisted. That counter is the whole
    # reason ARCHIVE exists, so losing it on restart would mean a strategy is
    # retried from zero every week and could never reach retirement.

    def _load_state(self) -> None:
        if not self._state_path.exists():
            return
        try:
            data = json.loads(self._state_path.read_text(encoding="utf-8"))
            raw = data.get("tune_attempts", {})
            if isinstance(raw, dict):
                self._tune_attempts = {
                    k: int(v) for k, v in raw.items() if str(v).lstrip("-").isdigit()
                }
        except Exception as exc:
            logger.warning("self_improvement_state_unreadable: %s", exc)

    def _persist_state(self) -> None:
        try:
            self._state_path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self._state_path.with_suffix(".tmp")
            tmp.write_text(
                json.dumps(
                    {
                        "tune_attempts": self._tune_attempts,
                        "max_tune_attempts": self._max_tune_attempts,
                        "updated": time.time(),
                    },
                    indent=2,
                ),
                encoding="utf-8",
            )
            tmp.replace(self._state_path)
        except Exception as exc:
            logger.warning("self_improvement_state_unwritable: %s", exc)

    def attempts_for(self, strategy: str) -> int:
        """Failed tuning cycles recorded for a strategy, across all runs."""
        return self._tune_attempts.get(strategy, 0)

    # ── The weekly gate ──────────────────────────────────────────────────

    def run_review(self) -> ReviewResult:
        """Review every strategy with real evidence and act on the verdicts.

        Returns:
            ReviewResult with one StrategyDecision per strategy that was
            actually measured. Strategies with no trades are reported as
            INSUFFICIENT_DATA and left untouched.
        """
        result = ReviewResult()

        if self._scorecard_fn is None:
            logger.warning("self_improvement: no scorecard source; review is a no-op")
            return result
        if self._lifecycle is None:
            logger.warning("self_improvement: no lifecycle manager; review is a no-op")
            return result

        try:
            scorecards = self._scorecard_fn()
        except Exception as exc:
            logger.warning("self_improvement: scorecard failed: %s", exc)
            return result

        for card in self._normalise(scorecards):
            name = card.get("strategy")
            if not name:
                continue
            decision = self._decide(name, card)
            result.reviewed.append(decision)

            if decision.decision == KEEP:
                result.kept.append(name)
            elif decision.decision == TUNE:
                result.tuned.append(name)
                if decision.promoted:
                    # A successful tune returns the strategy to service; it is
                    # no longer a candidate for retirement.
                    self._tune_attempts.pop(name, None)
            elif decision.decision == KILL:
                result.killed.append(name)
            elif decision.decision == ARCHIVE:
                result.archived.append(name)
            else:
                result.skipped.append(name)

        self._persist_state()
        return result

    def _normalise(self, scorecards: Any) -> list[dict[str, Any]]:
        """Accept the several shapes the scorecard is called with.

        ``compute_all_strategies()`` returns an ENVELOPE whose ``"strategies"``
        key holds the per-strategy cards; ``compute_strategy_scorecard()``
        returns a single card. Collapsing all of them to a list of cards keeps
        the caller of this module from having to know which entry point
        produced the evidence.
        """
        payload = self._unwrap_envelope(scorecards)
        if payload is None:
            return []
        if isinstance(payload, dict):
            # A single card has a "strategy" key; a mapping of name → card
            # does not carry one at the top level.
            if "strategy" in payload:
                return [payload]
            out = []
            for name, card in payload.items():
                if isinstance(card, dict):
                    out.append({**card, "strategy": card.get("strategy") or name})
            return out
        if isinstance(payload, list):
            return [c for c in payload if isinstance(c, dict)]
        return []

    def _decide(self, name: str, card: dict[str, Any]) -> StrategyDecision:
        """Turn one scorecard into a decision, tuning where that is warranted."""
        verdict = str(card.get("verdict") or "INSUFFICIENT_DATA")
        n_trades = int(card.get("n_trades") or 0)
        expectancy = card.get("expectancy")
        attempts = self.attempts_for(name)

        decision_name = _VERDICT_TO_DECISION.get(verdict, INSUFFICIENT_DATA)

        # Evidence that cannot be attributed to this strategy is not evidence
        # ABOUT this strategy. The scorecard reports ``attributable: False``
        # when most rows carry a legacy default magic — it is explicitly saying
        # the per-strategy split cannot be trusted. Acting on it anyway would
        # disable a strategy on trades that may belong to any of the others,
        # and the disable is durable while the misattribution is not repairable.
        #
        # This is not a conservative margin; it is the difference between a
        # measurement and a guess. Live, 95% of rows carried magic 888888 and
        # the split was unusable — a review that acted on it would have killed
        # strategies that never traded.
        if card.get("attributable") is False:
            decision = StrategyDecision(
                strategy=name, decision=INSUFFICIENT_DATA, verdict=verdict,
                reason=(
                    f"Not attributable to this strategy — {verdict} is "
                    f"measured over trades that may belong to others. No action taken."
                ),
                n_trades=n_trades, expectancy=expectancy,
                tune_attempts=attempts, timestamp=time.time(),
            )
            log_decision(
                self._decision_log_path,
                strategy=name, decision=INSUFFICIENT_DATA, verdict=verdict,
                reason=decision.reason, n_trades=n_trades,
                expectancy=expectancy, tune_attempts=attempts,
                timestamp=decision.timestamp,
            )
            return decision

        # No trades is not a verdict. Killing or tuning on an empty sample is
        # how a good strategy gets destroyed during a quiet week.
        if decision_name != INSUFFICIENT_DATA and n_trades == 0:
            decision_name = INSUFFICIENT_DATA
            verdict = "INSUFFICIENT_DATA"

        if decision_name == INSUFFICIENT_DATA:
            decision = StrategyDecision(
                strategy=name, decision=INSUFFICIENT_DATA, verdict=verdict,
                reason=f"Only {n_trades} trades — not enough evidence to act on.",
                n_trades=n_trades, expectancy=expectancy,
                tune_attempts=attempts, timestamp=time.time(),
            )
            log_decision(
                self._decision_log_path,
                strategy=name, decision=INSUFFICIENT_DATA, verdict=verdict,
                reason=decision.reason, n_trades=n_trades,
                expectancy=expectancy, tune_attempts=attempts,
                timestamp=decision.timestamp,
            )
            return decision

        if decision_name == KEEP:
            decision = StrategyDecision(
                strategy=name, decision=KEEP, verdict=verdict,
                reason=f"Positive edge retained (n={n_trades}).",
                n_trades=n_trades, expectancy=expectancy,
                tune_attempts=attempts, timestamp=time.time(),
            )
            log_decision(
                self._decision_log_path,
                strategy=name, decision=KEEP, verdict=verdict,
                reason=decision.reason, n_trades=n_trades,
                expectancy=expectancy, tune_attempts=attempts,
                timestamp=decision.timestamp,
            )
            return decision

        if decision_name == TUNE:
            return self._tune(name, card, verdict, n_trades, expectancy, attempts)

        # NEGATIVE_EDGE. A strategy that has already been re-tuned and still
        # loses is not drifting — it is wrong. Retire it with a record.
        if attempts >= self._max_tune_attempts:
            self._archive(name, card, attempts)
            decision = StrategyDecision(
                strategy=name, decision=ARCHIVE, verdict=verdict,
                reason=(
                    f"Negative edge after {n_trades} trades AND {attempts} failed "
                    f"tune attempt(s) — retired."
                ),
                n_trades=n_trades, expectancy=expectancy,
                tune_attempts=attempts, timestamp=time.time(),
            )
            log_decision(
                self._decision_log_path,
                strategy=name, decision=ARCHIVE, verdict=verdict,
                reason=decision.reason, n_trades=n_trades,
                expectancy=expectancy, tune_attempts=attempts,
                timestamp=decision.timestamp,
            )
            return decision

        self._kill(name, card, verdict, n_trades)
        decision = StrategyDecision(
            strategy=name, decision=KILL, verdict=verdict,
            reason=(
                f"Negative edge over {n_trades} trades — disabled. "
                f"Tune attempt {attempts + 1}/{self._max_tune_attempts} next review."
            ),
            n_trades=n_trades, expectancy=expectancy,
            tune_attempts=attempts, timestamp=time.time(),
        )
        log_decision(
            self._decision_log_path,
            strategy=name, decision=KILL, verdict=verdict,
            reason=decision.reason, n_trades=n_trades,
            expectancy=expectancy, tune_attempts=attempts,
            timestamp=decision.timestamp,
        )
        return decision

    # ── The three actions ────────────────────────────────────────────────

    def _tune(
        self,
        name: str,
        card: dict[str, Any],
        verdict: str,
        n_trades: int,
        expectancy: Any,
        attempts: int,
    ) -> StrategyDecision:
        """Re-fit a drifting strategy, accepting only a walk-forward win.

        The tuning gate is ``StrategyEvolver``, which re-fits per fold and
        requires the mutation to beat the baseline out of sample. If no evolver
        is configured the strategy is NOT tuned — it is reported as such. A
        silent "tuned" with no mutation behind it is the worst outcome: the
        scorecard would show attention paid and the parameters would be
        untouched.
        """
        if self._evolver is None or self._param_getter is None:
            decision = StrategyDecision(
                strategy=name, decision=INSUFFICIENT_DATA, verdict=verdict,
                reason=(
                    "Tuning requires an evolver and a parameter source; "
                    "neither is configured, so the strategy is left unchanged."
                ),
                n_trades=n_trades, expectancy=expectancy,
                tune_attempts=attempts, timestamp=time.time(),
            )
            log_decision(
                self._decision_log_path,
                strategy=name, decision=INSUFFICIENT_DATA, verdict=verdict,
                reason=decision.reason, n_trades=n_trades,
                expectancy=expectancy, tune_attempts=attempts,
                timestamp=decision.timestamp,
            )
            return decision

        try:
            baseline_params = self._param_getter(name)
        except Exception as exc:
            logger.warning("tune: could not read params for %s: %s", name, exc)
            decision = StrategyDecision(
                strategy=name, decision=INSUFFICIENT_DATA, verdict=verdict,
                reason=f"Could not read current parameters: {exc}",
                n_trades=n_trades, expectancy=expectancy,
                tune_attempts=attempts, timestamp=time.time(),
            )
            log_decision(
                self._decision_log_path,
                strategy=name, decision=INSUFFICIENT_DATA, verdict=verdict,
                reason=decision.reason, n_trades=n_trades,
                expectancy=expectancy, tune_attempts=attempts,
                timestamp=decision.timestamp,
            )
            return decision

        if not baseline_params:
            decision = StrategyDecision(
                strategy=name, decision=INSUFFICIENT_DATA, verdict=verdict,
                reason="No current parameters recorded — nothing to tune from.",
                n_trades=n_trades, expectancy=expectancy,
                tune_attempts=attempts, timestamp=time.time(),
            )
            log_decision(
                self._decision_log_path,
                strategy=name, decision=INSUFFICIENT_DATA, verdict=verdict,
                reason=decision.reason, n_trades=n_trades,
                expectancy=expectancy, tune_attempts=attempts,
                timestamp=decision.timestamp,
            )
            return decision

        try:
            mutated_params = self._propose_mutation(name, baseline_params)
        except Exception as exc:
            logger.warning("tune: mutation failed for %s: %s", name, exc)
            decision = StrategyDecision(
                strategy=name, decision=INSUFFICIENT_DATA, verdict=verdict,
                reason=f"Could not propose a mutation: {exc}",
                n_trades=n_trades, expectancy=expectancy,
                tune_attempts=attempts, timestamp=time.time(),
            )
            log_decision(
                self._decision_log_path,
                strategy=name, decision=INSUFFICIENT_DATA, verdict=verdict,
                reason=decision.reason, n_trades=n_trades,
                expectancy=expectancy, tune_attempts=attempts,
                timestamp=decision.timestamp,
            )
            return decision

        try:
            attempt = self._evolver.evaluate(name, baseline_params, mutated_params)
        except Exception as exc:
            logger.warning("tune: evolver failed for %s: %s", name, exc)
            decision = StrategyDecision(
                strategy=name, decision=INSUFFICIENT_DATA, verdict=verdict,
                reason=f"Tuning validation failed: {exc}",
                n_trades=n_trades, expectancy=expectancy,
                tune_attempts=attempts, timestamp=time.time(),
            )
            log_decision(
                self._decision_log_path,
                strategy=name, decision=INSUFFICIENT_DATA, verdict=verdict,
                reason=decision.reason, n_trades=n_trades,
                expectancy=expectancy, tune_attempts=attempts,
                timestamp=decision.timestamp,
            )
            return decision

        accepted = bool(getattr(attempt, "accepted", False))
        baseline_metric = getattr(attempt, "baseline_value", None)
        mutated_metric = getattr(attempt, "mutated_value", None)

        if accepted and self._param_applier is not None:
            try:
                self._param_applier(name, mutated_params)
            except Exception as exc:
                # The mutation was validated but could not be written. That is
                # a failure to apply, not a success: leaving the rejected set in
                # place while reporting a promotion would be a lie.
                logger.error("tune: could not apply params for %s: %s", name, exc)
                # Report the decision AND carry it out. Returning KILL without
                # disabling leaves the strategy in service while the review
                # says it was removed — a status that lies about live exposure.
                self._tune_attempts[name] = attempts + 1
                self._kill(name, card, verdict, n_trades)
                decision = StrategyDecision(
                    strategy=name, decision=KILL, verdict=verdict,
                    reason=(
                        f"Tuning won out of sample but could not be applied: {exc}. "
                        "Disabled rather than claiming a promotion that did not happen."
                    ),
                    n_trades=n_trades, expectancy=expectancy,
                    tune_attempts=attempts + 1,
                    baseline_metric=baseline_metric,
                    mutated_metric=mutated_metric,
                    timestamp=time.time(),
                )
                log_decision(
                    self._decision_log_path,
                    strategy=name, decision=KILL, verdict=verdict,
                    reason=decision.reason, n_trades=n_trades,
                    expectancy=expectancy, tune_attempts=attempts + 1,
                    baseline_metric=baseline_metric,
                    mutated_metric=mutated_metric,
                    timestamp=decision.timestamp,
                )
                return decision
            # Parameters are in place. A strategy that was KILLED by an earlier
            # failed tune must actually return to service now; otherwise the
            # review reports "promoted" while the lifecycle keeps it disabled.
            mark_active = getattr(self._lifecycle, "mark_active", None)
            if callable(mark_active):
                try:
                    mark_active(
                        name,
                        f"Re-fit beat baseline out of sample "
                        f"({baseline_metric:.4f} -> {mutated_metric:.4f})",
                    )
                except Exception as exc:
                    logger.error("tune: could not reactivate %s: %s", name, exc)
            self._tune_attempts.pop(name, None)
            logger.info("SELF-IMPROVE: %s tuned and promoted (%.4f -> %.4f)",
                        name, baseline_metric or 0.0, mutated_metric or 0.0)
            decision = StrategyDecision(
                strategy=name, decision=TUNE, verdict=verdict, promoted=True,
                reason=(
                    f"Re-fit beat baseline out of sample "
                    f"({baseline_metric:.4f} -> {mutated_metric:.4f}); promoted."
                ),
                n_trades=n_trades, expectancy=expectancy, tune_attempts=0,
                baseline_metric=baseline_metric, mutated_metric=mutated_metric,
                timestamp=time.time(),
            )
            log_decision(
                self._decision_log_path,
                strategy=name, decision=TUNE, verdict=verdict,
                reason=decision.reason, n_trades=n_trades,
                expectancy=expectancy, tune_attempts=0,
                baseline_metric=baseline_metric,
                mutated_metric=mutated_metric,
                promoted=True,
                timestamp=decision.timestamp,
            )
            return decision

        # The mutation did not beat the baseline. This is a failed tune, and it
        # counts toward retirement: a strategy that cannot be re-fitted is not
        # going to start working on its own.
        self._tune_attempts[name] = attempts + 1
        # A failed tune is also a failure to keep the strategy in service: it
        # has been shown, out of sample, that re-fitting it does not help. Left
        # ACTIVE it would keep trading the parameters just proven not to work.
        self._kill(name, card, verdict, n_trades)
        logger.info("SELF-IMPROVE: %s tune failed (%d/%d)",
                    name, attempts + 1, self._max_tune_attempts)
        decision = StrategyDecision(
            strategy=name, decision=KILL, verdict=verdict, promoted=False,
            reason=(
                f"Re-fit did not beat baseline out of sample "
                f"({baseline_metric:.4f} vs {mutated_metric:.4f}); disabled. "
                f"Tune attempt {attempts + 1}/{self._max_tune_attempts}."
            ),
            n_trades=n_trades, expectancy=expectancy,
            tune_attempts=attempts + 1,
            baseline_metric=baseline_metric, mutated_metric=mutated_metric,
            timestamp=time.time(),
        )
        log_decision(
            self._decision_log_path,
            strategy=name, decision=KILL, verdict=verdict,
            reason=decision.reason, n_trades=n_trades,
            expectancy=expectancy, tune_attempts=attempts + 1,
            baseline_metric=baseline_metric,
            mutated_metric=mutated_metric,
            promoted=False,
            timestamp=decision.timestamp,
        )
        return decision

    @staticmethod
    def _unwrap_envelope(payload: Any) -> Any:
        """Strip the report envelope ``compute_all_strategies`` returns.

        That entry point answers with ``{"strategies": {...}, "attribution":
        {...}, "portfolio": {...}}`` — the per-strategy cards live one level
        down. Treating the top level as the mapping would iterate
        ``"attribution"`` and ``"portfolio"`` as if they were strategy names,
        producing decisions about dicts that have no ``verdict``. The envelope
        is detected by shape, not by name, so a future rename cannot silently
        reintroduce this.
        """
        if isinstance(payload, dict) and isinstance(payload.get("strategies"), dict):
            return payload["strategies"]
        return payload

    def _propose_mutation(
        self, name: str, baseline_params: dict[str, Any]
    ) -> dict[str, Any]:
        """Produce a candidate parameter set for a strategy.

        Delegates to the evolver's mutator when one is exposed, so the tuning
        gate owns mutation generation as well as validation. With neither, this
        is an explicit refusal — see ``_tune``.
        """
        mutate = getattr(self._evolver, "propose_mutation", None)
        if mutate is None:
            mutate = getattr(self._evolver, "mutate", None)
        if mutate is None:
            raise RuntimeError(
                f"No mutator available for {name}; refusing to report a tune "
                "that never changed a parameter."
            )
        mutated = mutate(name, baseline_params)
        if not mutated:
            raise RuntimeError(f"Mutator returned nothing for {name}")
        return mutated

    def _kill(self, name: str, card: dict[str, Any], verdict: str, n_trades: int) -> None:
        """Disable a strategy that is losing, keeping it tunable next cycle.

        The card's ``attributable`` flag is passed straight through to the
        lifecycle manager, which refuses the kill when the evidence cannot be
        attributed to this strategy. Passing it explicitly here means the
        refusal happens even if a future caller of this module adds its own
        decision path — the manager is the single chokepoint, not the
        orchestrator.
        """
        attributable = card.get("attributable") is not False
        try:
            self._lifecycle.mark_killed(
                name, f"Weekly scorecard: {verdict} (n={n_trades})",
                attributable=attributable,
            )
        except Exception as exc:
            logger.error("kill: could not disable %s: %s", name, exc)

    def _archive(self, name: str, card: dict[str, Any], attempts: int) -> None:
        """Retire a strategy that survived tuning and still loses."""
        try:
            archive = getattr(self._lifecycle, "archive", None)
            if archive is None:
                # No archive support: fall back to the kill that IS supported,
                # and say so. Silently doing nothing would report a retirement
                # that never happened.
                logger.warning(
                    "archive: lifecycle has no archive(); %s disabled instead",
                    name,
                )
                self._lifecycle.mark_killed(
                    name, f"Retirement unavailable; disabled after {attempts} failed tunes"
                )
                return
            archive(
                name,
                f"Retired after {attempts} failed tune attempts with negative edge",
            )
            logger.warning("SELF-IMPROVE: %s ARCHIVED (%d failed tunes)", name, attempts)
        except Exception as exc:
            logger.error("archive: could not archive %s: %s", name, exc)


def effective_strategy_params(name: str) -> dict[str, Any]:
    """Numeric parameters a tune can actually change.

    ``Strategy.get_parameters()`` returns only explicitly supplied values, and
    most strategies keep their defaults as constructor attributes (``period``,
    ``lookback``, ``threshold``) read from ``self._parameters.get(key, default)``.
    A baseline taken from ``get_parameters()`` alone is therefore empty for the
    majority of the registry and the TUNE arm refuses with "no current
    parameters". The instance attributes hold the effective defaults, so they
    are merged in.

    Instantiation here is a read of constructor defaults, not an execution
    decision: it bypasses the lifecycle gate deliberately, and persisted evolved
    defaults are layered last so a prior accepted mutation is the baseline.
    """
    from quant_nanggroe.engine.strategies.registry import StrategyRegistry

    strategy_class = StrategyRegistry.get(name)
    if strategy_class is None:
        return {}
    params: dict[str, Any] = {}
    try:
        instance = strategy_class()
    except Exception as exc:  # a constructor that needs data cannot be tuned
        logger.warning("param read: could not instantiate %s: %s", name, exc)
        return dict(StrategyRegistry.get_evolved_params(name))
    try:
        params.update(dict(instance.get_parameters() or {}))
    except Exception:
        pass
    for key, value in vars(instance).items():
        if key.startswith("_") or isinstance(value, bool):
            continue
        if isinstance(value, (int, float)):
            params.setdefault(key, value)
    params.update(StrategyRegistry.get_evolved_params(name))
    return params


def build_orchestrator_from_pipeline(
    pipeline: Any, decision_log_path: Optional[str] = None
) -> Optional[SelfImprovementOrchestrator]:
    """Build an orchestrator wired to a live pipeline's real collaborators.

    Returns None when the pipeline cannot supply the pieces — a caller must not
    receive an orchestrator that would quietly review nothing and report it as
    a clean result.
    """
    if pipeline is None:
        return None

    lifecycle = getattr(pipeline, "_lifecycle", None)
    evolver = getattr(pipeline, "_evolver", None) or getattr(pipeline, "_strategy_evolver", None)
    if lifecycle is None:
        return None

    def _scorecard() -> dict[str, Any]:
        from quant_nanggroe.engine.analytics.strategy_scorecard import (
            compute_all_strategies,
        )
        return compute_all_strategies()

    def _param_getter(name: str) -> dict[str, Any]:
        """Current effective parameters — the baseline a tune must beat.

        Without this the TUNE arm degrades to INSUFFICIENT_DATA on every
        review, so the production gate could never tune anything.
        """
        return effective_strategy_params(name)

    def _param_applier(name: str, params: dict[str, Any]) -> None:
        """Persist a validated mutation.

        ``StrategyEvolver.evaluate`` already writes accepted parameters; this
        repeats the write explicitly so the orchestrator does not depend on
        that side effect, and fails loudly if it cannot persist.
        """
        from quant_nanggroe.engine.strategies.registry import StrategyRegistry

        StrategyRegistry.update_params(name, params, actor="self_improvement_tune")

    return SelfImprovementOrchestrator(
        scorecard_fn=_scorecard,
        lifecycle=lifecycle,
        evolver=evolver,
        param_getter=_param_getter,
        param_applier=_param_applier,
        decision_log_path=decision_log_path,
    )