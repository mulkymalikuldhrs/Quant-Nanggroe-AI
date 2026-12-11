"""Readiness API route — capital readiness score, read-only.

Contract: always 200. Missing evidence is data, not a 5xx, mirroring self_eval.
"""
from __future__ import annotations

import logging
import os
import sys
from pathlib import Path

from fastapi import APIRouter

logger = logging.getLogger(__name__)
router = APIRouter()

STATE_ROOT_ENV = "QNA_READINESS_ROOT"


def _load_module():
    here = Path(__file__).resolve()
    # repo root is four levels up from this file (routes -> api -> quant_nanggroe -> repo)
    repo_root = here.parents[3]
    scripts_dir = repo_root / "scripts"
    # Add scripts dir to path for clean import
    if str(scripts_dir) not in sys.path:
        sys.path.insert(0, str(scripts_dir))
    import readiness_score as mod
    return mod, repo_root
def compute_root() -> Path:
    override = (os.environ.get(STATE_ROOT_ENV) or "").strip()
    return Path(override) if override else Path(".")


@router.get("/readiness")
async def get_readiness() -> dict:
    try:
        mod, repo_root = _load_module()
        root = compute_root()
        if not root.exists():
            return {"state": "insufficient_data", "score": 0, "max_score": 0,
                    "verdict": "CAPITAL: NO-GO", "components": []}
        # resolve relative to repo root if not absolute
        if not root.is_absolute():
            root = (repo_root / root).resolve() if (repo_root / root).exists() else root.resolve()
        result = mod.score(root)
        # Transform Result to expected payload shape
        return {
            "score": result.score,
            "max_score": result.max_score,
            "verdict": f"CAPITAL: {result.verdict}",
            "components": [
                {
                    "name": c.name,
                    "weight": c.weight,
                    "points": c.points,
                    "detail": c.detail,
                    "cmd": c.cmd,
                    "hard": c.hard,
                    "gate": c.gate,
                }
                for c in result.criteria
            ],
            "hard_gates_ok": result.hard_ok,
            "missing_evidence": result.missing,
        }
    except Exception as exc:
        logger.exception("readiness_compute_failed")
        return {"state": "insufficient_data", "score": 0, "max_score": 0,
                "verdict": "CAPITAL: NO-GO", "components": [], "error": type(exc).__name__}