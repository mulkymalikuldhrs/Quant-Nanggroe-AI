"""P1-14: Windows credentials ACL must fail closed and precede secret writes."""

from __future__ import annotations

import json
from types import SimpleNamespace

import pytest

from quant_nanggroe.api.routes import credentials


def test_acl_command_grants_only_owner_system_admins(monkeypatch):
    calls = []
    monkeypatch.setenv("USERNAME", "qna-user")
    monkeypatch.setattr(
        credentials.subprocess,
        "run",
        lambda args, **kwargs: calls.append(args)
        or SimpleNamespace(returncode=0, stdout="", stderr=""),
    )

    credentials._restrict_windows_acl(
        credentials.Path(__file__).resolve().parents[1] / "config" / "credentials.json"
    )

    assert calls
    args = calls[0]
    assert args[0] == "icacls"
    assert "/inheritance:r" in args
    assert "qna-user:(F)" in args
    assert "*S-1-5-18:(F)" in args
    assert "*S-1-5-32-544:(F)" in args


def test_acl_refusal_raises(monkeypatch):
    monkeypatch.setenv("USERNAME", "qna-user")
    monkeypatch.setattr(
        credentials.subprocess,
        "run",
        lambda args, **kwargs: SimpleNamespace(returncode=5, stdout="", stderr="denied"),
    )

    with pytest.raises(OSError, match="denied"):
        credentials._restrict_windows_acl(
            credentials.Path(__file__).resolve().parents[1] / "config" / "credentials.json"
        )


def _wire_windows_save(tmp_path, monkeypatch):
    target = tmp_path / "config" / "credentials.json"
    monkeypatch.setattr(credentials, "_cred_path", lambda: target)
    monkeypatch.setattr(credentials.os, "name", "nt")
    monkeypatch.setattr(credentials, "_restrict_windows_acl", lambda path: None)
    return target


def test_windows_save_restricts_before_write_and_replaces(tmp_path, monkeypatch):
    target = _wire_windows_save(tmp_path, monkeypatch)
    restricted = []
    monkeypatch.setattr(
        credentials, "_restrict_windows_acl", lambda path: restricted.append(path)
    )

    credentials._save({"brokers": [{"login": 1, "password": "secret"}]})

    # Directory first, then the empty temp file, then the final replace.
    assert restricted[0] == target.parent
    assert restricted[1].name.startswith(".credentials.json.")
    assert target.exists()
    assert json.loads(target.read_text(encoding="utf-8"))["brokers"][0]["password"] == "secret"
    assert list(target.parent.glob("*.tmp")) == []


def test_windows_acl_failure_preserves_previous_file_and_leaves_no_temp(tmp_path, monkeypatch):
    target = _wire_windows_save(tmp_path, monkeypatch)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text('{"old": true}', encoding="utf-8")
    state = {"calls": 0}

    def refuse(path):
        state["calls"] += 1
        if state["calls"] == 2:  # directory ok, temp file refused
            raise OSError("icacls denied")

    monkeypatch.setattr(credentials, "_restrict_windows_acl", refuse)

    with pytest.raises(OSError, match="icacls denied"):
        credentials._save({"new": "secret"})

    assert json.loads(target.read_text(encoding="utf-8")) == {"old": True}
    assert list(target.parent.glob("*.tmp")) == []
