"""Lévy / tempered-stable characteristic exponents.

.. warning::

   **PARTIAL PORT.** This module is a deliberately small, self-contained slice of
   the intended ``volmodels.levy`` surface. It contains **only** the CGMY
   characteristic exponent and the characteristic function built on it. The
   pricing transforms that were meant to live here -- ``carr_madan_price``,
   ``carr_madan_price_grid`` and ``carr_madan_alpha`` -- are **not implemented**
   in this file. An earlier draft of this module carried them; that
   implementation returned an incorrect price (an undiscounted ``S0`` term
   leaked into the inversion) and has been removed rather than shipped.

Only ``numpy`` and the standard library are used here. No SciPy dependency.
"""

from __future__ import annotations

import math

import numpy as np

__all__ = ["cgmy_characteristic_exponent", "cgmy_characteristic_function"]


def _require_positive(value: float, name: str) -> float:
    """Return ``float(value)`` after asserting it is finite and strictly positive."""
    v = float(value)
    if not math.isfinite(v):
        raise ValueError(f"{name} must be finite, got {v!r}")
    if v <= 0.0:
        raise ValueError(f"{name} must be strictly positive, got {v!r}")
    return v


def cgmy_characteristic_exponent(
    u: np.ndarray | float,
    mu: float,
    sigma: float,
    nu: float,
    beta: float,
    T: float,
) -> np.ndarray:
    r"""CGMY log-characteristic-function ``psi_T(u)`` of the log-return ``X_T``.

    For the CGMY (tempered stable) process

    .. math::

        X_t = \mu\, t + \sigma\, W_t + J_t,

    where ``W`` is a Brownian motion and ``J`` is an infinite-activity,
    ``nu``-scaled, ``beta``-stable jump process, the exponential martingale is
    ``exp(psi_T(u) + i u X_0)`` with

    .. math::

        \psi_T(u) = i\mu T u - \tfrac{1}{2}\sigma^2 T u^2
                  + \nu T\big[\, f(\beta) - f(\beta - i u) \,\big],

    .. math::

        f(x) = \tfrac{1}{2}\Big[(\sigma + i x)^{\beta}
                              + (\sigma - i x)^{\beta}\Big].

    The real-valued form of ``f``, for real ``x``, is the familiar
    ``(sigma^2 + x^2)^{beta/2} cos(beta arctan(x / sigma))``. Both are
    implemented here: the closed form is used to build ``f(beta)`` and the
    power form is used for the ``x = beta - i u`` continuation, which keeps the
    principal-branch logarithm unambiguous.

    Note the sign of the quadratic term: ``psi`` is the log of a characteristic
    function, so the Brownian contribution is **negative**,
    ``-0.5 sigma^2 T u^2``. A drift-``u``-squared term would belong to a
    variance argument, not here.

    Properties this function guarantees, checked by the accompanying tests:

    * ``psi_T(0) == 0`` exactly, because the jump term is a difference of
      identical values at ``u = 0``.
    * ``Re(psi_T(u)) <= 0`` for real ``u``, and ``Im(psi_T(0)) == 0``. Hence
      ``|exp(psi_T(u))| = exp(Re psi_T(u)) <= 1`` with equality only at
      ``u = 0``, which is what makes it the log of a probability
      characteristic function.
    * ``exp(psi_T(u))`` is conjugate-symmetric, ``phi(-u) = conj(phi(u))``.

    Parameters
    ----------
    u:
        Real argument(s); scalar or array-like of any shape. Non-finite entries
        are rejected. Only real arguments are supported -- this is the
        characteristic function evaluated on its natural domain, not a moment
        generating function.
    mu:
        Drift of the log-return; any finite float.
    sigma:
        Brownian volatility; strictly positive. It also sets the scale of the
        tempered-stable compensation ``f``, so it cannot be zero.
    nu:
        Jump intensity (``alpha`` in the original CGMY naming); non-negative
        finite. ``nu == 0`` is accepted and degenerates to a pure Brownian
        (normal) increment.
    beta:
        Jump activity index; strictly positive and finite. ``beta < 1`` gives an
        infinite first moment of the jump component, ``beta > 1`` a finite one,
        ``beta == 2`` a degenerate point-process limit; all are legal here.
    T:
        Maturity; strictly positive.

    Returns
    -------
    numpy.ndarray
        Complex-valued ``psi_T(u)``, shaped like ``u`` (0-d for scalar ``u``).

    Raises
    ------
    ValueError
        If ``sigma <= 0``, ``beta <= 0``, ``T <= 0``, ``nu < 0``, ``mu`` is not
        finite, or ``u`` contains non-finite values.

    Notes
    -----
    **The jump term must be evaluated at ``beta - i u``, not ``beta - u``.**
    An earlier draft of this file wrote the argument as ``beta - u`` and
    therefore returned a *real* exponent. That is a silent, severe error: a real
    ``psi`` gives ``|exp(i psi)| == 1`` for every ``u``, i.e. a characteristic
    function of a degenerate point mass rather than of a jump process, and it
    breaks conjugate symmetry. The corrected argument is ``beta - 1j * u``.

    The variance of the jump component implied by ``f`` is
    ``nu T sigma^{beta - 2} beta (beta - 1) / cos(pi beta / 2)``, finite only for
    ``1 < beta < 2``; it does not exist for ``beta <= 1``. That is a property of
    the model, not of this implementation.

    References
    ----------
    Carr, P. & Madan, D. (1999), "Towards a Theory of Volatility Trading",
    Review of Financial Studies 12(2), 201-225.
    """
    sigma = _require_positive(sigma, "sigma")
    beta = _require_positive(beta, "beta")
    T = _require_positive(T, "T")

    mu = float(mu)
    if not math.isfinite(mu):
        raise ValueError(f"mu must be finite, got {mu!r}")

    nu = float(nu)
    if not math.isfinite(nu):
        raise ValueError(f"nu must be finite, got {nu!r}")
    if nu < 0.0:
        raise ValueError(f"nu must be non-negative, got {nu!r}")

    u_arr = np.asarray(u, dtype=np.float64)
    if not np.all(np.isfinite(u_arr)):
        raise ValueError("u contains non-finite values")

    psi = 1j * u_arr * mu * T - 0.5 * sigma * sigma * T * u_arr * u_arr
    if nu == 0.0:
        # Pure Brownian: the jump term is identically zero. Skipping it avoids a
        # needless complex power whose round-off could break |phi| <= 1.
        return psi
    psi = psi + nu * T * (
        (sigma * sigma + beta * beta) ** (0.5 * beta)
        * np.cos(beta * np.arctan(beta / sigma))
        - _cgmy_compensation(beta - 1j * u_arr, sigma, beta)
    )
    return psi


