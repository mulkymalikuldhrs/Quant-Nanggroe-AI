"""Schedule/tenor utilities for FinancePy adapter layer.

Reimplemented without copying FinancePy source under GPL-3.0.
Pure Python, no FinancePy dependency.
"""

from __future__ import annotations

import re
from datetime import date, timedelta
from typing import List, Optional


class FinancePyScheduleError(Exception):
    """Raised when schedule generation cannot proceed."""


def parse_tenor(tenor: str) -> int:
    """Parse simple tenor string like '3M', '1Y', '6M' into months."""
    tenor = tenor.strip().upper()
    m = re.fullmatch(r"(\d+)([DMY])", tenor)
    if not m:
        raise FinancePyScheduleError(f"Unsupported tenor format: {tenor}")
    value, unit = int(m.group(1)), m.group(2)
    if unit == "D":
        return max(1, value // 30)
    if unit == "M":
        return value
    if unit == "Y":
        return value * 12
    raise FinancePyScheduleError(f"Unsupported tenor unit: {unit}")


def generate_schedule(start: date, end: date, frequency_months: int = 3) -> List[date]:
    """Generate unadjusted schedule dates between start and end."""
    if frequency_months <= 0:
        raise FinancePyScheduleError("frequency_months must be > 0")
    dates: List[date] = []
    current = start
    while current <= end:
        dates.append(current)
        month = current.month - 1 + frequency_months
        year = current.year + month // 12
        month = month % 12 + 1
        day = min(current.day, [31, 28 + (1 if year % 4 == 0 and (year % 100 != 0 or year % 400 == 0) else 0), 31, 30, 31, 30, 31, 31, 30, 31, 30, 31][month - 1])
        current = date(year, month, day)
    if dates[-1] != end:
        dates.append(end)
    return dates


__all__ = ["parse_tenor", "generate_schedule", "FinancePyScheduleError"]
