"""Tests for the Windows operations scripts (P1-20/P1-21).

These tests are deliberately subprocess-based: the scripts are the product,
and the point is that they work from a clean shell on Windows. Nothing here
registers a scheduled task, touches ``data/kill_switch_state.json``, or opens
a broker terminal.
"""
from __future__ import annotations

import hashlib
import importlib.util
import json
import os
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import time
import zipfile
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
DRILL = REPO / "scripts" / "kill_switch_drill.py"
WATCHDOG = REPO / "scripts" / "qna-watchdog.ps1"
INSTALLER = REPO / "scripts" / "install_windows_tasks.ps1"
POWERSHELL = shutil.which("powershell") or shutil.which("powershell.exe")
DEAD_PID = 99999999


def _base_env() -> dict[str, str]:
    env = dict(os.environ)
    for key in ("QNA_LIVE_TRADING", "QNA_TRADING_ENABLED", "QNA_MT5X_ENABLED"):
        env.pop(key, None)
    env["PYTHONPATH"] = str(REPO)
    return env


def _run(
    args: list[str],
    *,
    env: dict[str, str] | None = None,
    timeout: int = 300,
    cwd: Path | None = None,
):
    merged = _base_env()
    if env:
        merged.update(env)
    return subprocess.run(
        args,
        cwd=str(cwd or REPO),
        env=merged,
        capture_output=True,
        text=True,
        timeout=timeout,
    )


def _ps(*args: str, env: dict[str, str] | None = None, timeout: int = 180):
    if POWERSHELL is None:
        pytest.skip("Windows PowerShell is not available")
    command = [
        POWERSHELL,
        "-NoProfile",
        "-NonInteractive",
        "-ExecutionPolicy",
        "Bypass",
        "-File",
    ]
    command.extend(args)
    return _run(command, env=env, timeout=timeout)


@pytest.fixture()
def project_root() -> Path:
    """A no-spaces temp root under the repo for cmd.exe argument handling."""
    parent = REPO / "tests" / ".tmp_windows_ops"
    parent.mkdir(exist_ok=True)
    root = Path(tempfile.mkdtemp(prefix="case_", dir=str(parent)))
    try:
        yield root
    finally:
        shutil.rmtree(root, ignore_errors=True)


def _write_project(root: Path, *, daemon_pid: int, kill_switch: dict | None = None) -> None:
    state = root / "paper_state"
    state.mkdir(parents=True, exist_ok=True)
    (state / "daemon.pid").write_text(str(daemon_pid), encoding="utf-8")
    (state / "state.json").write_text("{}", encoding="utf-8")
    data = root / "data"
    data.mkdir(parents=True, exist_ok=True)
    snapshot = kill_switch or {"global": {"status": "inactive"}, "accounts": {}}
    (data / "kill_switch_state.json").write_text(json.dumps(snapshot), encoding="utf-8")


def _write_marker_launcher(root: Path) -> tuple[Path, Path]:
    marker = root / "launched.txt"
    launcher = root / "launcher.cmd"
    launcher.write_text(
        "@echo off\r\n"
        '>"%MARKER%" echo live=%QNA_LIVE_TRADING%\r\n'
        '>>"%MARKER%" echo enabled=%QNA_TRADING_ENABLED%\r\n',
        encoding="ascii",
    )
    return launcher, marker


def _wait_for(
    path: Path, timeout: float = 10.0, *, contains: str | None = None
) -> bool:
    """Wait for a file, and optionally for an asynchronously appended marker."""
    deadline = time.time() + timeout
    while time.time() < deadline:
        if path.exists():
            if contains is None:
                return True
            try:
                if contains in path.read_text(encoding="utf-8"):
                    return True
            except OSError:
                pass
        time.sleep(0.1)
    if not path.exists():
        return False
    return contains is None or contains in path.read_text(encoding="utf-8")


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_kill_switch_drill_passes_in_isolation():
    result = _run([sys.executable, str(DRILL)])
    assert result.returncode == 0, result.stdout + result.stderr
    assert "DRILL PASSED" in result.stdout
    assert "DRILL FAILED" not in result.stdout


