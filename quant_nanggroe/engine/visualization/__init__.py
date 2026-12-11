"""Visualization: chart factory.

CORRECTION (2026-09-28 import sweep): this __init__ previously did

    from .chart_factory import ChartFactory
    from .dashboard import DashboardMetrics, QNADashboard

`dashboard.py` DOES NOT EXIST in this tree, so line 2 raised
ModuleNotFoundError and took the whole package with it - which also killed
`visualization.charts`, because importing any submodule first executes this
__init__. ChartFactory is real and reachable; the dashboard symbols were
phantom and nothing outside this file ever referenced them
(verified: QNADashboard and DashboardMetrics have zero callers repo-wide).

KNOWN DUPLICATE, NOT RESOLVED HERE: `ChartFactory` is defined TWICE -
charts.py:9 and chart_factory.py:31. This package exports the
chart_factory.py one. Which implementation is canonical needs a call-site
audit before either is deleted; flagged, not guessed.

`dashboard.py` was specified but never implemented. Nothing here pretends
otherwise.
"""
from .chart_factory import ChartFactory

__all__ = ["ChartFactory"]
