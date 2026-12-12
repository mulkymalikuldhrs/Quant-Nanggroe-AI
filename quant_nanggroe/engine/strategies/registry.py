from __future__ import annotations

"""Strategy Registry — Auto-discovery and registration of strategies."""

import json
import logging
import os
import tempfile
import threading
from dataclasses import dataclass
from datetime import datetime, timezone
from enum import Enum
from pathlib import Path
from types import MappingProxyType
from typing import TYPE_CHECKING, Any, Dict, List, Mapping, Optional, Type

from quant_nanggroe.engine.strategies.base import Strategy, StrategyParameters
from quant_nanggroe.engine.strategies.risk_mixin import RiskMixin
from quant_nanggroe.types.engine import StrategyStatus

if TYPE_CHECKING:
    from quant_nanggroe.engine.strategy_lifecycle import StrategyLifecycleManager

logger = logging.getLogger(__name__)

_registry: Dict[str, Type[Strategy]] = {}

# Evolved defaults path — persisted across restarts so accepted mutations
# from StrategyEvolver propagate to future Strategy instances.
_EVOLVED_DEFAULTS_PATH = Path(__file__).resolve().parents[3] / "data" / "evolved_defaults.json"
# Append-only audit trail for parameter mutations. The evolved-defaults file
# says what the current values are; this ledger says who changed them and from
# what (P1-12). It lives beside the defaults so a test that isolates the
# defaults also isolates the audit trail.
_PARAM_LEDGER_LOCK = threading.Lock()

def _param_ledger_path() -> Path:
    return _EVOLVED_DEFAULTS_PATH.with_name("strategy_param_ledger.jsonl")

def _load_evolved_defaults() -> dict[str, dict[str, Any]]:
    if _EVOLVED_DEFAULTS_PATH.exists():
        try:
            return json.loads(_EVOLVED_DEFAULTS_PATH.read_text())
        except Exception:
            pass
    return {}

def _save_evolved_defaults(data: dict[str, dict[str, Any]]) -> None:
    _EVOLVED_DEFAULTS_PATH.parent.mkdir(parents=True, exist_ok=True)
    _EVOLVED_DEFAULTS_PATH.write_text(json.dumps(data, indent=2, default=str))


# ── Lifecycle states (admission ledger) ─────────────────────────────────────
#
# ``StrategyRegistry`` above answers "which strategy classes exist". This ledger
# answers a different question: "which admission stage is a strategy allowed to
# occupy, and what evidence moved it there". The runtime health model in
# ``engine.strategy_lifecycle`` (ACTIVE / HIBERNATING / KILLED / ARCHIVED) is
# orthogonal: it reports how a running strategy is performing, not whether it
# was ever admitted. A class can be registered while its strategy is still a
# CANDIDATE.
#
# Two rules make this fail closed:
#   * every state change must appear in ``ALLOWED_TRANSITIONS`` (no table row =
#     refusal), and
#   * promotions into PAPER or LIVE (and reviewed demotions) must carry a
#     ``GateEvidence`` object whose gate matches the edge being crossed.
# Validation runs before anything touches disk; the write itself is a temp
# file followed by ``os.replace``. A rejected change therefore leaves the
# on-disk ledger byte-identical.

class LifecycleStage(str, Enum):
    """Admission stage of a strategy.

    CANDIDATE is the entry point (registered, never traded). PAPER is
    simulated trading under a paper gate. LIVE is real capital under the OOS
    gate. RETIRED is absorbing: a retired strategy cannot be revived, only
    replaced by a new admission under a new name.
    """

    CANDIDATE = "candidate"
    PAPER = "paper"
    LIVE = "live"
    RETIRED = "retired"


class LifecycleRegistryError(ValueError):
    """Base error for refused lifecycle reads/writes. Refusal = no change."""


class UnknownLifecycleStage(LifecycleRegistryError):
    """A state string/value that is not one of ``LifecycleStage``."""


