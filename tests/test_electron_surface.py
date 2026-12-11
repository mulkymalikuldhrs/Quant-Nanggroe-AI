"""The legacy Electron view may not fabricate state or start the trading loop.

It previously answered /api/status, /api/pnl, /api/risk, /api/lers with
hard-coded numbers, answered /api/trade with a fabricated "executed" order id,
and spawned `qna.py daemon` the moment the server started listening. Each is a
truthfulness or fail-closed violation independent of whether the renderer is
currently buildable.
"""
from __future__ import annotations

from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SERVER = ROOT / "electron-app" / "server.js"
MAIN = ROOT / "electron-app" / "main.js"
PKG = ROOT / "electron-app" / "package.json"


def test_electron_server_does_not_serve_fabricated_numbers():
    src = SERVER.read_text(encoding="utf-8")
    for literal in ("12450", "342.18", "1250.00", "0.67", "SHORT_CANDIDATE"):
        assert literal not in src, f"fabricated value {literal!r} remains in server.js"


def test_electron_server_refuses_writes():
    src = SERVER.read_text(encoding="utf-8")
    assert "405" in src, "server.js must refuse non-read methods explicitly"
    assert "read_only_surface" in src
    assert "orderId" not in src
    assert 'status: "executed"' not in src


def test_electron_view_never_starts_the_daemon():
    for path in (SERVER, MAIN):
        src = path.read_text(encoding="utf-8")
        assert "child_process" not in src, f"{path.name} imports a process spawner"
        assert "startDaemon" not in src
        assert "startPythonDaemon" not in src
    pkg = PKG.read_text(encoding="utf-8")
    assert "qna.py daemon" not in pkg, "package.json script starts the daemon"


@pytest.mark.parametrize("name", ["server.js", "main.js"])
def test_electron_sources_parse_as_javascript(name):
    node = pytest.importorskip("shutil").which("node")
    if not node:
        pytest.skip("node not installed")
    import subprocess

    path = ROOT / "electron-app" / name
    proc = subprocess.run(
        [node, "--check", str(path)], capture_output=True, text=True, timeout=30
    )
    assert proc.returncode == 0, proc.stderr
