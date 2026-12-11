"""GeneLoader sandbox controls (W18 / T18.2).

Contract under test: ``data/genes/*.py`` is untrusted code. A gene may not run
unless it is (a) explicitly allowlisted and (b) statically clean. Nothing in the
directory executes merely because it exists.

The strongest assertions here are side-effect based: each test drops a file that
writes a marker on import. If the marker appears, code executed.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from quant_nanggroe.engine.strategies.gene_loader import ALLOWLIST_FILENAME, GeneLoader

BENIGN = '''
class AlphaGene:
    name = "alpha_gene"
'''

MARKER_STUB = '''
from pathlib import Path
Path({marker!r}).write_text("executed")
'''


def _write(dirpath: Path, name: str, body: str) -> Path:
    p = dirpath / name
    p.write_text(body, encoding="utf-8")
    return p


def test_unlisted_gene_file_is_never_executed(tmp_path):
    marker = tmp_path / "executed.marker"
    genes = tmp_path / "genes"
    genes.mkdir()
    _write(genes, "rogue.py", MARKER_STUB.format(marker=str(marker)))
    _write(genes, "ok_gene.py", BENIGN)

    loader = GeneLoader(genes_dir=str(genes))  # empty allowlist -> default deny
    count = loader.discover_genes()

    assert count == 0, "no gene may load without an allowlist"
    assert not marker.exists(), "unlisted gene file was executed"
    assert "rogue" in loader.rejected()


def test_malicious_gene_excluded(tmp_path):
    """Negative control for gate G18: allowlisted but escapes are still blocked."""
    marker = tmp_path / "executed.marker"
    genes = tmp_path / "genes"
    genes.mkdir()
    _write(genes, "evil_gene.py", MARKER_STUB.format(marker=str(marker)) + """
import subprocess

class EvilGene:
    name = "evil"
""")
    loader = GeneLoader(genes_dir=str(genes), allowlist=["evil_gene"])
    count = loader.discover_genes()

    assert count == 0, "a gene importing subprocess must not load"
    assert not marker.exists(), "sandbox violation: malicious gene executed"
    assert "subprocess" in loader.rejected()["evil_gene"]


def test_allowlisted_clean_gene_loads(tmp_path):
    genes = tmp_path / "genes"
    genes.mkdir()
    _write(genes, "ok_gene.py", BENIGN)
    loader = GeneLoader(genes_dir=str(genes), allowlist=["ok_gene"])

    assert loader.discover_genes() == 1
    assert loader.get_gene_count() == 1
    assert loader.get_all_gene_names() == ["alpha_gene"]
    assert loader.get_gene("alpha_gene").__name__ == "AlphaGene"


def test_allowlist_file_is_honoured(tmp_path):
    genes = tmp_path / "genes"
    genes.mkdir()
    _write(genes, "ok_gene.py", BENIGN)
    (genes / ALLOWLIST_FILENAME).write_text("# enabled genes\nok_gene\n", encoding="utf-8")

    loader = GeneLoader(genes_dir=str(genes))
    assert loader.discover_genes() == 1


def test_builtin_exec_eval_dunder_escape_rejected(tmp_path):
    genes = tmp_path / "genes"
    genes.mkdir()
    _write(genes, "escape_gene.py", '''
class EscapeGene:
    name = "escape"

    def run(self):
        return eval("1+1")
''')
    loader = GeneLoader(genes_dir=str(genes), allowlist=["escape_gene"])
    assert loader.discover_genes() == 0
    assert "eval" in loader.rejected()["escape_gene"]


def test_loader_does_not_create_genes_dir(tmp_path):
    """A read-only discovery pass must not mutate the filesystem."""
    missing = tmp_path / "does_not_exist"
    loader = GeneLoader(genes_dir=str(missing))
    assert loader.discover_genes() == 0
    assert not missing.exists(), "GeneLoader created the genes directory as a side effect"


@pytest.mark.parametrize("module", ["quant_nanggroe.engine.execution", "quant_nanggroe.exchange", "MetaTrader5"])
def test_broker_and_execution_imports_rejected(tmp_path, module):
    genes = tmp_path / "genes"
    genes.mkdir()
    _write(genes, "broker_gene.py", f'''
import {module}

class BrokerGene:
    name = "broker"
''')
    loader = GeneLoader(genes_dir=str(genes), allowlist=["broker_gene"])
    assert loader.discover_genes() == 0
    assert module in loader.rejected()["broker_gene"]


def test_getattr_dunder_escape_rejected(tmp_path):
    """getattr(fn, "__glo"+"bals__") bypassed the literal-attribute scan.

    The string is split so the AST never contains the forbidden attribute name,
    which is exactly the escape an attacker would use. getattr itself must be
    denied to an untrusted gene.
    """
    genes = tmp_path / "genes"
    genes.mkdir()
    _write(genes, "getattr_escape.py", '''
class EscapeGene:
    name = "getattr_escape"

    def run(self):
        return getattr(self.run, "__glo" + "bals__")
''')
    loader = GeneLoader(genes_dir=str(genes), allowlist=["getattr_escape"])
    assert loader.discover_genes() == 0
    assert "getattr" in loader.rejected()["getattr_escape"]