class InvalidLifecycleTransition(LifecycleRegistryError):
    """A transition the table does not permit from the current stage."""


class LifecycleEvidenceRejected(LifecycleRegistryError):
    """A promotion/demotion without valid, passing gate evidence."""


class StrategyNotAdmitted(LifecycleRegistryError):
    """A transition for a strategy with no ledger entry."""


@dataclass(frozen=True)
class GateEvidence:
    """Proof that the gate guarding a lifecycle edge actually passed.

    ``gate`` must name the edge being crossed (``"paper"``, ``"live"`` or
    ``"review"``); a paper-gate measurement is not a live-gate measurement, so
    a mismatched object is refused rather than reinterpreted. ``passed`` must
    be the literal ``True`` — a truthy string is not a passing gate.
    """

    gate: str
    passed: bool
    reviewed_by: str
    source: str
    metrics: Mapping[str, Any]
    measured_at: str = ""


@dataclass(frozen=True)
class _TransitionRule:
    requires_evidence: bool = False
    evidence_gate: str = ""


# The complete transition table. Every edge not listed here is illegal,
# including same-state writes and every edge out of RETIRED.
_TRANSITION_TABLE: Mapping[LifecycleStage, Mapping[LifecycleStage, _TransitionRule]] = {
    LifecycleStage.CANDIDATE: {
        LifecycleStage.PAPER: _TransitionRule(True, "paper"),
        LifecycleStage.RETIRED: _TransitionRule(),
    },
    LifecycleStage.PAPER: {
        LifecycleStage.LIVE: _TransitionRule(True, "live"),
        LifecycleStage.CANDIDATE: _TransitionRule(True, "review"),
        LifecycleStage.RETIRED: _TransitionRule(),
    },
    LifecycleStage.LIVE: {
        LifecycleStage.PAPER: _TransitionRule(True, "review"),
        LifecycleStage.RETIRED: _TransitionRule(),
    },
    LifecycleStage.RETIRED: {},
}

#: Read-only public view: current stage -> the only stages it may move to.
ALLOWED_TRANSITIONS: Mapping[LifecycleStage, frozenset[LifecycleStage]] = MappingProxyType(
    {stage: frozenset(edges) for stage, edges in _TRANSITION_TABLE.items()}
)

#: Default ledger location. Kept beside the runtime lifecycle state so both
#: records survive together, but in its own file: the two models must not be
#: able to overwrite each other.
_LIFECYCLE_REGISTRY_PATH = (
    Path(__file__).resolve().parents[3] / "paper_state" / "strategy_registry.json"
)
_LIFECYCLE_LOCK = threading.RLock()


