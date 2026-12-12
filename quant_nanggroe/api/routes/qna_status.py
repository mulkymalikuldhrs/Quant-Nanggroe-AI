"""QNA Status API route — kill-switch, guard config, ledger, version."""

from __future__ import annotations

import logging
from datetime import datetime

from fastapi import APIRouter

logger = logging.getLogger(__name__)
router = APIRouter()


@router.get("/qna-status")
async def qna_status() -> dict:
    """Return QNA system status: version, kill switch state, and module flags.

    Never 500s — every sub-block is wrapped in try/except so a transient
    failure in one area (e.g. unimportable kill_switch) doesn't break the
    whole response.
    """
    # Every default below is "NOT MEASURED", never "measured as zero/absent".
    #
    # `kill_switch.active` is the dangerous one: this endpoint reports whether
    # the account is halted. If the kill-switch import or read fails and the
    # default were `False`, a live level_3 halt renders as "not halted" — the
    # one piece of data on this endpoint whose wrong answer has consequences.
    # It starts as None so a caller can tell "unknown" from "not halted".
    result: dict = {
        "version": None,
        "kill_switch": {"active": None, "status": "unknown", "file_path": ""},
        "guard_config": None,
        "graph_queue": None,
        "last_ledger": None,
        "module_flags": {},
        "timestamp": datetime.utcnow().isoformat(),
    }

    # ── Version ───────────────────────────────────────────────────────
    try:
        from quant_nanggroe import __version__
        result["version"] = __version__
    except Exception as exc:
        logger.warning("qna_status_version_failed: %s", exc)

    # ── Kill switch ───────────────────────────────────────────────────
    try:
        from quant_nanggroe.engine.risk.kill_switch import KillSwitch, _ks_store_path, configure_kill_switch_file
        configure_kill_switch_file()
        ks = KillSwitch()
        ks_status = ks.status()
        result["kill_switch"] = {
            "active": ks_status.get("is_active", False),
            "current_level": ks_status.get("current_level", "none"),
            "status": ks_status.get("status", "inactive"),
            "file_path": str(_ks_store_path() or ""),
        }
    except Exception as exc:
        logger.warning("qna_status_kill_switch_failed: %s", exc)


    # A caller reading `active: None` must know WHY. Silence here would let a
    # dashboard render "not halted" from a null, which is the same lie the
    # default used to tell.
    if result["kill_switch"]["active"] is None:
        result["kill_switch"]["detail"] = (
            "Kill-switch state could not be read. This is UNKNOWN, not "
            "'not halted' — do not treat this account as safe to trade."
        )
    # ── Module flags ──────────────────────────────────────────────────
    try:
        from quant_nanggroe.agents import __all__ as agent_modules
        result["module_flags"]["available_agents"] = agent_modules
    except Exception as exc:
        logger.warning("qna_status_module_flags_failed: %s", exc)

    return result
