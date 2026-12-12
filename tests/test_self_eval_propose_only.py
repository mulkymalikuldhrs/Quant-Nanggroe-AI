"""Propose-only safety rails: self-evaluation may not move a gate.

The self-evaluation produces findings. Moving money gates from them would make
a measurement into a permission, and the two must stay separate:

  * `quant_nanggroe/engine/analytics/self_eval.py` imports no risk module, no
    lifecycle manager and no strategy registry, so it *cannot* demote;
  * `strategy_evaluator.py` -- the module that does propagate a demotion -- must
    never write `trading_permission.json` or the risk constants. It acts through
    the lifecycle, which is reversible and auditable; the trading gate is not.

The runtime check is the load-bearing one: it spies every file write during a
run that produces a demote proposal and requires the state file to be the only
path touched, and a canary `trading_permission.json` to be byte-identical after.
"""

from __future__ import annotations

import ast
from datetime import datetime, timedelta, timezone
from pathlib import Path

from quant_nanggroe.engine.analytics import self_eval
from quant_nanggroe.engine.analytics.self_eval import record

REPO = Path(__file__).resolve().parents[1]
MODULE = Path(self_eval.__file__)
EVALUATOR = REPO / "quant_nanggroe" / "engine" / "agentic" / "strategy_evaluator.py"

#: Modules that own the gates. Importing any of them from a self-evaluation
#: would make "propose" a synonym for "act".
BANNED_IMPORT_PREFIXES = (
    "quant_nanggroe.engine.risk",
    "quant_nanggroe.engine.strategy_lifecycle",
    "quant_nanggroe.engine.strategies",
    "trading_permission",
    "quant_nanggroe.engine.execution",
)

#: File names whose write would bypass the gate ownership above.
BANNED_LITERALS = (
    "trading_permission.json",
    "kill_switch_state.json",
    "risk_constants",
)

NOW = datetime(2026, 11, 24, 12, 0, tzinfo=timezone.utc)
BAD_PNLS = [-1.0, -0.8, -0.2, -1.4, -0.6, -1.1, -0.3, -0.9, -1.6, -0.4,
            -0.7, -1.2, -0.5, -0.9, -0.3, -1.0, -0.8, -1.3, -0.2, -0.6,
            -1.1, -0.7]


def _tree(path: Path) -> ast.Module:
    return ast.parse(path.read_text(encoding="utf-8"), filename=str(path))


def _imported_modules(tree: ast.Module) -> list[str]:
    names: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names.extend(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            names.append(node.module)
    return names


def test_self_eval_module_imports_no_gate_owner():
    imports = _imported_modules(_tree(MODULE))
    offenders = [
        name for name in imports
        if any(name == prefix or name.startswith(prefix + ".") for prefix in BANNED_IMPORT_PREFIXES)
    ]
    assert offenders == [], f"self-eval imports a gate owner: {offenders}"
    # Nothing that could spawn a process or remove a file, either.
    assert not {"os", "shutil", "subprocess"} & {name.split(".")[0] for name in imports}


def test_self_eval_module_names_no_gate_file_in_a_string():
    literals = [
        node.value
        for node in ast.walk(_tree(MODULE))
        if isinstance(node, ast.Constant) and isinstance(node.value, str)
    ]
    hit = [text for text in literals if any(banned in text for banned in BANNED_LITERALS)]
    assert hit == [], f"self-eval carries a gate path literal: {hit}"


def test_evaluator_never_writes_the_trading_gate_or_risk_constants():
    """The static half of T2b.8's checklist, checked on the module that demotes."""
    source = EVALUATOR.read_text(encoding="utf-8")
    assert "trading_permission.json" not in source
    assert "trading_permission" not in source
    assert "engine.risk.constants" not in source
    tree = _tree(EVALUATOR)
    imports = _imported_modules(tree)
    assert [name for name in imports if name.startswith("quant_nanggroe.engine.risk")] == []
    # No write-mode open() either: a gate file could be reached by path string.
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "open":
            modes = [
                arg.value
                for arg in node.args[1:]
                if isinstance(arg, ast.Constant) and isinstance(arg.value, str)
            ]
            assert not any(set(mode) & {"w", "a", "x", "+"} for mode in modes), node.lineno


def test_a_demote_run_writes_only_the_state_file(tmp_path, monkeypatch):
    """Proposals are reported; the only artifact is the record itself."""
    state_dir = tmp_path / "state"
    state_path = state_dir / "self_eval_state.json"
    canary = tmp_path / "trading_permission.json"
    canary.write_text('{"allowed": false, "reason": "canary"}', encoding="utf-8")
    canary_before = canary.read_bytes()

    touched: list[Path] = []
    real_write_text = Path.write_text
    real_replace = Path.replace
    real_unlink = Path.unlink

    def spy_write_text(self: Path, *args, **kwargs):
        touched.append(Path(self))
        return real_write_text(self, *args, **kwargs)

    def spy_replace(self: Path, target, *args, **kwargs):
        touched.append(Path(self))
        touched.append(Path(target))
        return real_replace(self, target, *args, **kwargs)

    def spy_unlink(self: Path, *args, **kwargs):
        touched.append(Path(self))
        return real_unlink(self, *args, **kwargs)

    monkeypatch.setattr(Path, "write_text", spy_write_text)
    monkeypatch.setattr(Path, "replace", spy_replace)
    monkeypatch.setattr(Path, "unlink", spy_unlink)

    rows = [
        {
            "strategy": "bad",
            "symbol": "EURUSD",
            "pnl": pnl,
            "close_time": (NOW - timedelta(days=i + 1)).timestamp(),
            "magic": 424242,
            "entry": 100.0,
            "sl": 99.0,
            "exit_price": 99.5,
        }
        for i, pnl in enumerate(BAD_PNLS)
    ]
    rec = record(rows, path=state_path, now=NOW)

    assert [p["action"] for p in rec["proposals"]] == ["demote"]
    assert touched, "the state file must actually have been written"
    outside = [str(path) for path in touched if state_dir.resolve() not in path.resolve().parents
               and path.resolve() != state_dir.resolve()]
    assert outside == [], f"wrote outside the state file: {outside}"
    assert canary.read_bytes() == canary_before
    assert state_path.exists()
