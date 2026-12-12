"""Single entry point invariant test:

AGENTS.md guarantees the ONLY launcher entry points are:
  - qna.py  def main() -> int   (primary)
  - qna.py:200   uvicorn.run()        (API server inside main/run_api)
  - qna_tray.py  __name__ == "__main__" GUI wrapper, delegates to qna.py:23
  - quant_nanggroe/api/app.py:195  create_app() (app factory via run_api)

Any other root-level module defining a duplicate main/uvicorn.run that starts
the app is a violation.
"""
import ast
import os
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]


def _root_py_files():
    """Yield root-level .py files only (not scripts/, not subpackages)."""
    for entry in sorted(REPO_ROOT.iterdir()):
        if entry.is_file() and entry.suffix == ".py":
            yield entry


def _top_level_main_defs() -> dict[str, list[int]]:
    """Find top-level `def main()` in root .py files.

    Returns {filename: [line_no, ...]}.
    """
    result = {}
    for fpath in _root_py_files():
        try:
            src = fpath.read_text(encoding="utf-8", errors="replace")
        except Exception:
            continue
        try:
            tree = ast.parse(src)
        except SyntaxError:
            continue
        lines = [
            node.lineno
            for node in ast.walk(tree)
            if isinstance(node, ast.FunctionDef) and node.name == "main" and node.col_offset == 0
        ]
        if lines:
            result[fpath.name] = lines
    return result


def _uvicorn_run_calls() -> dict[str, list[int]]:
    """Find `uvicorn.run(` calls in root .py files."""
    result = {}
    for fpath in _root_py_files():
        try:
            src = fpath.read_text(encoding="utf-8", errors="replace")
        except Exception:
            continue
        if "uvicorn.run(" not in src:
            continue
        lines = [i + 1 for i, line in enumerate(src.splitlines()) if "uvicorn.run(" in line]
        if lines:
            result[fpath.name] = lines
    return result


def _name_main_blocks() -> dict[str, list[int]]:
    """Find `__name__ == "__main__"` blocks in root .py files."""
    result = {}
    for fpath in _root_py_files():
        try:
            src = fpath.read_text(encoding="utf-8", errors="replace")
        except Exception:
            continue
        if '__name__ == "__main__"' not in src:
            continue
        lines = [
            i + 1 for i, line in enumerate(src.splitlines())
            if '__name__ == "__main__"' in line
        ]
        result[fpath.name] = lines
    return result


def test_single_entrypoint_invariant():
    """Assert the single-entrypoint invariant over the root launcher surface."""
    main_defs = _top_level_main_defs()
    uvicorn_calls = _uvicorn_run_calls()
    name_main_blocks = _name_main_blocks()

    # --- Closed set of legal launchers ---
    # qna.py: def main() at line 1617, uvicorn.run at line 200, __main__ block

    # 1) Exactly one root file may define def main(): qna.py
    assert set(main_defs.keys()) == {"qna.py"}, (
        f"Expected def main() only in qna.py, found in: {set(main_defs.keys())}\n"
        f"Full detail: {main_defs}"
    )

    # 2) qna.py must define exactly one top-level def main().
    # The old assertion pinned line 1617, which broke on every unrelated edit
    # above it without saying anything about the invariant. Count and symbol
    # identity are the contract; the line number is not.
    assert len(main_defs["qna.py"]) == 1, (
        f"qna.py must have exactly one top-level def main(), found: {main_defs['qna.py']}"
    )

    # 3) Exactly one root file may call uvicorn.run(): qna.py
    assert set(uvicorn_calls.keys()) == {"qna.py"}, (
        f"Expected uvicorn.run() only in qna.py, found in: {set(uvicorn_calls.keys())}\n"
        f"Full detail: {uvicorn_calls}"
    )

    # 4) Exactly two root files may have __name__ == "__main__": qna.py + qna_tray.py
    assert set(name_main_blocks.keys()) == {"qna.py", "qna_tray.py"}, (
        f"Expected __main__ blocks only in qna.py and qna_tray.py, found in: "
        f"{set(name_main_blocks.keys())}\nFull detail: {name_main_blocks}"
    )

    # 5) create_app() must exist in quant_nanggroe/api/app.py (app factory)
    app_factory = REPO_ROOT / "quant_nanggroe" / "api" / "app.py"
    src = app_factory.read_text(encoding="utf-8", errors="replace")
    tree = ast.parse(src)
    create_app_lines = [
        node.lineno
        for node in ast.walk(tree)
        if isinstance(node, ast.FunctionDef) and node.name == "create_app"
    ]
    assert create_app_lines, "create_app() missing from quant_nanggroe/api/app.py"

    print(
        "✓ Entry point invariant PASSED\n"
        f"  def main(): {main_defs}\n"
        f"  uvicorn.run(): {uvicorn_calls}\n"
        f"  __main__ blocks: {name_main_blocks}"
    )


if __name__ == "__main__":
    test_single_entrypoint_invariant()