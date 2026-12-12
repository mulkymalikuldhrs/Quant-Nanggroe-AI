"""Module-level constants, paths, credential config, and logging setup."""

import logging
import os
from pathlib import Path

from quant_nanggroe.utils import tool_paths

_HF_DIR = Path(__file__).resolve().parent.parent
_QNA_DIR = _HF_DIR.parent

try:
    import MetaTrader5 as mt5
    MT5_AVAILABLE = True
except ImportError:
    MT5_AVAILABLE = False
    mt5 = None


# ── Data paths honour an operator override ────────────────────────────
# `QNA_DATA_DIR` redirects every artifact below it in one place.
#
# This exists because these paths were hardcoded, which made it impossible
# to run any code that writes to them without writing to REAL trade
# history. It is not hypothetical: `aggregate()` appends to VOTE_LOG on
# every call, so a single test that voted put 62 synthetic rows into the
# real data/votes.csv. Patching the module attribute after import works but
# is easy to miss, and the failure is silent — the file is just wrong
# afterwards, with no error anywhere.
#
# Point this at a temp directory in tests and in any offline analysis. When
# it is unset the paths are exactly what they were.
def _to_int(value, default=0):
    try:
        return int(value)
    except (TypeError, ValueError):
        return default

# MT5 account identity is auto-detected from the logged-in terminal session
# only (user mandate 2026-10-31). No credential storage or env-var fallback.
# QNA never stores or supplies MT5 credentials; the terminal must be logged in.
CREDS = {
    "login": None,
    "password": lambda: None,
    "server": None,
}


_DATA_DIR = Path(os.environ.get("QNA_DATA_DIR") or (_QNA_DIR / "data"))
_DATA_DIR.mkdir(parents=True, exist_ok=True)

SRC = _HF_DIR
LOG_FILE = _DATA_DIR / 'trades.csv'
VOTE_LOG = _DATA_DIR / 'votes.csv'
PAPER_LOG = _DATA_DIR / 'paper_trades.csv'
# The walk-forward screen producer (scripts/backtest_gate_all.py) writes
# <repo>/results/gate_status.json. Pointing GATE_FILE at quant_nanggroe/data/
# (the old value) meant the consumer never found the file and the hedge-fund
# aggregator gate could never pass — dead wiring, fail-closed by accident.
GATE_FILE = _QNA_DIR.parent / 'results' / 'gate_status.json'
TERMINAL = tool_paths.mt5_terminal_path() or ""


# ── Trading mode is an explicit operator decision, never an inferred one ──
# The previous default was `"false" if MT5_AVAILABLE else "true"`: the mere
# absence of the MetaTrader5 package silently switched the whole system into
# paper trading. That is the worst possible place to infer a trading-mode
# decision — the environment chose the mode, and portfolio/main.py then
# reported an evidence gate it had never actually run. Absent, empty, and
# unrecognised values all resolve to LIVE, which refuses loudly when the
# broker is unreachable, instead of quietly simulating.
_PAPER_TRUE = ("1", "true", "yes")


def resolve_paper_mode(raw):
    """Resolve the operator's explicit PAPER_TRADE value. Fail closed to live.

    Never consults MT5 availability: a missing broker package is an outage,
    not an instruction to trade on simulation.
    """
    if raw is None:
        return False
    value = str(raw).strip().lower()
    if value in _PAPER_TRUE:
        return True
    # Fail closed: unrecognised or empty values are NOT a paper request.
    # A typo must never be read as "simulate".
    return False


_raw_paper = os.environ.get("PAPER_TRADE")
PAPER_TRADE = resolve_paper_mode(_raw_paper)

logging.basicConfig(level=logging.INFO, format='%(asctime)s [%(levelname)s] %(message)s')
log = logging.getLogger('hf')
