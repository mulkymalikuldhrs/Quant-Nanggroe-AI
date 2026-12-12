"""RISK-CEIL-001: an unsigned weekly P&L override cannot change risk state."""

from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace

from quant_nanggroe.engine.risk.manager import _resolve_weekly_pnl


def _write_override(path: Path, weekly_pnl: object) -> None:
    path.write_text(
        json.dumps(
            {
                "weekly_pnl": weekly_pnl,
                "until": "2099-01-01T00:00:00+07:00",
                "reason": "hand-written",
            }
        ),
        encoding="utf-8",
    )


def test_unsigned_override_cannot_erase_weekly_loss(tmp_path: Path) -> None:
    override = tmp_path / "weekly_override.json"
    _write_override(override, 0.0)

    assert _resolve_weekly_pnl(-125.0, override) == -125.0


def test_unsigned_override_cannot_manufacture_profit(tmp_path: Path) -> None:
    override = tmp_path / "weekly_override.json"
    _write_override(override, 500.0)

    assert _resolve_weekly_pnl(-125.0, override) == -125.0


def test_missing_override_leaves_pnl_unchanged(tmp_path: Path) -> None:
    assert _resolve_weekly_pnl(42.5, tmp_path / "absent.json") == 42.5


def test_cli_weekly_reset_refuses_without_writing(
    tmp_path: Path, monkeypatch
) -> None:
    import qna

    monkeypatch.setattr(qna, "PROJECT_ROOT", tmp_path)

    rc = qna.run_weekly_reset(SimpleNamespace())

    assert rc == 2
    assert not (tmp_path / "data" / "weekly_override.json").exists()