def test_drill_ignores_hostile_env_and_leaves_sentinels_untouched(tmp_path):
    sentinel_state = tmp_path / "prod_state.json"
    sentinel_audit = tmp_path / "prod_audit.jsonl"
    sentinel_state.write_text(
        json.dumps(
            {
                "global": {"status": "active", "current_level": "level_3"},
                "accounts": {},
            }
        ),
        encoding="utf-8",
    )
    sentinel_audit.write_text('{"event": "sentinel"}\n', encoding="utf-8")
    state_hash = _sha256(sentinel_state)
    audit_hash = _sha256(sentinel_audit)
    canonical = REPO / "data" / "kill_switch_state.json"
    canonical_hash = _sha256(canonical) if canonical.is_file() else None

    result = _run(
        [sys.executable, str(DRILL)],
        env={
            "QNA_KILL_SWITCH_STATE_FILE": str(sentinel_state),
            "QNA_KILL_SWITCH_AUDIT_LOG": str(sentinel_audit),
            "QNA_LIVE_TRADING": "1",
            "QNA_TRADING_ENABLED": "true",
            "QNA_MT5X_ENABLED": "1",
        },
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert _sha256(sentinel_state) == state_hash
    assert _sha256(sentinel_audit) == audit_hash
    if canonical_hash is not None:
        assert _sha256(canonical) == canonical_hash


def test_drill_never_imports_metatrader5(project_root):
    fake_dir = project_root / "fake_mt5"
    fake_dir.mkdir()
    marker = project_root / "mt5_imported.marker"
    (fake_dir / "MetaTrader5.py").write_text(
        "from pathlib import Path\n"
        f"Path({str(marker)!r}).write_text('imported', encoding='utf-8')\n",
        encoding="utf-8",
    )
    env = {"PYTHONPATH": str(fake_dir) + os.pathsep + str(REPO)}
    result = _run([sys.executable, str(DRILL)], env=env)
    assert result.returncode == 0, result.stdout + result.stderr
    assert not marker.exists(), "drill imported MetaTrader5 despite the dead module"


def _load_drill():
    spec = importlib.util.spec_from_file_location("qna_kill_switch_drill", DRILL)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def _state(global_entry: dict, accounts: dict | None = None) -> dict:
    return {"version": 2, "global": global_entry, "accounts": accounts or {}}


def test_production_state_verifier_fails_closed(tmp_path):
    drill = _load_drill()
    check = drill.production_state_issues

    missing = tmp_path / "missing.json"
    assert check(missing), "missing state file must not verify as inactive"

    malformed = tmp_path / "malformed.json"
    malformed.write_text("{not json", encoding="utf-8")
    assert check(malformed)

    empty = tmp_path / "empty.json"
    empty.write_text("", encoding="utf-8")
    assert check(empty)

    no_status = tmp_path / "no_status.json"
    no_status.write_text(json.dumps({"version": 2, "global": {}, "accounts": {}}), encoding="utf-8")
    assert any("status" in issue for issue in check(no_status))

    good = tmp_path / "good.json"
    good.write_text(
        json.dumps(_state({"status": "inactive", "current_level": "none"})),
        encoding="utf-8",
    )
    assert check(good) == []

    account_halt = tmp_path / "account_halt.json"
    account_halt.write_text(
        json.dumps(
            _state(
                {"status": "inactive", "current_level": "none"},
                {"111": {"status": "active", "current_level": "level_2"}},
            )
        ),
        encoding="utf-8",
    )
    issues = check(account_halt)
    assert any("account 111" in issue for issue in issues), issues

    legacy = tmp_path / "legacy.json"
    legacy.write_text(json.dumps({"status": "active", "current_level": "level_3"}), encoding="utf-8")
    assert any("global" in issue for issue in check(legacy))


def test_verify_prod_inactive_resolves_repo_root_not_cwd(tmp_path):
    # The assertion under test is path resolution: the drill must read
    # REPO/data/kill_switch_state.json regardless of the caller's cwd. The
    # repository may legitimately hold a live halt, so accept either verdict,
    # but require it to name the repo-root path.
    prod = REPO / "data" / "kill_switch_state.json"
    halted = bool(_load_drill().production_state_issues(prod))
    result = _run([sys.executable, str(DRILL), "--verify-prod-inactive"], cwd=tmp_path)
    output = result.stdout + result.stderr
    if halted:
        assert result.returncode == 1, output
        assert f"NOT VERIFIED — {prod}" in result.stdout, output
        assert "DRILL FAILED" in result.stdout, output
    else:
        assert result.returncode == 0, output
        assert f"inactive — {prod}" in result.stdout, output
        assert "DRILL PASSED" in result.stdout, output


def test_watchdog_handles_empty_pid_file(project_root):
    _write_project(project_root, daemon_pid=os.getpid())
    (project_root / "paper_state" / "daemon.pid").write_text("", encoding="utf-8")
    result = _ps(str(WATCHDOG), "-ProjectRoot", str(project_root))
    assert result.returncode == 1, result.stdout + result.stderr
    assert "CRITICAL daemon_down" in result.stdout
    assert "WATCHDOG_STATUS=degraded" in result.stdout
    assert "Unhandled" not in result.stderr


def test_watchdog_treats_empty_or_schemaless_kill_switch_as_unreadable(project_root):
    for content in ("", "{}", '{"accounts": {}}'):
        _write_project(project_root, daemon_pid=os.getpid())
        (project_root / "data" / "kill_switch_state.json").write_text(content, encoding="utf-8")
        result = _ps(str(WATCHDOG), "-ProjectRoot", str(project_root))
        assert result.returncode == 2, (content, result.stdout + result.stderr)
        assert "kill_switch_unreadable" in result.stdout
        assert "WATCHDOG_STATUS=halted" in result.stdout
        assert "Unhandled" not in result.stderr


def test_watchdog_honors_legacy_flat_kill_switch(project_root):
    _write_project(project_root, daemon_pid=os.getpid())
    (project_root / "data" / "kill_switch_state.json").write_text(
        json.dumps({"status": "active", "current_level": "level_2"}), encoding="utf-8"
    )
    result = _ps(str(WATCHDOG), "-ProjectRoot", str(project_root))
    assert result.returncode == 2, result.stdout + result.stderr
    assert "kill_switch_active" in result.stdout
    assert "global" in result.stdout


def test_watchdog_reports_healthy(project_root):
    _write_project(project_root, daemon_pid=os.getpid())
    log = project_root / "logs" / "watchdog.log"
    result = _ps(
        str(WATCHDOG),
        "-ProjectRoot",
        str(project_root),
        "-LogPath",
        str(log),
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert "WATCHDOG_STATUS=healthy" in result.stdout
    assert "CRITICAL" not in result.stdout


def test_watchdog_detects_dead_daemon(project_root):
    _write_project(project_root, daemon_pid=DEAD_PID)
    result = _ps(str(WATCHDOG), "-ProjectRoot", str(project_root))
    assert result.returncode == 1, result.stdout + result.stderr
    assert "CRITICAL daemon_down" in result.stdout
    assert "WATCHDOG_STATUS=degraded" in result.stdout


def test_watchdog_refuses_restart_under_live_env(project_root):
    _write_project(project_root, daemon_pid=DEAD_PID)
    launcher, marker = _write_marker_launcher(project_root)
    result = _ps(
        str(WATCHDOG),
        "-ProjectRoot",
        str(project_root),
        "-EnableRestart",
        "-LauncherPath",
        str(launcher),
        env={"QNA_LIVE_TRADING": "1", "MARKER": str(marker)},
    )
    assert result.returncode == 1, result.stdout + result.stderr
    assert "RESTART_REFUSED live-trading-env" in result.stdout
    assert not _wait_for(marker, timeout=2.0)


def test_watchdog_refuses_restart_while_kill_switch_halted(project_root):
    _write_project(
        project_root,
        daemon_pid=DEAD_PID,
        kill_switch={"global": {"status": "active", "current_level": "level_3"}, "accounts": {}},
    )
    launcher, marker = _write_marker_launcher(project_root)
    result = _ps(
        str(WATCHDOG),
        "-ProjectRoot",
        str(project_root),
        "-EnableRestart",
        "-LauncherPath",
        str(launcher),
        env={"MARKER": str(marker)},
    )
    assert result.returncode == 2, result.stdout + result.stderr
    assert "WATCHDOG_STATUS=halted" in result.stdout
    assert "RESTART_REFUSED kill-switch-active" in result.stdout
    assert not _wait_for(marker, timeout=2.0)


def test_watchdog_restart_forces_child_live_flags_to_zero(project_root):
    _write_project(project_root, daemon_pid=DEAD_PID)
    (project_root / ".env").write_text(
        "QNA_LIVE_TRADING=1\nQNA_TRADING_ENABLED=true\n", encoding="utf-8"
    )
    launcher, marker = _write_marker_launcher(project_root)
    log = project_root / "logs" / "watchdog.log"
    result = _ps(
        str(WATCHDOG),
        "-ProjectRoot",
        str(project_root),
        "-LogPath",
        str(log),
        "-EnableRestart",
        "-LauncherPath",
        str(launcher),
        env={"MARKER": str(marker)},
    )
    assert result.returncode == 1, result.stdout + result.stderr
    assert "RESTART_LAUNCHED" in result.stdout
    assert _wait_for(marker, contains="enabled=false"), (
        "dummy launcher did not inherit both forced-off trading flags"
    )
    text = marker.read_text(encoding="utf-8")
    assert "live=0" in text, text
    assert "enabled=false" in text, text
    history = project_root / "logs" / "watchdog-restarts.json"
    assert history.is_file()
    assert len(json.loads(history.read_text(encoding="utf-8"))) == 1


def test_backup_contains_canonical_journal_and_excludes_secrets(project_root):
    canonical = project_root / "quant_nanggroe" / "data" / "qna_trade_journal.db"
    canonical.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(canonical) as conn:
        conn.execute("CREATE TABLE trades (id INTEGER PRIMARY KEY, symbol TEXT)")
        conn.execute("INSERT INTO trades (symbol) VALUES ('EURUSD')")
    (project_root / "data").mkdir(parents=True, exist_ok=True)
    (project_root / "data" / "qna_trade_journal.db").write_bytes(b"")
    with sqlite3.connect(project_root / "data" / "agentic.db") as conn:
        conn.execute("CREATE TABLE events (id INTEGER PRIMARY KEY)")
    (project_root / "config").mkdir()
    (project_root / "config" / "app.yaml").write_text("ok: true\n", encoding="utf-8")
    (project_root / "config" / "mt5_accounts.yaml").write_text(
        "accounts:\n  demo:\n    password: ${QNA_MT5_PASSWORD}\n", encoding="utf-8"
    )
    (project_root / "config" / "credentials.json").write_text("{}", encoding="utf-8")
    (project_root / "config" / "server.pem").write_text("secret", encoding="utf-8")
    (project_root / ".env").write_text("SECRET=1\n", encoding="utf-8")
    old = project_root / "backups" / "windows" / "qna-backup-20000101-000000.zip"
    old.parent.mkdir(parents=True, exist_ok=True)
    old.write_bytes(b"old")
    (old.parent / "qna-backup-20000102-000000.zip").write_bytes(b"old2")

    result = _ps(
        str(INSTALLER),
        "-RunBackup",
        "-ProjectRoot",
        str(project_root),
        "-BackupKeep",
        "2",
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert "BACKUP_OK" in result.stdout
    zips = sorted((project_root / "backups" / "windows").glob("qna-backup-*.zip"))
    assert len(zips) == 2, [p.name for p in zips]
    latest = max(zips, key=lambda p: p.stat().st_mtime)
    with zipfile.ZipFile(latest) as archive:
        names = set(archive.namelist())
        assert "quant_nanggroe/data/qna_trade_journal.db" in names
        assert "data/agentic.db" in names
        assert "data/qna_trade_journal.db" not in names, "zero-byte decoy was backed up"
        assert "config/app.yaml" in names
        assert "config/mt5_accounts.yaml" not in names
        assert all("accounts" not in name.lower() for name in names)
        assert "config/credentials.json" not in names
        assert "config/server.pem" not in names
        assert all(".env" not in name for name in names)

        extracted = project_root / "extracted-journal.db"
        extracted.write_bytes(archive.read("quant_nanggroe/data/qna_trade_journal.db"))
    with sqlite3.connect(extracted) as conn:
        assert conn.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        assert conn.execute("SELECT count(*) FROM trades").fetchone()[0] == 1


def test_installer_dry_run_registers_nothing():
    if POWERSHELL is None:
        pytest.skip("Windows PowerShell is not available")
    before = _scheduled_task_state()
    result = _ps(str(INSTALLER), "-DryRun", "-ProjectRoot", str(REPO))
    assert result.returncode == 0, result.stdout + result.stderr
    assert "DRY RUN" in result.stdout
    assert "QNA-Backup" in result.stdout
    assert "QNA-Watchdog" in result.stdout
    assert "daily at" in result.stdout
    assert "every 5 minutes" in result.stdout
    assert _scheduled_task_state() == before


def _scheduled_task_state() -> dict[str, bool]:
    command = [
        POWERSHELL,
        "-NoProfile",
        "-NonInteractive",
        "-Command",
        (
            "foreach ($n in @('QNA-Backup','QNA-Watchdog')) { "
            "if (Get-ScheduledTask -TaskName $n -ErrorAction SilentlyContinue) "
            "{ Write-Output ($n + '=1') } else { Write-Output ($n + '=0') } }"
        ),
    ]
    result = subprocess.run(
        command,
        cwd=str(REPO),
        capture_output=True,
        text=True,
        timeout=60,
    )
    if result.returncode != 0:
        pytest.skip(f"Get-ScheduledTask unavailable: {result.stderr}")
    state: dict[str, bool] = {}
    for line in result.stdout.splitlines():
        if "=" in line:
            name, value = line.strip().split("=", 1)
            state[name] = value == "1"
    return state


def _load_python_watchdog():
    path = REPO / "scripts" / "qna-watchdog.py"
    spec = importlib.util.spec_from_file_location("qna_watchdog_script", path)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def test_pid_alive_probe_does_not_terminate_current_process():
    wd = _load_python_watchdog()
    assert wd._pid_alive(os.getpid()) is True
    assert wd._pid_alive(os.getpid()) is True


def test_pid_alive_rejects_nonexistent_pid():
    wd = _load_python_watchdog()
    assert wd._pid_alive(DEAD_PID) is False
