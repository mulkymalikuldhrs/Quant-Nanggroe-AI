"""One audited permission writer, and a closed set around it.

T1.2 removed the self-writing permission map from the paper-trade scripts.
T1.4 adds the single sanctioned writer, ``scripts/promote_strategy.py``. These
tests pin both halves:

* statically: only that script contains a permission-map write site;
* dynamically: the writer re-runs the schema-v2 gate, refuses duplicates and
  unapproved replacements, is a dry run without ``--yes``, and writes
  atomically when approved.

The static detector is deliberately narrow and fail-closed: it flags a direct
write whose path expression mentions ``trading_permission`` or
``permission_path``. A write reached through an unrelated renamed local would
evade it, which is why the runtime gate still denies on its own; this is a
source-level backstop, not the gate.
"""

from __future__ import annotations

import ast
import importlib.util
import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
PAPER_SCRIPTS = sorted((ROOT / "scripts").glob("paper_trade_*.py"))
SCRIPTS = sorted((ROOT / "scripts").glob("*.py"))

_WRITE_MODES = frozenset("wax+")
_PATH_REPLACERS = frozenset({"replace", "rename", "move", "copy", "copyfile"})


def _mentions_target(node: ast.AST) -> bool:
    text = ast.unparse(node).lower()
    return "trading_permission" in text or "permission_path" in text


def _mode_is_write(node: ast.Call, func_name: str) -> bool:
    """Return True when the call opens a file for writing."""
    if func_name == "write_text" or func_name == "write_bytes":
        return True
    if func_name == "open":
        # Builtin open(path, mode). A missing mode defaults to read.
        mode = None
        if isinstance(node.func, ast.Name):
            if len(node.args) >= 2:
                mode = node.args[1]
            for kw in node.keywords:
                if kw.arg == "mode":
                    mode = kw.value
        else:
            # Path.open(mode) has the mode as its first argument.
            if node.args:
                mode = node.args[0]
            for kw in node.keywords:
                if kw.arg == "mode":
                    mode = kw.value
        return isinstance(mode, ast.Constant) and any(
            c in _WRITE_MODES for c in str(mode.value)
        )
    return False


def find_permission_writes(source: str, filename: str = "<string>") -> list[str]:
    """Return human-readable locations of direct permission-map writes."""
    tree = ast.parse(source, filename=filename)
    findings: list[str] = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        func = node.func
        name = func.id if isinstance(func, ast.Name) else getattr(func, "attr", "")
        is_write = _mode_is_write(node, name)
        if name in _PATH_REPLACERS:
            is_write = True

        targets: list[ast.AST] = []
        if isinstance(func, ast.Attribute):
            targets.append(func.value)
        targets.extend(node.args)
        targets.extend(kw.value for kw in node.keywords)

        if is_write and any(_mentions_target(t) for t in targets):
            findings.append(f"{filename}:{node.lineno}: {name}(...) targets permission map")
    return findings


def _load_promote_module():
    path = ROOT / "scripts" / "promote_strategy.py"
    spec = importlib.util.spec_from_file_location("promote_strategy", path)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def _v2_entry(**overrides):
    entry = {
        "oos_profit_factor": 1.42,
        "oos_trades": 260,
        "oos_profit_factor_basis": "net",
        "oos_profit_factor_gross": 1.61,
        "evidence_schema": "v2",
        "wf_refit_per_fold": True,
        "wf_warmup_bars": 50,
        "wf_purge_bars": 50,
        "wf_embargo_bars": 50,
        "deflated_sharpe_ratio": 0.83,
        "pbo": 0.22,
        "trade_list": [{"id": 1, "pnl": 2.5}, {"id": 2, "pnl": -1.0}],
        "measured_at": "2026-11-20T00:00:00+00:00",
    }
    entry.update(overrides)
    return entry


def _write(path: Path, payload) -> Path:
    path.write_text(json.dumps(payload), encoding="utf-8")
    return path


def _map(tmp_path: Path, strategies=None) -> Path:
    return _write(
        tmp_path / "trading_permission.json",
        {"version": 1, "generated": "fixture", "strategies": strategies or {}},
    )


def test_paper_trade_scripts_do_not_write_the_permission_map():
    assert PAPER_SCRIPTS, "no paper_trade_*.py found; the test would be vacuous"
    findings: list[str] = []
    for path in PAPER_SCRIPTS:
        findings.extend(
            find_permission_writes(path.read_text(encoding="utf-8"), str(path))
        )
    assert not findings, "paper scripts write the permission map: " + "; ".join(findings)


