"""Read-only observability packages.

Nothing in here trades, gates, or mutates trading state.
"""

__all__ = ["trade_monitor"]

from . import trade_monitor
