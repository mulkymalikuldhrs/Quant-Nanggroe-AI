"""Project-internal phantom IMPORT SYMBOL detection (first-party names).

The phantom gate (`scripts/phantom_gate.py`) wraps a scanner that resolves
MODULE names only. It is therefore structurally blind to the sibling failure:
`from quant_nanggroe.a import b` where the module `quant_nanggroe.a` exists but
never binds `b`. That is not theoretical - `engine/agentic/autonomous.py` did
exactly this with `get_hf_signal`, permanently pinning the hedge-fund bridge
unavailable while every health surface still read healthy.

These tests exercise the static AST check only. Nothing here imports
`quant_nanggroe`, because importing the package opens a LIVE MT5 session on
this host.
"""
from __future__ import annotations

import ast
import importlib.util
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]

# Loaded by file path, NOT via `import phantom_gate`. `scripts/` is not an
# importable package root, so a bare `import phantom_gate` is precisely the
# phantom-module class this repo gates on - the test that verifies the gate
# must not itself commit the offence it detects.
_spec = importlib.util.spec_from_file_location(
    "phantom_gate_under_test", REPO / "scripts" / "phantom_gate.py"
)
phantom_gate = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(phantom_gate)


def _scan(tmp_path: Path, files: dict[str, str], monkeypatch) -> tuple[list[str], list[str]]:
    """Run scan_project_phantoms over a synthetic tree, isolated from the repo.

    Fixtures live in tmp_path only. Writing them inside the repo tree would
    make the real gate scan them on every run and would leave phantom files in
    a tree that is supposed to stay clean.
    """
    for rel, body in files.items():
        p = tmp_path / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(body, encoding="utf-8")

    idx: dict[str, Path] = {}
    for p in sorted(tmp_path.rglob("*.py")):
        parts = list(p.relative_to(tmp_path).parts)
        if parts[-1] == "__init__.py":
            parts = parts[:-1]
        else:
            parts[-1] = parts[-1][:-3]
        idx[".".join(parts)] = p

    # Point the check's module-index discovery at the synthetic tree.
    monkeypatch.setattr(phantom_gate, "REPO", tmp_path)
    monkeypatch.setattr(phantom_gate, "PKG", "quant_nanggroe")
    return phantom_gate.scan_project_phantoms(idx)


TARGET = "class RealThing:\n    pass\n\n\ndef real_function():\n    return 1\n"


def test_detects_first_party_phantom_symbol(tmp_path, monkeypatch):
    """`from <first-party module> import <name>` where <name> is not defined."""
    findings, _ = _scan(tmp_path, {
        "quant_nanggroe/__init__.py": "",
        "quant_nanggroe/bridge.py": TARGET,
        "quant_nanggroe/caller.py": (
            "from quant_nanggroe.bridge import get_hf_signal\n"
        ),
    }, monkeypatch)

    assert findings == ["quant_nanggroe/caller.py:1 quant_nanggroe.bridge.get_hf_signal"]


def test_exact_defect_detected(tmp_path, monkeypatch):
    """The real-world shape: the exact import that broke the bridge."""
    findings, _ = _scan(tmp_path, {
        "quant_nanggroe/__init__.py": "",
        "quant_nanggroe/agents/__init__.py": "",
        "quant_nanggroe/agents/hedge_fund_bridge.py": (
            "class HedgeFundBridge:\n"
            "    def get_signal(self, symbol):\n"
            "        raise RuntimeError('fail closed')\n"
            '\n\n__all__ = ["HedgeFundBridge"]\n'
        ),
        "quant_nanggroe/engine/__init__.py": "",
        "quant_nanggroe/engine/autonomous.py": (
            "try:\n"
            "    from quant_nanggroe.agents.hedge_fund_bridge import "
            "HedgeFundBridge, get_hf_signal\n"
            "except ImportError:\n"
            "    _HAS = False\n"
        ),
    }, monkeypatch)

    assert len(findings) == 1
    assert findings[0].endswith("quant_nanggroe.agents.hedge_fund_bridge.get_hf_signal"), findings


def test_legitimate_import_does_not_fire(tmp_path, monkeypatch):
    """Every name the target really binds must pass silently."""
    findings, _ = _scan(tmp_path, {
        "quant_nanggroe/__init__.py": "",
        "quant_nanggroe/bridge.py": TARGET,
        "quant_nanggroe/caller.py": (
            "from quant_nanggroe.bridge import RealThing, real_function\n"
        ),
    }, monkeypatch)

    assert findings == []


