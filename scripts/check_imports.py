"""Import integrity check.

REPLACED 2026-10-01. The previous version of this script called
``importlib.import_module()`` on every file under ``quant_nanggroe/``. That is
not a static check: importing a QNA module wires real services, and some of
them attach to a live MT5 terminal. It also derived module names from absolute
filesystem paths, so the names it tried were not importable anyway, and it
always exited 0 regardless of what it found.

This version is pure AST plus filesystem inspection. Nothing is executed, so
running it in CI cannot touch a broker, open a session, or send an order.

What it catches: modules that raise ImportError because they reference a name
their own package does not define. The instance that motivated it:

    engine/trading_loop.py
        from quant_nanggroe.engine.decision import FinalDecider

``decision.py`` defines DecisionRule, DecisionResult and DecisionSynthesisEngine.
It never defined FinalDecider, so the module could not load -- and since nothing
constructs TradingLoop, no test, log or crash ever revealed it. A module that
cannot load is the same failure mode as a protection that cannot fire.

SCOPE, deliberately narrow, because two broader checks were tried and removed:
neither can distinguish right from wrong without executing code.

  * Subclass attribute reads. ``self.name`` inherited from a base class is
    indistinguishable, in the AST, from a typo. A revision that checked this
    emitted 1090 findings and not one was real.
  * ``from <module> import <name>``. This depends on every module's re-export
    surface, which static analysis cannot know.

Checked instead: ``from <package> import <name>``, where <package> is a QNA
package (a directory containing __init__.py) and <name> is neither defined,
re-exported, nor a submodule of that package.

Star-imports are resolved transitively rather than ignored.
``engine/agentic/__init__.py`` is a bare ``from .autonomous import *``, and
both get_autonomous_pipeline and SelfCorrection are in autonomous.py's
__all__. A naive parser reports them as undefined; both import cleanly at
runtime.

Exits non-zero if anything is reported.
"""
from __future__ import annotations

import ast
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PKG = ROOT / "quant_nanggroe"
SKIP_PARTS = {"__pycache__", ".git", "node_modules", "archive"}


def dotted(path: Path) -> str:
    parts = list(path.relative_to(ROOT).with_suffix("").parts)
    if parts and parts[-1] == "__init__":
        parts = parts[:-1]
    return ".".join(parts)


def defined_names(tree: ast.AST) -> set[str]:
    """Top-level names a module defines, plus its __all__ if declared."""
    names: set[str] = set()
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            names.add(node.name)
        elif isinstance(node, ast.Assign):
            names.update(t.id for t in node.targets if isinstance(t, ast.Name))
        elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
            names.add(node.target.id)
        elif isinstance(node, ast.Import):
            names.update(a.asname or a.name.split(".")[0] for a in node.names)
        elif isinstance(node, ast.ImportFrom):
            names.update(a.asname or a.name for a in node.names)
    for node in tree.body:
        if isinstance(node, ast.Assign):
            for t in node.targets:
                if isinstance(t, ast.Name) and t.id == "__all__":
                    try:
                        for elt in ast.literal_eval(node.value):
                            names.add(elt)
                    except (ValueError, TypeError, SyntaxError):
                        pass
    return names


def star_exports(module_path: Path, seen: frozenset[str]) -> set[str]:
    """Names a module pulls in via `from .sibling import *`, resolved."""
    if module_path in seen or not module_path.exists():
        return set()
    try:
        tree = ast.parse(module_path.read_text(encoding="utf-8"))
    except SyntaxError:
        return set()
    out: set[str] = set()
    for node in ast.walk(tree):
        if not isinstance(node, ast.ImportFrom):
            continue
        if not any(a.name == "*" for a in node.names) or not node.module:
            continue
        target = (module_path.parent / Path(*node.module.split("."))).with_suffix(".py")
        if not target.exists():
            target = target.parent / "__init__.py"
        if target.exists():
            out |= star_exports(target, seen | {module_path})
            if target.stem != "__init__":
                out |= defined_names(ast.parse(target.read_text(encoding="utf-8")))
    return out


def package_exports(pkg_dir: Path) -> set[str]:
    """Names importable as `from <pkg> import X`."""
    exports = {p.stem for p in pkg_dir.glob("*.py")}
    exports |= {
        p.name
        for p in pkg_dir.iterdir()
        if p.is_dir() and (p / "__init__.py").exists()
    }
    init = pkg_dir / "__init__.py"
    if not init.exists():
        return exports
    try:
        tree = ast.parse(init.read_text(encoding="utf-8"))
    except SyntaxError:
        return exports
    exports |= defined_names(tree)
    exports |= star_exports(init, frozenset())
    return exports


def main() -> int:
    exports = {
        dotted(d.parent): package_exports(d.parent)
        for d in sorted(PKG.rglob("__init__.py"))
        if not (set(d.relative_to(ROOT).parts) & SKIP_PARTS)
    }

    findings: list[str] = []
    for path in sorted(PKG.rglob("*.py")):
        if set(path.relative_to(ROOT).parts) & SKIP_PARTS:
            continue
        try:
            tree = ast.parse(path.read_text(encoding="utf-8"))
        except SyntaxError as exc:
            findings.append(f"{dotted(path)}: SYNTAX ERROR {exc}")
            continue
        for node in ast.walk(tree):
            if not isinstance(node, ast.ImportFrom) or node.level:
                continue
            pkg = node.module or ""
            available = exports.get(pkg)
            if available is None:
                continue
            for alias in node.names:
                if alias.name == "*" or alias.name in available:
                    continue
                if f"{pkg}.{alias.name}" in exports:
                    continue
                findings.append(
                    f"{dotted(path)}:{node.lineno}: from {pkg} import "
                    f"{alias.name} -- not defined in {pkg}"
                )

    if not findings:
        print("check_imports: clean -- no module imports an undefined package name")
        return 0
    print(f"check_imports: {len(findings)} finding(s)")
    for f in findings:
        print(f"  {f}")
    return 1


if __name__ == "__main__":
    sys.exit(main())