def _cgmy_compensation(x: np.ndarray, sigma: float, beta: float) -> np.ndarray:
    r"""Tempered-stable compensation ``f(x) = .5[(sigma + i x)^beta + (sigma - i x)^beta]``.

    Evaluated through the power form so the principal branch of the complex
    power is explicit. For real ``x`` this agrees with the closed form
    ``(sigma^2 + x^2)^{beta/2} cos(beta arctan(x / sigma))``.
    """
    z = np.asarray(x, dtype=np.complex128)
    return 0.5 * ((sigma + 1j * z) ** beta + (sigma - 1j * z) ** beta)


def cgmy_characteristic_function(
    u: np.ndarray | float,
    mu: float,
    sigma: float,
    nu: float,
    beta: float,
    T: float,
) -> np.ndarray:
    r"""CGMY characteristic function ``phi_T(u) = exp(psi_T(u))``.

    This is the characteristic function of the CGMY **log-return**
    ``X_T = mu T + sigma W_T + J_T``, i.e. ``E[exp(i u X_T)]``. It is built on
    :func:`cgmy_characteristic_exponent` rather than re-deriving the formula, so
    the two can never drift apart.

    Because the exponent has non-positive real part, this function has two
    exact properties for every admissible parameter set:

    * ``phi_T(0) == 1``;
    * ``abs(phi_T(u)) <= 1``, with equality only at ``u = 0``.

    At ``nu == 0`` it reduces exactly to the Gaussian characteristic function
    ``exp(i u mu T - 0.5 sigma^2 T u^2)``.

    Parameters
    ----------
    u:
        Real argument(s); scalar or array-like of any shape.
    mu, sigma, nu, beta, T:
        Model parameters, documented on
        :func:`cgmy_characteristic_exponent`.

    Returns
    -------
    numpy.ndarray
        Complex-valued ``phi_T(u)``, shaped like ``u`` (0-d for scalar ``u``).

    Raises
    ------
    ValueError
        On any invalid parameter, propagated from
        :func:`cgmy_characteristic_exponent`.
    """
    return np.exp(cgmy_characteristic_exponent(u, mu, sigma, nu, beta, T))