class StrategyLifecycleRegistry:
    """Durable admission ledger with a fail-closed transition table.

    Usage::

        ledger = StrategyLifecycleRegistry(path)
        ledger.admit("alpha", reason="new submission")
        ledger.transition("alpha", "paper", reason="paper window passed",
                          evidence=GateEvidence("paper", True, "risk", "wf:alpha", {...}))
    """

    REGISTRY_VERSION = 1

    def __init__(self, path: Path | str | None = None) -> None:
        self.path = Path(path) if path is not None else _LIFECYCLE_REGISTRY_PATH

    # ── Reads ────────────────────────────────────────────────────────────

    def stage(self, name: str) -> Optional[LifecycleStage]:
        """Return the strategy's stage, or ``None`` when it is not admitted."""
        self._validate_name(name)
        with _LIFECYCLE_LOCK:
            entry = self._load()["strategies"].get(name)
        return LifecycleStage(entry["stage"]) if entry is not None else None

    def snapshot(self) -> dict[str, LifecycleStage]:
        """Return every admitted strategy's stage in one consistent read."""
        with _LIFECYCLE_LOCK:
            entries = self._load()["strategies"]
        return {name: LifecycleStage(entry["stage"]) for name, entry in entries.items()}

    # ── Writes ───────────────────────────────────────────────────────────

    def admit(self, name: str, *, reason: str = "") -> LifecycleStage:
        """Admit a strategy at CANDIDATE. Admission itself needs no evidence:
        a candidate has not been measured yet, it has only been named."""
        self._validate_name(name)
        with _LIFECYCLE_LOCK:
            data = self._load()
            if name in data["strategies"]:
                raise LifecycleRegistryError(
                    f"{name!r} is already admitted as "
                    f"{data['strategies'][name]['stage']!r}; admission is one-shot"
                )
            now = _utc_now()
            data["strategies"][name] = {
                "stage": LifecycleStage.CANDIDATE.value,
                "updated": now,
                "history": [{
                    "from": None,
                    "to": LifecycleStage.CANDIDATE.value,
                    "reason": reason,
                    "timestamp": now,
                }],
            }
            self._write(data)
        return LifecycleStage.CANDIDATE

    def transition(
        self,
        name: str,
        new_stage: LifecycleStage | str,
        *,
        reason: str,
        evidence: Optional[GateEvidence] = None,
    ) -> LifecycleStage:
        """Move ``name`` to ``new_stage`` or raise without writing anything."""
        target = self._coerce_stage(new_stage)
        self._validate_name(name)
        if not isinstance(reason, str) or not reason.strip():
            raise LifecycleRegistryError(
                f"transition {name!r} -> {target.value!r} needs a non-empty reason"
            )

        with _LIFECYCLE_LOCK:
            data = self._load()
            entry = data["strategies"].get(name)
            if entry is None:
                raise StrategyNotAdmitted(
                    f"{name!r} has no ledger entry; admit it at "
                    f"{LifecycleStage.CANDIDATE.value!r} first"
                )
            current = LifecycleStage(entry["stage"])
            rule = _TRANSITION_TABLE[current].get(target)
            if rule is None:
                allowed = sorted(stage.value for stage in _TRANSITION_TABLE[current])
                raise InvalidLifecycleTransition(
                    f"{current.value} -> {target.value} is not an allowed transition "
                    f"for {name!r}; allowed from {current.value}: {allowed or 'none'}"
                )
            if rule.requires_evidence:
                self._check_evidence(evidence, rule.evidence_gate, name, current, target)

            now = _utc_now()
            entry["stage"] = target.value
            entry["updated"] = now
            record: dict[str, Any] = {
                "from": current.value,
                "to": target.value,
                "reason": reason,
                "timestamp": now,
            }
            if rule.requires_evidence and evidence is not None:
                record.update({
                    "gate": evidence.gate,
                    "reviewed_by": evidence.reviewed_by,
                    "source": evidence.source,
                    "metrics": dict(evidence.metrics),
                })
                if evidence.measured_at:
                    record["measured_at"] = evidence.measured_at
            entry.setdefault("history", []).append(record)
            self._write(data)
        return target

    # ── Validation / persistence ─────────────────────────────────────────

    @staticmethod
    def _validate_name(name: str) -> None:
        if not isinstance(name, str) or not name.strip():
            raise LifecycleRegistryError("strategy name must be a non-empty string")

    @staticmethod
    def _coerce_stage(value: LifecycleStage | str) -> LifecycleStage:
        if isinstance(value, LifecycleStage):
            return value
        try:
            return LifecycleStage(value)
        except (TypeError, ValueError) as exc:
            known = sorted(stage.value for stage in LifecycleStage)
            raise UnknownLifecycleStage(
                f"unknown lifecycle state {value!r}; known states: {known}"
            ) from exc

    @staticmethod
    def _check_evidence(
        evidence: Optional[GateEvidence],
        expected_gate: str,
        name: str,
        current: LifecycleStage,
        target: LifecycleStage,
    ) -> None:
        edge = f"{current.value} -> {target.value} for {name!r}"
        if evidence is None:
            raise LifecycleEvidenceRejected(
                f"{edge} requires a {expected_gate}-gate GateEvidence object; none supplied"
            )
        if not isinstance(evidence, GateEvidence):
            raise LifecycleEvidenceRejected(
                f"{edge} requires GateEvidence, got {type(evidence).__name__}"
            )
        if evidence.gate != expected_gate:
            raise LifecycleEvidenceRejected(
                f"{edge} requires {expected_gate}-gate evidence, got {evidence.gate!r}"
            )
        if evidence.passed is not True:
            raise LifecycleEvidenceRejected(f"{edge} refused: {expected_gate} gate did not pass")
        if not isinstance(evidence.reviewed_by, str) or not evidence.reviewed_by.strip():
            raise LifecycleEvidenceRejected(f"{edge} refused: evidence has no reviewer")
        if not isinstance(evidence.source, str) or not evidence.source.strip():
            raise LifecycleEvidenceRejected(f"{edge} refused: evidence has no source")
        if not isinstance(evidence.metrics, Mapping) or not evidence.metrics:
            raise LifecycleEvidenceRejected(
                f"{edge} refused: evidence carries no measurements"
            )

    def _load(self) -> dict[str, Any]:
        """Read and validate the ledger. A corrupt/unknown entry refuses all
        reads and writes rather than being silently dropped or rewritten."""
        if not self.path.exists():
            return {"version": self.REGISTRY_VERSION, "strategies": {}}
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise LifecycleRegistryError(
                f"cannot read lifecycle registry {self.path}: {exc}"
            ) from exc
        if not isinstance(raw, dict):
            raise LifecycleRegistryError(f"lifecycle registry {self.path} is not a JSON object")
        version = raw.get("version", self.REGISTRY_VERSION)
        if version != self.REGISTRY_VERSION:
            raise LifecycleRegistryError(
                f"lifecycle registry {self.path} has unsupported version {version!r}"
            )
        strategies = raw.get("strategies")
        if not isinstance(strategies, dict):
            raise LifecycleRegistryError(
                f"lifecycle registry {self.path} has no 'strategies' object"
            )
        normalized: dict[str, Any] = {"version": self.REGISTRY_VERSION, "strategies": {}}
        for name, entry in strategies.items():
            normalized["strategies"][name] = self._validate_entry(name, entry)
        return normalized

    def _validate_entry(self, name: Any, entry: Any) -> dict[str, Any]:
        if not isinstance(name, str) or not name.strip():
            raise LifecycleRegistryError(
                f"lifecycle registry {self.path} has an invalid strategy name {name!r}"
            )
        if not isinstance(entry, dict):
            raise LifecycleRegistryError(
                f"lifecycle registry entry for {name!r} is not an object"
            )
        try:
            stage = LifecycleStage(entry.get("stage"))
        except (TypeError, ValueError) as exc:
            raise UnknownLifecycleStage(
                f"lifecycle registry entry for {name!r} has unknown state "
                f"{entry.get('stage')!r}"
            ) from exc
        history = entry.get("history", [])
        if not isinstance(history, list) or any(not isinstance(item, dict) for item in history):
            raise LifecycleRegistryError(
                f"lifecycle registry entry for {name!r} has malformed history"
            )
        normalized = dict(entry)
        normalized["stage"] = stage.value
        normalized["history"] = [dict(item) for item in history]
        return normalized

    def _write(self, data: dict[str, Any]) -> None:
        """Atomic replace: a crash leaves either the old file or the new one."""
        self.path.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(
            dir=str(self.path.parent), prefix=f".{self.path.name}.", suffix=".tmp"
        )
        try:
            with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
                json.dump(data, handle, indent=2, sort_keys=True)
                handle.write("\n")
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(tmp, self.path)
        except BaseException:
            try:
                os.unlink(tmp)
            except OSError:
                pass
            raise


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


