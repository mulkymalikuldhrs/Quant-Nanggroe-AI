"""Tests for categorized logging, retention, export, follow, and redaction."""

from __future__ import annotations

import logging
import tarfile
import uuid
from datetime import datetime, timezone
from pathlib import Path

import pytest

from qna import run_logs_cli
from quant_nanggroe.observability import categorized_logging as clog
from quant_nanggroe.observability.categorized_logging import (
    LogCategoryError,
    cleanup_logs,
    configure_logging,
    export_logs,
    follow_logs,
    get_logger,
    log_path,
    normalize_category,
    read_recent_logs,
    reset_logging,
)


@pytest.fixture
def log_root(tmp_path, monkeypatch):
    root = tmp_path / "logs"
    monkeypatch.setenv(clog.LOG_DIR_ENV, str(root))
    monkeypatch.setenv(clog.EXPORT_ON_TIMEOUT_ENV, "0")
    logging.getLogger().setLevel(logging.DEBUG)
    configure_logging(root=root, force=True)
    yield root
    reset_logging()


def test_category_path_traversal_is_rejected():
    for bad in ("../escape", "/absolute", "ui/../x", "ui\\button", "ui//button", "UI/Button", ""):
        with pytest.raises(LogCategoryError):
            normalize_category(bad)


def test_status_must_be_known():
    with pytest.raises(LogCategoryError):
        clog.normalize_status("SUCCESS")
    assert clog.normalize_status("ok") == "OK"


def test_ok_and_error_write_daily_files(log_root):
    log = get_logger("ui/button")
    log.ok("clicked", component="buy")
    log.error("click failed", component="buy")

    day = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    ok_file = log_root / "ui/button/OK" / f"{day}.log"
    err_file = log_root / "ui/button/ERROR" / f"{day}.log"
    assert ok_file.is_file()
    assert err_file.is_file()
    assert "[OK] ui/button clicked" in ok_file.read_text(encoding="utf-8")
    assert "[ERROR] ui/button click failed" in err_file.read_text(encoding="utf-8")


def test_existing_stdlib_loggers_are_routed(log_root):
    logging.getLogger("quant_nanggroe.engine.risk.drawdown").info("tick")
    day = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    path = log_root / "backend/engine/risk/drawdown/INFO" / f"{day}.log"
    assert path.is_file()
    assert "tick" in path.read_text(encoding="utf-8")


def test_retention_deletes_only_old_logs_inside_root(log_root, tmp_path):
    old = log_root / "backend/old/OK/2020-01-01.log"
    new = log_root / "backend/new/OK/2026-12-04.log"
    outside = tmp_path / "outside.log"
    keep = log_root / "keep.txt"
    for path in (old, new, outside, keep):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("x", encoding="utf-8")

    removed = cleanup_logs(
        log_root,
        retention_days=30,
        now=datetime(2026, 12, 4, tzinfo=timezone.utc),
    )

    assert old in removed
    assert not old.exists()
    assert new.exists()
    assert outside.exists()
    assert keep.exists()


def test_export_archive_has_categories_and_no_exports_recursion(log_root):
    day = "2026-12-04"
    target = log_root / "backend/strategies/ERROR" / f"{day}.log"
    target.parent.mkdir(parents=True)
    target.write_text("boom\n", encoding="utf-8")

    archive = export_logs(log_root, day=day)

    assert archive.is_file()
    with tarfile.open(archive, "r:gz") as tar:
        names = tar.getnames()
    assert "backend/strategies/ERROR/2026-12-04.log" in names
    assert all("exports" not in name for name in names)


def test_export_refuses_output_outside_exports(log_root, tmp_path):
    day = "2026-12-04"
    path = log_root / "ui/page/OK" / f"{day}.log"
    path.parent.mkdir(parents=True)
    path.write_text("ok\n", encoding="utf-8")
    with pytest.raises(LogCategoryError):
        export_logs(log_root, day=day, output=tmp_path / "escape.tar.gz")