def test_submodule_import_is_legal(tmp_path, monkeypatch):
    """`from pkg import sub` imports a SUBMODULE, not an attribute of __init__."""
    findings, _ = _scan(tmp_path, {
        "quant_nanggroe/__init__.py": "",
        "quant_nanggroe/risk/__init__.py": "",
        "quant_nanggroe/risk/constants.py": "MAX_RISK = 0.02\n",
        "quant_nanggroe/caller.py": "from quant_nanggroe.risk import constants\n",
    }, monkeypatch)

    assert findings == []


def test_name_in_dunder_all_is_legitimate(tmp_path, monkeypatch):
    """A name published via __all__ is a real export even if bound oddly."""
    findings, _ = _scan(tmp_path, {
        "quant_nanggroe/__init__.py": "",
        "quant_nanggroe/bridge.py": "import os as _o\n\n__all__ = [\"alias\"]\n",
        "quant_nanggroe/caller.py": "from quant_nanggroe.bridge import alias\n",
    }, monkeypatch)

    assert findings == []


def test_dynamic_reexport_is_skipped_not_flagged(tmp_path, monkeypatch):
    """PEP 562 __getattr__ can supply any name, so it is unevaluable, not phantom.

    Flagging these would make the gate cry wolf on every lazy-re-export module
    in the repo, and a permanently-red gate gets switched off.
    """
    findings, skipped = _scan(tmp_path, {
        "quant_nanggroe/__init__.py": "",
        "quant_nanggroe/lazy.py": (
            "def __getattr__(name):\n"
            "    return object()\n"
        ),
        "quant_nanggroe/caller.py": "from quant_nanggroe.lazy import whatever\n",
    }, monkeypatch)

    assert findings == []
    assert len(skipped) == 1 and "quant_nanggroe.lazy" in skipped[0]


def test_star_import_target_is_skipped_not_flagged(tmp_path, monkeypatch):
    """`from X import *` can re-export anything, so X is unevaluable."""
    findings, skipped = _scan(tmp_path, {
        "quant_nanggroe/__init__.py": "",
        "quant_nanggroe/re.py": "from json import *\n",
        "quant_nanggroe/caller.py": "from quant_nanggroe.re import loads\n",
    }, monkeypatch)

    assert findings == []
    assert len(skipped) == 1


def test_third_party_and_relative_imports_out_of_scope(tmp_path, monkeypatch):
    """This check covers first-party absolute imports only."""
    findings, _ = _scan(tmp_path, {
        "quant_nanggroe/__init__.py": "",
        "quant_nanggroe/pkg/__init__.py": "PRESENT = 1\n",
        "quant_nanggroe/caller.py": (
            "from json import nonexistent_third_party_thing\n"
            "import os\n"
            "from . import sibling\n"
            "from .pkg import PRESENT\n"
        ),
    }, monkeypatch)

    assert findings == []


def test_real_repo_has_no_new_phantom_after_fix():
    """The shipped defect must NOT appear as a finding any more.

    This is the regression that matters: before the fix,
    `autonomous.py:214 from ...hedge_fund_bridge import get_hf_signal` was a
    finding. It must stay fixed, so this asserts absence, not presence.
    """
    findings, _ = phantom_gate.scan_project_phantoms()
    offenders = [f for f in findings if "get_hf_signal" in f]
    assert offenders == [], f"phantom symbol reintroduced: {offenders}"


def test_scanner_is_static_only():
    """The check must never import project code (importing opens MT5).

    Asserted on the AST's call/import NODES, not on substrings: a textual
    search for "eval" matches the word "evaluated" in a docstring and would
    pass or fail for reasons unrelated to what the test is claiming.
    """
    src = (REPO / "scripts" / "phantom_gate.py").read_text(encoding="utf-8")
    tree = ast.parse(src)

    fn = next(n for n in tree.body
              if isinstance(n, ast.FunctionDef) and n.name == "scan_project_phantoms")

    called: set[str] = set()
    for node in ast.walk(fn):
        if isinstance(node, ast.Call):
            f = node.func
            if isinstance(f, ast.Name):
                called.add(f.id)
            elif isinstance(f, ast.Attribute):
                called.add(f.attr)

    for forbidden in ("import_module", "__import__", "exec", "eval", "subprocess"):
        assert forbidden not in called, f"scan_project_phantoms calls {forbidden}"

    # And it must not import importlib anywhere to resolve first-party modules.
    imported: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported.update(a.name.split(".")[0] for a in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            imported.add(node.module.split(".")[0])
    assert "importlib" not in imported, "gate must resolve modules statically, not via importlib"