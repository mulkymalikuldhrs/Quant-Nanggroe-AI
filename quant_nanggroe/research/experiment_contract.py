"""Pre-registered experiment contracts — refuse unregistered backtests.

Why this exists
---------------
Blueprint §12 requires that every research backtest be preceded by a written
contract: hypothesis, falsifiable null, benchmark, the *complete* parameter
grid, and the OOS plan. Without it, a researcher can search the grid, look at
the out-of-sample result, then write the hypothesis that fits — and no later
reviewer can tell. The contract makes that sequence detectable: the registry
entry is immutable and timestamped, and every trial ID must be declared
before any run.

Enforcement
-----------
``require_contract_for_backtest(strategy_id)`` raises
``ExperimentContractError`` when the strategy has no registered contract in
the contracts directory (default ``plan/experiments/contracts``, override
with ``QNA_EXPERIMENT_CONTRACTS_DIR``). The API backtest submission route
calls it, so an unregistered run is refused at the boundary rather than being
quietly measured.

Registration is deliberate: ``python -m quant_nanggroe.research.experiment_contract
register <file.json>`` writes one canonical file per strategy and refuses to
overwrite an existing contract. Amending a contract requires a new version
file; silently editing the hypothesis after results exist is exactly the
failure mode this module prevents.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping, Optional, Sequence

DEFAULT_CONTRACTS_DIR = Path("plan") / "experiments" / "contracts"
ENV_CONTRACTS_DIR = "QNA_EXPERIMENT_CONTRACTS_DIR"

REQUIRED_TEXT_FIELDS = ("strategy_id", "hypothesis", "null_hypothesis", "benchmark", "oos_plan")


class ExperimentContractError(RuntimeError):
    """Raised when a research backtest has no valid pre-registered contract."""

    def __init__(self, strategy_id: str, reason: str) -> None:
        self.strategy_id = strategy_id
        self.reason = reason
        super().__init__(f"experiment contract for {strategy_id!r} refused: {reason}")


def contracts_dir() -> Path:
    return Path(os.environ.get(ENV_CONTRACTS_DIR) or DEFAULT_CONTRACTS_DIR)


def _sha256(payload: Mapping[str, Any]) -> str:
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


@dataclass(frozen=True)
class ExperimentContract:
    """Immutable, pre-registered research contract for one strategy."""

    strategy_id: str
    hypothesis: str
    null_hypothesis: str
    benchmark: str
    parameter_grid: Mapping[str, Sequence[Any]]
    oos_plan: str
    trial_ids: tuple[str, ...]
    registered_at: str
    version: str = "v1"
    notes: str = ""
    contract_hash: str = field(default="", compare=False)

    def as_dict(self) -> dict[str, Any]:
        return {
            "strategy_id": self.strategy_id,
            "version": self.version,
            "hypothesis": self.hypothesis,
            "null_hypothesis": self.null_hypothesis,
            "benchmark": self.benchmark,
            "parameter_grid": {k: list(v) for k, v in self.parameter_grid.items()},
            "oos_plan": self.oos_plan,
            "trial_ids": list(self.trial_ids),
            "registered_at": self.registered_at,
            "notes": self.notes,
        }

    def with_hash(self) -> "ExperimentContract":
        payload = self.as_dict()
        return ExperimentContract(**{**self.__dict__, "contract_hash": _sha256(payload)})

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "ExperimentContract":
        missing = [k for k in (*REQUIRED_TEXT_FIELDS, "parameter_grid", "trial_ids", "registered_at") if k not in payload]
        if missing:
            raise ExperimentContractError(str(payload.get("strategy_id", "<unknown>")), f"missing fields: {', '.join(missing)}")
        grid = payload["parameter_grid"]
        if not isinstance(grid, Mapping) or not grid:
            raise ExperimentContractError(str(payload["strategy_id"]), "parameter_grid must be a non-empty object")
        normalized_grid: dict[str, tuple[Any, ...]] = {}
        for key, values in grid.items():
            if not isinstance(values, (list, tuple)) or not values:
                raise ExperimentContractError(str(payload["strategy_id"]), f"grid axis {key!r} must be a non-empty list")
            normalized_grid[str(key)] = tuple(values)
        trial_ids = payload["trial_ids"]
        if not isinstance(trial_ids, (list, tuple)) or not trial_ids or not all(isinstance(t, str) and t.strip() for t in trial_ids):
            raise ExperimentContractError(str(payload["strategy_id"]), "trial_ids must be a non-empty list of non-empty strings")
        contract = cls(
            strategy_id=str(payload["strategy_id"]),
            hypothesis=str(payload["hypothesis"]),
            null_hypothesis=str(payload["null_hypothesis"]),
            benchmark=str(payload["benchmark"]),
            parameter_grid=normalized_grid,
            oos_plan=str(payload["oos_plan"]),
            trial_ids=tuple(trial_ids),
            registered_at=str(payload["registered_at"]),
            version=str(payload.get("version", "v1")),
            notes=str(payload.get("notes", "")),
        )
        for name in REQUIRED_TEXT_FIELDS:
            if not getattr(contract, name).strip():
                raise ExperimentContractError(contract.strategy_id, f"{name} must be non-empty")
        return contract.with_hash()


def register_contract(
    payload: Mapping[str, Any],
    *,
    directory: Optional[Path] = None,
    overwrite: bool = False,
) -> Path:
    """Validate and persist one contract. Refuses to overwrite by default."""
    contract = ExperimentContract.from_dict(payload)
    target_dir = Path(directory) if directory is not None else contracts_dir()
    target_dir.mkdir(parents=True, exist_ok=True)
    target = target_dir / f"{contract.strategy_id}.json"
    if target.exists() and not overwrite:
        raise ExperimentContractError(
            contract.strategy_id,
            f"contract already registered at {target}; amend via a new version file",
        )
    document = contract.as_dict()
    document["contract_hash"] = contract.contract_hash
    target.write_text(json.dumps(document, indent=2, sort_keys=True), encoding="utf-8")
    return target


def load_contract(strategy_id: str, *, directory: Optional[Path] = None) -> ExperimentContract:
    """Load and re-validate one registered contract, or raise."""
    target_dir = Path(directory) if directory is not None else contracts_dir()
    target = target_dir / f"{strategy_id}.json"
    if not target.exists():
        raise ExperimentContractError(strategy_id, f"no pre-registered contract at {target}")
    try:
        payload = json.loads(target.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ExperimentContractError(strategy_id, f"unreadable contract: {exc}") from exc
    contract = ExperimentContract.from_dict(payload)
    recorded = payload.get("contract_hash")
    if recorded and recorded != contract.contract_hash:
        raise ExperimentContractError(strategy_id, "contract hash mismatch; file was edited after registration")
    return contract


def require_contract_for_backtest(strategy_id: str, *, directory: Optional[Path] = None) -> ExperimentContract:
    """Fail-closed gate used by the research backtest boundary."""
    if not strategy_id or not str(strategy_id).strip():
        raise ExperimentContractError("<empty>", "strategy_id is required")
    return load_contract(str(strategy_id), directory=directory)


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Register a pre-registered experiment contract.")
    sub = parser.add_subparsers(dest="command", required=True)
    reg = sub.add_parser("register", help="validate and write a contract JSON file")
    reg.add_argument("file", type=Path)
    reg.add_argument("--dir", type=Path, default=None)
    reg.add_argument("--overwrite", action="store_true")
    show = sub.add_parser("show", help="load and print one registered contract")
    show.add_argument("strategy_id")
    show.add_argument("--dir", type=Path, default=None)
    args = parser.parse_args(list(argv) if argv is not None else None)

    try:
        if args.command == "register":
            payload = json.loads(args.file.read_text(encoding="utf-8"))
            target = register_contract(payload, directory=args.dir, overwrite=args.overwrite)
            print(f"registered -> {target}")
        else:
            contract = load_contract(args.strategy_id, directory=args.dir)
            print(json.dumps(contract.as_dict(), indent=2, sort_keys=True))
            print(f"contract_hash={contract.contract_hash}")
    except (ExperimentContractError, OSError, json.JSONDecodeError) as exc:
        print(f"refused: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
