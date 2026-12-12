"""GTJA191 — modular split. Original archived."""
from __future__ import annotations
from . import gtja191_part1, gtja191_part2, gtja191_part3, gtja191_part4, gtja191_part5
__all__ = [f"compute_alpha_{i:03d}" for i in range(1, 192)]
