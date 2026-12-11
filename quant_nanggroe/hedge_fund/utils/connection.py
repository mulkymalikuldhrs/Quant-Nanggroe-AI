"""MT5 terminal connection and initialization utilities.

MT5 account identity is auto-detected from the logged-in terminal session
only (user mandate 2026-10-31). No credential fallback from env vars.

The terminal must be open and logged in for no-credential attach to work.
Use the MT5 terminal GUI to log in; QNA never stores or supplies credentials.
"""

import subprocess
import threading
import time

from quant_nanggroe.hedge_fund.utils.config import (
    TERMINAL,
    mt5,
)

_MT5_CREDS_CHECKED = False


def connect(timeout=15):
    """Connect to MT5 terminal.

    Attach to the already-running, already-authenticated terminal session.
    No credential fallback — QNA does not store or supply MT5 credentials.
    Returns False when the terminal is not logged in.
    """
    r = [False]
    def _try(**kw):
        r[0] = mt5.initialize(**kw)
    kw = {"timeout": min(timeout * 1000, 15000)}
    th = threading.Thread(target=_try, kwargs=kw); th.daemon = True; th.start(); th.join(timeout)
    if th.is_alive(): return False
    if r[0]:
        return True
    # No credential fallback — terminal must be logged in manually.
    return False


def ensure_terminal():
    # Try attaching to the running terminal first — don't kill it.
    if mt5.initialize():
        return True
    # Terminal is genuinely stuck (e.g. hanging from prev crash) — restart.
    subprocess.run(["taskkill", "/IM", "terminal64.exe", "/F"], capture_output=True)
    time.sleep(2)
    if not TERMINAL:
        return False
    subprocess.Popen([TERMINAL])
    time.sleep(20)
    # Attach without credentials — terminal auto-logs-in if saved credentials
    # exist in the terminal profile; QNA never supplies credentials.
    return mt5.initialize(timeout=15000)
