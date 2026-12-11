"""Pure-analytics volatility models (no ``Strategy`` subclass, no registry).

This package holds model mathematics only -- volatility recursions, stochastic
variance simulation, characteristic functions and option pricing. It contains
**no** trading strategy and **does not** import
``quant_nanggroe.engine.strategies`` or ``quant_nanggroe.engine.registry``, so it
cannot be auto-registered into the promotion gate.

.. warning::

   **PARTIAL PORT.** Only the CGMY characteristic exponent is currently
   implemented and verified; it lives in
   :mod:`quant_nanggroe.engine.volmodels.levy`. The GARCH-family fitters, Heston
   simulator/pricer and Merton jump-diffusion pricer are **not** exported from
   this package at present. See the module docstring of each source file for its
   own status.
"""
from __future__ import annotations

from quant_nanggroe.engine.volmodels.levy import (
    cgmy_characteristic_exponent,
    cgmy_characteristic_function,
)

__all__ = ["cgmy_characteristic_exponent", "cgmy_characteristic_function"]
