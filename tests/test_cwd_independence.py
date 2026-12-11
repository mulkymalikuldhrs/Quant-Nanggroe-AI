"""Regression: runtime defaults must not depend on the process working directory."""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]

TRADING_MODE_SCRIPT = """
import json, sys
from quant_nanggroe.exchange.broker_pack import TradingMode
mode = TradingMode()
print(json.dumps({"mode": mode.mode, "source": mode.source}))
"""

COUNCIL_LOG_SCRIPT = """
import sys
from quant_nanggroe.agents.debate.council_logger import CouncilDecisionLogger
print(str(CouncilDecisionLogger()._log_path))
"""


def _run(script: str, cwd: Path) -> str:
    env = {
        k: v
        for k, v in os.environ.items()
        if k
        not in {
            "QNA_TRADING_MODE",
            "QNA_TRADING_MODE_CONFIG",
            "QNA_COUNCIL_LOG_DIR",
            "PYTHONPATH",
        }
    }
    env["QNA_REPO"] = str(REPO)
    proc = subprocess.run(
        [sys.executable, "-c", f"import sys; sys.path.insert(0, {str(REPO)!r});" + script],
        cwd=cwd,
        env=env,
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert proc.returncode == 0, proc.stderr
    return proc.stdout.strip()


def test_trading_mode_is_cwd_independent(tmp_path: Path):
    from_repo = _run(TRADING_MODE_SCRIPT, REPO)
    from_elsewhere = _run(TRADING_MODE_SCRIPT, tmp_path)
    assert from_repo == from_elsewhere, (from_repo, from_elsewhere)
    assert json.loads(from_repo)["mode"] == "pro"


def test_council_log_dir_is_cwd_independent(tmp_path: Path):
    from_repo = _run(COUNCIL_LOG_SCRIPT, REPO)
    from_elsewhere = _run(COUNCIL_LOG_SCRIPT, tmp_path)
    assert from_repo == from_elsewhere, (from_repo, from_elsewhere)
    assert Path(from_repo) == REPO / "data" / "council_logs"
