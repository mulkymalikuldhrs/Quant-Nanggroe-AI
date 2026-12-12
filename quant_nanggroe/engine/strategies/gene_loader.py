"""Gene Loader - MUE-X Gene Discovery & Registration.

Default-deny sandbox
--------------------
`data/genes/*.py` is untrusted, self-evolving code: the previous implementation
called `spec.loader.exec_module(mod)` on every file in the directory, so any
dropped file executed with full process privileges and any class it defined
named `*Gene` / `*Strategy` was registered into the live strategy registry.

Now a gene is loaded only when **both** gates pass:

1. It is explicitly allowlisted — ``GeneLoader(allowlist=[...])`` or a
   ``ALLOWLIST`` file inside the genes directory (one module stem per line,
   ``#`` comments ignored). Default allowlist is empty, so nothing loads.
2. Its source passes a static safety scan (:func:`_violations`) *before* any
   module is created: no broker/execution/permission/network/system imports, no
   ``eval``/``exec``/``compile``/``open``/``subprocess``, no dunder-escape
   attribute access.

A file that fails the scan is skipped and logged; it is never executed.
"""
from __future__ import annotations

import ast
import inspect
import logging
from pathlib import Path
from typing import Any, Iterable, Optional

logger = logging.getLogger(__name__)

ALLOWLIST_FILENAME = "ALLOWLIST"

# Importing any of these from a gene is a sandbox escape or an authority breach.
_FORBIDDEN_IMPORTS = frozenset(
    {
        "os", "sys", "subprocess", "shutil", "socket", "ssl", "ctypes",
        "importlib", "imp", "runpy", "pickle", "marshal", "shelve", "dbm",
        "urllib", "requests", "httpx", "aiohttp", "http", "ftplib", "telnetlib",
        "smtplib", "paramiko", "multiprocessing", "threading", "signal",
        "builtins", "gc", "inspect", "pathlib", "tempfile", "glob",
        # QNA authority boundaries — a gene may not reach a broker or the gate.
        "quant_nanggroe.engine.execution", "quant_nanggroe.engine.risk",
        "quant_nanggroe.exchange", "quant_nanggroe.broker",
        "quant_nanggroe.engine.permissions", "quant_nanggroe.api",
        "MetaTrader5", "ccxt",
    }
)
_FORBIDDEN_PREFIXES = (
    "quant_nanggroe.engine.execution", "quant_nanggroe.engine.risk",
    "quant_nanggroe.exchange", "quant_nanggroe.broker",
    "quant_nanggroe.engine.permissions", "quant_nanggroe.api",
)
_FORBIDDEN_CALLS = frozenset(
    {"eval", "exec", "compile", "__import__", "open", "input", "breakpoint",
     "globals", "locals", "vars", "setattr", "delattr", "getattr"}
)
_FORBIDDEN_ATTRS = frozenset(
    {"__globals__", "__builtins__", "__subclasses__", "__bases__", "__mro__",
     "__code__", "__loader__", "__spec__", "__getattribute__", "__dict__",
     "__class__", "__reduce__", "__reduce_ex__"}
)


def _violations(tree: ast.AST) -> list[str]:
    """Return the reasons a parsed gene source must not be executed."""
    out: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                root = alias.name.split(".")[0]
                if alias.name in _FORBIDDEN_IMPORTS or root in _FORBIDDEN_IMPORTS:
                    out.append(f"import {alias.name} (line {node.lineno})")
                elif alias.name.startswith(_FORBIDDEN_PREFIXES):
                    out.append(f"import {alias.name} (line {node.lineno})")
        elif isinstance(node, ast.ImportFrom):
            mod = node.module or ""
            root = mod.split(".")[0]
            if mod in _FORBIDDEN_IMPORTS or root in _FORBIDDEN_IMPORTS:
                out.append(f"from {mod} import ... (line {node.lineno})")
            elif mod.startswith(_FORBIDDEN_PREFIXES):
                out.append(f"from {mod} import ... (line {node.lineno})")
        elif isinstance(node, ast.Call):
            fn = node.func
            if isinstance(fn, ast.Name) and fn.id in _FORBIDDEN_CALLS:
                out.append(f"call to {fn.id}() (line {node.lineno})")
        elif isinstance(node, ast.Attribute):
            if node.attr in _FORBIDDEN_ATTRS:
                out.append(f"attribute access {node.attr} (line {node.lineno})")
    return out


