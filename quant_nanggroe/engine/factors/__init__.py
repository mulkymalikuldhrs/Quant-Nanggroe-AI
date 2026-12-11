"""Guotai Junan 191 Alphas — split into modular files."""
from __future__ import annotations

from .base import (
    decay_linear,
    delta,
    rank,
    safe_div,
    signed_power,
    ts_argmax,
    ts_argmin,
    ts_corr,
    ts_cov,
    ts_max,
    ts_mean,
    ts_min,
)
from .gtja191_part1 import *
from .gtja191_part2 import *
from .gtja191_part3 import *
from .gtja191_part4 import *
from .gtja191_part5 import *

__all__ = [f'compute_alpha_{i:03d}' for i in range(1, 192)]