def test_only_promote_script_is_a_permission_writer():
    assert SCRIPTS, "no scripts found; the test would be vacuous"
    writers: set[str] = set()
    for path in SCRIPTS:
        if find_permission_writes(path.read_text(encoding="utf-8"), str(path)):
            writers.add(path.name)
    assert writers == {"promote_strategy.py"}, f"unexpected writers: {sorted(writers)}"


@pytest.mark.parametrize(
    "sample",
    [
        'PERMISSION_PATH.write_text("{}", encoding="utf-8")\n',
        'open("data/trading_permission.json", "w").write("{}")\n',
        'os.replace(tmp.name, ROOT / "data" / "trading_permission.json")\n',
        'shutil.move(tmp.name, "data/trading_permission.json")\n',
    ],
)
def test_detector_flags_each_write_pattern(sample):
    assert find_permission_writes(sample, "sample.py")


def test_detector_does_not_flag_a_read():
    sample = 'open("data/trading_permission.json", "r", encoding="utf-8")\n'
    assert find_permission_writes(sample, "sample.py") == []


def test_help_exits_zero():
    result = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "promote_strategy.py"), "--help"],
        cwd=str(ROOT),
        capture_output=True,
        text=True,
        timeout=120,
    )
    assert result.returncode == 0, result.stderr
    assert "--strategy" in result.stdout


def test_dry_run_validates_without_writing(tmp_path, capsys):
    promote = _load_promote_module()
    target = _map(tmp_path)
    before = target.read_text(encoding="utf-8")
    evidence = _write(tmp_path / "evidence.json", _v2_entry())

    code = promote.main(
        ["--strategy", "momentum", "--evidence", str(evidence), "--map", str(target), "--json"]
    )

    assert code == 0
    assert target.read_text(encoding="utf-8") == before
    payload = json.loads(capsys.readouterr().out)
    assert payload["written"] is False
    assert payload["reason"] == "OOS_VALIDATED"


def test_yes_writes_an_entry_the_runtime_gate_accepts(tmp_path):
    from quant_nanggroe.engine.risk.trading_permission import (
        evaluate_permission,
        load_permission,
    )

    promote = _load_promote_module()
    target = _map(tmp_path)
    evidence = _write(tmp_path / "evidence.json", _v2_entry())

    code = promote.main(
        [
            "--strategy",
            "momentum",
            "--evidence",
            str(evidence),
            "--map",
            str(target),
            "--yes",
        ]
    )

    assert code == 0
    payload = json.loads(target.read_text(encoding="utf-8"))
    assert payload["generated"] == "fixture"
    stored = payload["strategies"]["momentum"]
    assert stored["evidence_schema"] == "v2"
    assert stored["source"] == "scripts/promote_strategy.py"
    assert stored["promoted_at"]
    assert "trade_list" not in stored
    assert list(tmp_path.glob(".trading_permission.*")) == []
    assert evaluate_permission(load_permission(target), "momentum").allowed is True


def test_denied_evidence_leaves_map_unchanged(tmp_path, capsys):
    promote = _load_promote_module()
    target = _map(tmp_path)
    before = target.read_text(encoding="utf-8")
    evidence = _write(
        tmp_path / "evidence.json", _v2_entry(oos_profit_factor=1.29)
    )

    code = promote.main(
        ["--strategy", "momentum", "--evidence", str(evidence), "--map", str(target), "--yes"]
    )

    assert code == 1
    assert "OOS_PROFIT_FACTOR_BELOW_THRESHOLD" in capsys.readouterr().err
    assert target.read_text(encoding="utf-8") == before


def test_duplicate_trade_list_is_refused(tmp_path, capsys):
    from quant_nanggroe.engine.risk.trading_permission import trade_list_sha256

    promote = _load_promote_module()
    entry = _v2_entry()
    digest = trade_list_sha256(entry["trade_list"])
    target = _map(
        tmp_path,
        {"other": {"trade_list_sha256": digest, "evidence_schema": "v2"}},
    )
    before = target.read_text(encoding="utf-8")
    evidence = _write(tmp_path / "evidence.json", entry)

    code = promote.main(
        ["--strategy", "momentum", "--evidence", str(evidence), "--map", str(target), "--yes"]
    )

    assert code == 1
    assert "DUPLICATE_TRADE_LIST" in capsys.readouterr().err
    assert target.read_text(encoding="utf-8") == before