#: Process-wide ledger used by ``StrategyRegistry``. Constructing it does not
#: read or create the file; an absent ledger means "nothing admitted".
strategy_lifecycle_registry = StrategyLifecycleRegistry()


def admit_strategy(name: str, *, reason: str = "") -> LifecycleStage:
    """Admit ``name`` to the process-wide ledger at CANDIDATE."""
    return strategy_lifecycle_registry.admit(name, reason=reason)


def transition_strategy(
    name: str,
    new_stage: LifecycleStage | str,
    *,
    reason: str,
    evidence: Optional[GateEvidence] = None,
) -> LifecycleStage:
    """Transition ``name`` in the process-wide ledger."""
    return strategy_lifecycle_registry.transition(
        name, new_stage, reason=reason, evidence=evidence
    )


def lifecycle_stage(name: str) -> Optional[LifecycleStage]:
    """Admission stage of ``name`` in the process-wide ledger."""
    return strategy_lifecycle_registry.stage(name)



class StrategyRegistry:
    """Registry for trading strategy implementations.

    Automatically discovers and registers strategies.
    Use the ``register`` decorator to add new strategies.
    """

    @classmethod
    def register(cls, strategy_class: Type[Strategy]) -> Type[Strategy]:
        """Register a strategy class.

        Usage::

            @StrategyRegistry.register
            class WyckoffStrategy(Strategy):
                name = "wyckoff"
                ...
        """
        _registry[strategy_class.name] = strategy_class
        return strategy_class

    @classmethod
    def get(cls, name: str) -> Optional[Type[Strategy]]:
        """Get a registered strategy class by name."""
        return _registry.get(name)

    @classmethod
    def list_strategies(cls) -> List[str]:
        """List all registered strategy names."""
        return list(_registry.keys())

    @classmethod
    def update_params(
        cls,
        name: str,
        params: dict[str, Any],
        *,
        actor: str = "strategy_registry",
    ) -> None:
        """Persist evolved parameters for a strategy and append an audit row.

        Called by StrategyEvolver when a mutation is accepted. Future calls to
        ``create()`` merge these defaults on top of the strategy's original
        init-time params.

        The parameter ledger is append-only: a mutation that cannot be
        recorded raises instead of silently changing behavior. Callers see the
        exception and must not treat the evolution as accepted.
        """
        if not isinstance(name, str) or not name.strip():
            raise ValueError("update_params requires a non-empty strategy name")
        if not isinstance(params, dict):
            raise TypeError("update_params requires a parameter mapping")
        name = name.strip()
        with _PARAM_LEDGER_LOCK:
            data = _load_evolved_defaults()
            prior = dict(data.get(name, {}))
            if prior == params:
                # Idempotent: two appliers may propose the same mutation; only
                # the first one may write and append an audit row (P1-12).
                logger.debug("Evolved defaults for '%s' already current; no write", name)
                return
            data[name] = params
            payload = json.dumps(data, indent=2, default=str)

            defaults_path = _EVOLVED_DEFAULTS_PATH
            defaults_path.parent.mkdir(parents=True, exist_ok=True)
            fd, tmp_name = tempfile.mkstemp(
                dir=str(defaults_path.parent),
                prefix=f".{defaults_path.stem}.",
                suffix=".tmp",
            )
            tmp_path = Path(tmp_name)
            try:
                with os.fdopen(fd, "w", encoding="utf-8") as fh:
                    fh.write(payload)
                entry = {
                    "timestamp": datetime.now(timezone.utc).isoformat(),
                    "event": "parameter_update",
                    "strategy": name,
                    "actor": actor,
                    "prior_params": prior,
                    "params": params,
                }
                ledger_path = _param_ledger_path()
                try:
                    ledger_path.parent.mkdir(parents=True, exist_ok=True)
                    with ledger_path.open("a", encoding="utf-8") as fh:
                        fh.write(json.dumps(entry, default=str, sort_keys=True) + "\n")
                except Exception as exc:  # noqa: BLE001 - unlogged mutation must fail
                    raise RuntimeError(
                        f"Parameter mutation for {name!r} could not be written to "
                        f"the audit ledger; no change was applied: {exc}"
                    ) from exc
                # Ledger row is durable first; only now swap in the defaults.
                try:
                    os.replace(tmp_path, defaults_path)
                except Exception as exc:  # noqa: BLE001 - ledger diverges from state
                    raise RuntimeError(
                        f"Parameter mutation for {name!r} was recorded in the audit "
                        f"ledger but the defaults file could not be replaced: {exc}"
                    ) from exc
            finally:
                try:
                    tmp_path.unlink()
                except FileNotFoundError:
                    pass
        logger.info("Evolved defaults updated for '%s' (%d params)", name, len(params))

    @classmethod
    def get_evolved_params(cls, name: str) -> dict[str, Any]:
        """Return persisted evolved defaults for a strategy, or empty dict."""
        return _load_evolved_defaults().get(name, {})

    @classmethod
    def _retired_names(cls) -> set[str]:
        """Names retired in the admission ledger.

        A corrupt or unreadable ledger refuses EVERY strategy: an admission
        record that cannot be trusted is not evidence that a strategy is
        allowed to run.
        """
        try:
            snapshot = strategy_lifecycle_registry.snapshot()
        except LifecycleRegistryError as exc:
            logger.error(
                "Lifecycle registry unusable (%s) — refusing to instantiate any strategy",
                exc,
            )
            return set(_registry)
        return {
            name for name, stage in snapshot.items()
            if stage is LifecycleStage.RETIRED
        }

    @classmethod
    def create(cls, name: str, parameters: Optional[StrategyParameters] = None,
               lifecycle: Optional[StrategyLifecycleManager] = None) -> Optional[Strategy]:
        """Create a strategy instance by name.

        Args:
            name: Strategy name.
            parameters: Optional strategy parameters.
            lifecycle: Optional lifecycle manager. If provided, only ACTIVE
                strategies are instantiated.

        Returns:
            A Strategy instance or None if not found, retired, or not ACTIVE.
        """
        if name in cls._retired_names():
            logger.warning("Strategy '%s' is RETIRED — refusing instantiation", name)
            return None
        return cls._instantiate(name, parameters, lifecycle)

    @classmethod
    def _instantiate(cls, name: str, parameters: Optional[StrategyParameters] = None,
                     lifecycle: Optional[StrategyLifecycleManager] = None) -> Optional[Strategy]:
        """Build an instance after callers have applied registry-level gates."""
        strategy_class = _registry.get(name)
        if strategy_class is None:
            logger.error("Strategy '%s' not registered", name)
            return None
        # Lifecycle state is the only disable authority. The old evolved-
        # defaults sentinel is gone: two stores could disagree, and the
        # registry would then trade a strategy the lifecycle still reported
        # ACTIVE. A caller-supplied manager is used when present, otherwise
        # the persisted manager is loaded so a KILLED strategy cannot be
        # instantiated by omitting the argument.
        if lifecycle is None:
            from quant_nanggroe.engine.strategy_lifecycle import StrategyLifecycleManager
            lifecycle = StrategyLifecycleManager()
        ls = lifecycle.strategies.get(name)
        if ls is not None and ls.state != StrategyStatus.ACTIVE:
            logger.warning("Strategy '%s' is %s — skipping instantiation", name, ls.state.value)
            return None
        # Merge evolved defaults on top of caller-supplied parameters
        evolved = cls.get_evolved_params(name)
        if evolved or parameters is not None:
            merged = dict(evolved)
            if isinstance(parameters, StrategyParameters):
                merged.update(parameters.params)
            elif isinstance(parameters, dict):
                merged.update(parameters)
            parameters = StrategyParameters(params=merged)
        return strategy_class(parameters=parameters)

    @classmethod
    def create_all(cls, lifecycle: Optional[StrategyLifecycleManager] = None) -> Dict[str, Strategy]:
        """Create instances of all registered strategies.

        Args:
            lifecycle: Optional lifecycle manager. If provided, only ACTIVE
                strategies are instantiated. RETIRED strategies are never
                instantiated.

        Returns:
            Dict of strategy name to Strategy instance.
        """
        retired = cls._retired_names()
        if lifecycle is None:
            from quant_nanggroe.engine.strategy_lifecycle import StrategyLifecycleManager
            lifecycle = StrategyLifecycleManager()
        strategies = {}
        for name in _registry:
            if name in retired:
                logger.debug("Strategy '%s' is RETIRED — skipped", name)
                continue
            ls = lifecycle.strategies.get(name)
            if ls is not None and ls.state != StrategyStatus.ACTIVE:
                logger.debug("Strategy '%s' is %s — skipped", name, ls.state.value)
                continue
            strategy = cls._instantiate(name, lifecycle=lifecycle)
            if strategy is not None:
                strategies[name] = strategy
        return strategies

    @classmethod
    def viable_strategies(cls, lifecycle: Optional[StrategyLifecycleManager] = None) -> List[str]:
        """Return names of strategies eligible for trading.

        Args:
            lifecycle: Optional lifecycle manager. If provided, returns only
                ACTIVE strategy names. Otherwise returns all registered names.
                RETIRED strategies are excluded either way.

        Returns:
            List of strategy names.
        """
        if lifecycle is None:
            from quant_nanggroe.engine.strategy_lifecycle import StrategyLifecycleManager
            lifecycle = StrategyLifecycleManager()
        retired = cls._retired_names()
        return [
            name for name in _registry
            if name not in retired
            and (
                (state := lifecycle.strategies.get(name)) is None
                or state.state == StrategyStatus.ACTIVE
            )
        ]

    @classmethod
    def count(cls) -> int:
        """Return number of registered strategies."""
        return len(_registry)


