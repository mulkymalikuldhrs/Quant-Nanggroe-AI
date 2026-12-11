#!/usr/bin/env python3
"""Clear a level-1/level-2 kill switch after an explicit operator review.

Level 3 is never cleared here: ``KillSwitch.reset`` refuses it until
``approve_level3_deactivation()`` has run and the cooldown has elapsed.

The confirmation phrase is a misclick guard, not authentication. This script
therefore also refuses to run without the phrase as a command-line argument
(the old version accepted no argument and reset unconditionally), stamps the
local OS user and UTC time into an append-only audit file, and exits non-zero
when the switch did not actually reset. It creates no new approval authority.

Usage:
    python scripts/reset_ks.py CONFIRM_RESET_AFTER_REVIEW
"""
from __future__ import annotations

import getpass
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

from dotenv import load_dotenv

load_dotenv(".env")

from quant_nanggroe.engine.risk.kill_switch import (  # noqa: E402
    RESET_CONFIRMATION,
    KillSwitch,
    configure_kill_switch_file,
)

_AUDIT_PATH = Path("logs/kill_switch_reset_audit.jsonl")


def _audit(row: dict) -> None:
    _AUDIT_PATH.parent.mkdir(parents=True, exist_ok=True)
    with _AUDIT_PATH.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(row, sort_keys=True) + "\n")


def main(argv: list[str]) -> int:
    if len(argv) != 2 or argv[1] != RESET_CONFIRMATION:
        print(
            "REFUSED: pass exactly one argument, the confirmation phrase "
            f"{RESET_CONFIRMATION!r}.\n"
            "Usage: python scripts/reset_ks.py CONFIRM_RESET_AFTER_REVIEW",
            file=sys.stderr,
        )
        _audit({
            "event": "RESET_REFUSED_BAD_CONFIRMATION",
            "at_utc": datetime.now(timezone.utc).isoformat(),
            "operator": os.environ.get("QNA_KS_RESET_OPERATOR") or getpass.getuser(),
            "argv": argv[1:],
        })
        return 2

    configure_kill_switch_file()
    ks = KillSwitch()
    before = ks.status()
    print("before:", before)

    result = ks.reset(confirmation=RESET_CONFIRMATION)
    after = ks.status()
    print("reset:", result)
    print("after:", after)

    state_file = Path("data/kill_switch_state.json")
    if state_file.is_file():
        print("file:", state_file.read_text(encoding="utf-8"))

    _audit({
        "event": "KILL_SWITCH_RESET_ATTEMPT",
        "at_utc": datetime.now(timezone.utc).isoformat(),
        "operator": os.environ.get("QNA_KS_RESET_OPERATOR") or getpass.getuser(),
        "before": before,
        "result": result,
        "after": after,
    })

    # NOT_ACTIVE is a no-op, not a reset. Any refusal (APPROVAL_REQUIRED,
    # COOLDOWN_ACTIVE, STILL_ACTIVE) must be visible to a shell caller, not
    # printed as if it succeeded.
    return 0 if result.get("status") in {"RESET", "NOT_ACTIVE"} else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