class GeneLoader:
    def __init__(self, genes_dir: Optional[str] = None,
                 allowlist: Optional[Iterable[str]] = None):
        base = Path(__file__).resolve().parent.parent.parent
        self._genes_dir = Path(genes_dir) if genes_dir else (base / "data" / "genes")
        self._allowlist: set[str] = {str(n).strip() for n in (allowlist or ()) if str(n).strip()}
        if not self._allowlist:
            self._allowlist = self._read_allowlist_file()
        self._genes: dict[str, type] = {}
        self._rejected: dict[str, str] = {}
        logger.info("GeneLoader initialized: %s (allowlist=%d)",
                    self._genes_dir, len(self._allowlist))

    def _read_allowlist_file(self) -> set[str]:
        f = self._genes_dir / ALLOWLIST_FILENAME
        if not f.is_file():
            return set()
        names: set[str] = set()
        try:
            for line in f.read_text(encoding="utf-8").splitlines():
                line = line.split("#", 1)[0].strip()
                if line:
                    names.add(line[:-3] if line.endswith(".py") else line)
        except OSError as exc:  # unreadable allowlist => nothing loads
            logger.warning("Gene allowlist unreadable (%s): %s", f, exc)
        return names

    def _safe_to_exec(self, fpath: Path) -> tuple[bool, str]:
        try:
            source = fpath.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError) as exc:
            return False, f"unreadable: {exc}"
        try:
            tree = ast.parse(source, filename=str(fpath))
        except SyntaxError as exc:
            return False, f"syntax error: {exc}"
        problems = _violations(tree)
        if problems:
            return False, "; ".join(problems)
        return True, ""

    def discover_genes(self) -> int:
        if not self._genes_dir.is_dir():
            return 0
        discovered = 0
        for fpath in sorted(self._genes_dir.iterdir()):
            if fpath.suffix != ".py" or fpath.name == "__init__.py":
                continue
            mod_name = fpath.stem
            if mod_name not in self._allowlist:
                self._rejected[mod_name] = "not in allowlist"
                logger.warning("Gene %s skipped: not in allowlist", mod_name)
                continue
            ok, reason = self._safe_to_exec(fpath)
            if not ok:
                self._rejected[mod_name] = reason
                logger.warning("Gene %s rejected by sandbox: %s", mod_name, reason)
                continue
            mod = self._exec(fpath, mod_name)
            if mod is None:
                continue
            for name, obj in inspect.getmembers(mod, inspect.isclass):
                if obj.__module__ != mod.__name__:
                    continue
                if name.endswith("Gene") or name.endswith("Strategy"):
                    snake = "".join(f"_{c.lower()}" if c.isupper() else c for c in name).lstrip("_")
                    self._genes[snake] = obj
                    discovered += 1
        logger.info("Discovered %d MUE-X genes (%d rejected)", discovered, len(self._rejected))
        return discovered

    @staticmethod
    def _exec(fpath: Path, mod_name: str):
        import importlib.util

        spec = importlib.util.spec_from_file_location(mod_name, fpath)
        if not (spec and spec.loader):
            return None
        mod = importlib.util.module_from_spec(spec)
        try:
            spec.loader.exec_module(mod)
        except Exception as exc:
            logger.warning("Skipping gene %s: %s", mod_name, exc)
            return None
        return mod

    def register_all(self) -> int:
        return len(self._genes)

    def get_all_gene_names(self) -> list[str]:
        return list(self._genes.keys())

    def get_gene(self, name: str) -> Optional[type]:
        return self._genes.get(name)

    def get_gene_count(self) -> int:
        return len(self._genes)

    def rejected(self) -> dict[str, str]:
        """Module stem -> rejection reason, for audit."""
        return dict(self._rejected)

    def status(self) -> dict[str, Any]:
        return {
            "genes_dir": str(self._genes_dir),
            "total_genes": len(self._genes),
            "gene_names": list(self._genes.keys()),
            "allowlist": sorted(self._allowlist),
            "rejected": dict(self._rejected),
        }


__all__ = ["GeneLoader"]