def test_withdrawn_trade_list_cannot_be_reused_under_a_new_name(tmp_path, capsys):
    from quant_nanggroe.engine.risk.trading_permission import trade_list_sha256

    promote = _load_promote_module()
    entry = _v2_entry()
    digest = trade_list_sha256(entry["trade_list"])
    target = _write(
        tmp_path / "trading_permission.json",
        {
            "version": 1,
            "generated": "fixture",
            "strategies": {},
            "withdrawn": [
                {"strategy_name": "old", "trade_list_sha256": digest},
            ],
        },
    )
    evidence = _write(tmp_path / "evidence.json", entry)

    code = promote.main(
        ["--strategy", "momentum", "--evidence", str(evidence), "--map", str(target), "--yes"]
    )

    assert code == 1
    assert "DUPLICATE_TRADE_LIST" in capsys.readouterr().err


def test_replacing_an_admitted_strategy_requires_the_flag(tmp_path, capsys):
    promote = _load_promote_module()
    target = _map(tmp_path, {"momentum": {"trade_list_sha256": "b" * 64}})
    evidence = _write(tmp_path / "evidence.json", _v2_entry())

    code = promote.main(
        ["--strategy", "momentum", "--evidence", str(evidence), "--map", str(target), "--yes"]
    )

    assert code == 1
    assert "STRATEGY_ALREADY_ADMITTED" in capsys.readouterr().err

    code = promote.main(
        [
            "--strategy",
            "momentum",
            "--evidence",
            str(evidence),
            "--map",
            str(target),
            "--yes",
            "--replace",
        ]
    )
    assert code == 0


def test_declared_hash_must_match_the_trade_list(tmp_path, capsys):
    promote = _load_promote_module()
    target = _map(tmp_path)
    evidence = _write(
        tmp_path / "evidence.json",
        _v2_entry(trade_list_sha256="c" * 64),
    )

    code = promote.main(
        ["--strategy", "momentum", "--evidence", str(evidence), "--map", str(target), "--yes"]
    )

    assert code == 1
    assert "TRADE_LIST_HASH_MISMATCH" in capsys.readouterr().err


def test_missing_trade_hash_is_refused(tmp_path, capsys):
    promote = _load_promote_module()
    target = _map(tmp_path)
    entry = _v2_entry()
    entry.pop("trade_list")
    evidence = _write(tmp_path / "evidence.json", entry)

    code = promote.main(
        ["--strategy", "momentum", "--evidence", str(evidence), "--map", str(target), "--yes"]
    )

    assert code == 1
    assert "TRADE_LIST_HASH_REQUIRED" in capsys.readouterr().err


def test_evidence_for_another_strategy_is_refused(tmp_path, capsys):
    promote = _load_promote_module()
    target = _map(tmp_path)
    evidence = _write(tmp_path / "evidence.json", _v2_entry(strategy="other"))

    code = promote.main(
        ["--strategy", "momentum", "--evidence", str(evidence), "--map", str(target), "--yes"]
    )

    assert code == 1
    assert "EVIDENCE_OR_MAP_UNREADABLE" in capsys.readouterr().err


def test_cli_symbols_are_canonicalised_and_persisted(tmp_path, capsys):
    promote = _load_promote_module()
    target = _map(tmp_path)
    evidence = _write(tmp_path / "evidence.json", _v2_entry())

    code = promote.main(
        [
            "--strategy",
            "momentum",
            "--evidence",
            str(evidence),
            "--map",
            str(target),
            "--symbols",
            "EUR/USD, gbpusd,EURUSD=X",
            "--yes",
        ]
    )

    assert code == 0
    stored = json.loads(target.read_text(encoding="utf-8"))["strategies"]["momentum"]
    assert stored["symbols"] == ["EURUSD", "GBPUSD"]


def test_cli_symbols_conflicting_with_evidence_are_refused(tmp_path, capsys):
    promote = _load_promote_module()
    target = _map(tmp_path)
    evidence = _write(tmp_path / "evidence.json", _v2_entry(symbols=["EURUSD"]))

    code = promote.main(
        [
            "--strategy",
            "momentum",
            "--evidence",
            str(evidence),
            "--map",
            str(target),
            "--symbols",
            "GBPUSD",
            "--yes",
        ]
    )

    assert code == 1
    assert "SYMBOL_SCOPE_CONFLICT" in capsys.readouterr().err


def test_cli_malformed_symbols_are_refused(tmp_path, capsys):
    promote = _load_promote_module()
    target = _map(tmp_path)
    evidence = _write(tmp_path / "evidence.json", _v2_entry())

    code = promote.main(
        [
            "--strategy",
            "momentum",
            "--evidence",
            str(evidence),
            "--map",
            str(target),
            "--symbols",
            "!!",
            "--yes",
        ]
    )

    assert code == 1
    assert "SYMBOLS_MALFORMED" in capsys.readouterr().err