def test_read_recent_logs_returns_tail_and_honours_filters(log_root):
    log = get_logger("ui/reader")
    for index in range(6):
        log.ok(f"line {index}")
    log.error("boom")

    everything = read_recent_logs(log_root, limit=3)
    assert everything["source"] == "categorized"
    assert everything["files"] >= 1
    assert everything["truncated"] is True
    assert len(everything["lines"]) == 3
    assert "boom" in everything["lines"][-1]

    errors = read_recent_logs(log_root, limit=10, status="ERROR")
    assert all("boom" in line for line in errors["lines"])
    assert not any("line 0" in line for line in errors["lines"])

    missing = read_recent_logs(log_root, category="ui/does-not-exist")
    assert missing["lines"] == []
    assert missing["files"] == 0

    with pytest.raises(LogCategoryError):
        read_recent_logs(log_root, category="../escape")


def test_follow_once_filters_and_missing_match_exits_zero(log_root, capsys):
    log = get_logger("ui/page")
    log.ok("rendered")
    log.error("render failed")

    assert follow_logs(log_root, status="ERROR", once=True) == 0
    out = capsys.readouterr().out
    assert "render failed" in out
    assert "rendered" not in out

    assert follow_logs(log_root, category="ui/does-not-exist", once=True) == 0
    assert capsys.readouterr().out == ""


def test_secrets_are_redacted_before_disk(log_root):
    get_logger("backend/auth").error(
        "login failed api_key=abcdefghijklmnopqrstuvwx for a@b.com"
    )
    day = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    text = (log_root / "backend/auth/ERROR" / f"{day}.log").read_text(encoding="utf-8")
    assert "sk-" not in text
    assert "abcdefghijklmnopqrstuvwx" not in text
    assert "a@b.com" not in text
    assert "[REDACTED_API_KEY]" in text
    assert "[REDACTED_EMAIL]" in text


def test_timeout_triggers_one_export(log_root, monkeypatch):
    monkeypatch.setenv(clog.EXPORT_ON_TIMEOUT_ENV, "1")
    clog._LAST_TIMEOUT_EXPORT.clear()
    category = f"backend/timeout-{uuid.uuid4().hex[:8]}"
    get_logger(category).timeout("request stalled", 2.5)
    archives = list((log_root / "exports").glob("*.tar.gz"))
    assert len(archives) == 1


def test_daily_export_archives_previous_day_once(log_root):
    target = log_root / "backend/strategies/OK" / "2026-12-03.log"
    target.parent.mkdir(parents=True)
    target.write_text("yesterday\n", encoding="utf-8")

    archive = clog._maybe_export_daily(
        log_root, now=datetime(2026, 12, 4, tzinfo=timezone.utc)
    )

    assert archive is not None and archive.is_file()
    assert archive.name == "qna-logs-daily-2026-12-03.tar.gz"
    assert clog._maybe_export_daily(
        log_root, now=datetime(2026, 12, 4, tzinfo=timezone.utc)
    ) is None


def test_logs_cli_export_and_follow(log_root, capsys):
    day = "2026-12-04"
    path = log_root / "backend/strategies/OK" / f"{day}.log"
    path.parent.mkdir(parents=True)
    path.write_text("2026-12-04T00:00:00Z [OK] backend/strategies ran\n", encoding="utf-8")

    assert run_logs_cli(["export", "--date", day]) == 0
    printed = capsys.readouterr().out.strip()
    assert printed.endswith(".tar.gz")
    assert Path(printed).is_file()

    assert run_logs_cli(["--follow", "--once", "--category", "backend/strategies"]) == 0
    assert "backend/strategies ran" in capsys.readouterr().out


def test_log_path_stays_under_root(tmp_path):
    path = log_path("ui/page", "OK", "2026-12-04", root=tmp_path)
    assert path.is_relative_to(tmp_path.resolve())