__all__ = [
    "ALLOWED_TRANSITIONS",
    "GateEvidence",
    "InvalidLifecycleTransition",
    "LifecycleEvidenceRejected",
    "LifecycleRegistryError",
    "LifecycleStage",
    "StrategyLifecycleRegistry",
    "StrategyNotAdmitted",
    "StrategyRegistry",
    "UnknownLifecycleStage",
    "admit_strategy",
    "create_strategy",
    "get_strategy_metadata",
    "lifecycle_stage",
    "list_strategies",
    "strategy_lifecycle_registry",
    "transition_strategy",
]


# Module-level convenience functions (delegate to class methods)

_registry_instance = StrategyRegistry()


def create_strategy(name: str, lifecycle=None, **kwargs):
    """Create a strategy instance by name.

    Convenience function delegating to StrategyRegistry.create.

    Args:
        name: Strategy name.
        lifecycle: Optional lifecycle manager to enforce ACTIVE-only creation.
        **kwargs: Optional keyword arguments forwarded to the strategy's init.

    Returns:
        A Strategy instance or None if not found, RETIRED, or not ACTIVE.
    """
    if kwargs:
        return _registry_instance.create(name, parameters=kwargs, lifecycle=lifecycle)
    return _registry_instance.create(name, lifecycle=lifecycle)


def list_strategies() -> list[str]:
    """List all registered strategy names. Convenience function."""
    return _registry_instance.list_strategies()


def get_strategy_metadata(name: str) -> dict:
    """Get metadata for a strategy. Convenience function.

    Args:
        name: Strategy name.

    Returns:
        Dict with strategy metadata.

    Raises:
        ValueError: If the strategy is not registered.
    """
    strategy_class = StrategyRegistry.get(name)
    if strategy_class is None:
        raise ValueError(f"Strategy '{name}' not found in registry")
    return {
        "name": name,
        "category": getattr(strategy_class, "name", name),
        "description": getattr(strategy_class, "description", ""),
    }

