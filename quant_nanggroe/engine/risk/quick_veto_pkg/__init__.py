"""QuickVeto risk checks for Hermes autonomous decision making.

Critical for fail-closed safety in Hermes Core operations.
All essential quick checks for trade validation.
"""
from __future__ import annotations

from ..quick_veto import quick_veto

__all__ = ["quick_veto"]
