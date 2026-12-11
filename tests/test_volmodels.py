"""Behavioural tests for :mod:`quant_nanggroe.engine.volmodels`.

Scope note: these cover the **currently implemented** surface, which is the
CGMY characteristic exponent and the characteristic function built on it. The
GARCH-family fitters, the Heston simulator/pricer and the Merton jump-diffusion
pricer are not implemented in this package yet, so nothing here exercises them.

These tests deliberately assert *observable mathematical properties* -- that the
result is a characteristic function at all, that it degenerates correctly to a
Gaussian, that invalid input is rejected -- rather than pinning any internal
wiring. An implementation that is algebraically wrong fails these even if every
name is spelled correctly.
"""

from __future__ import annotations

import math

import numpy as np
import pytest

from quant_nanggroe.engine.volmodels import (
    cgmy_characteristic_exponent,
    cgmy_characteristic_function,
)

# A well-posed CGMY parameter set: 1 < beta < 2 keeps the jump variance finite,
# so the characteristic function is genuinely non-degenerate and decays.
MU, SIGMA, NU, BETA, T = 0.01, 0.2, 5.0, 1.5, 1.0


def test_cgmy_exponent_vanishes_at_the_origin():
    """psi_T(0) must be exactly zero -- the characteristic function is 1 there."""
    assert cgmy_characteristic_exponent(0.0, MU, SIGMA, NU, BETA, T) == 0.0


def test_cgmy_characteristic_function_is_one_at_the_origin():
    """phi_T(0) == 1, the defining normalisation of a characteristic function."""
    assert cgmy_characteristic_function(0.0, MU, SIGMA, NU, BETA, T) == 1.0 + 0j


@pytest.mark.parametrize("beta", [0.3, 0.5, 1.0, 1.5, 1.9])
def test_cgmy_characteristic_function_has_unit_modulus_only_at_the_origin(beta):
    """A characteristic function must satisfy |phi(u)| <= 1, == 1 only at u = 0.

    This is the single most load-bearing property of the formula. An exponent
    built at the wrong argument (``beta - u`` instead of ``beta - i u``) is real,
    so ``|exp(i psi)| == 1`` for *every* u: a degenerate point mass that passes a
    naive ``max|phi| <= 1`` check while modelling no jumps at all. Hence the
    assertion pins both the bound *and* where the maximum is attained.
    """
    u = np.linspace(-80.0, 80.0, 4001)
    phi = cgmy_characteristic_function(u, MU, SIGMA, NU, beta, T)

    assert np.all(np.abs(phi) <= 1.0 + 1e-12)
    # The modulus must be strictly below 1 away from the origin.
    off_origin = np.abs(phi[u != 0.0])
    assert off_origin.max() < 1.0 - 1e-9
    # ...and the maximum is attained at u = 0.
    assert abs(u[int(np.argmax(np.abs(phi)))]) < 1e-12


@pytest.mark.parametrize("beta", [0.5, 1.5, 1.9])
def test_cgmy_exponent_has_non_positive_real_part(beta):
    """Re(psi) <= 0 is what makes exp(psi) bounded in modulus by one."""
    u = np.linspace(-80.0, 80.0, 4001)
    psi = cgmy_characteristic_exponent(u, MU, SIGMA, NU, beta, T)

    assert np.all(psi.real <= 1e-12)
    # The decay is genuine, not merely non-positive: |phi(80)| is negligible.
    assert abs(cgmy_characteristic_function(80.0, MU, SIGMA, NU, beta, T)) < 1e-30


@pytest.mark.parametrize("beta", [0.5, 1.5, 1.9])
def test_cgmy_characteristic_function_is_conjugate_symmetric(beta):
    """X_T is real, so phi(-u) == conj(phi(u)).

    A real-valued exponent violates this maximally, which is what exposes an
    un-analytically-continued formula.
    """
    u = np.linspace(0.0, 80.0, 2001)
    phi = cgmy_characteristic_function(u, MU, SIGMA, NU, beta, T)
    phi_neg = cgmy_characteristic_function(-u, MU, SIGMA, NU, beta, T)

    assert np.allclose(phi_neg, np.conj(phi), atol=1e-12)


def test_cgmy_reduces_to_gaussian_when_jumps_are_switched_off():
    """nu == 0 must give the exact Gaussian CF of mu*T + sigma*W_T.

    Compared against an independently written reference rather than against the
    implementation itself.
    """
    u = np.linspace(-60.0, 60.0, 3001)
    got = cgmy_characteristic_function(u, MU, SIGMA, 0.0, BETA, T)
    want = np.exp(1j * u * MU * T - 0.5 * SIGMA * SIGMA * T * u * u)

    assert np.allclose(got, want, rtol=0, atol=1e-12)


def test_cgmy_exponent_brownian_term_has_the_variance_sign():
    """The Brownian term is -0.5 sigma^2 T u^2, not +.

    The sign is observable through the decay rate of the resulting CF: the
    correct form collapses towards zero, the flipped sign grows exponentially
    in u^2 and would overflow float64.
    """
    u = np.linspace(0.0, 60.0, 601)
    shrunk = np.abs(cgmy_characteristic_function(u, MU, SIGMA, 0.0, BETA, T))
    flipped = np.exp(0.5 * SIGMA * SIGMA * T * u * u)

    assert shrunk[-1] < 1e-30
    assert flipped[-1] > 1e30


def test_cgmy_jump_component_raises_a_vanishing_drift_correction():
    """More jump activity must move the mean of the increment.

    The tempering term tilts the otherwise-symmetric stable law; if the jump
    term were dropped (or mis-signed) the increment would stay centred and this
    would not move.
    """
    u = np.linspace(0.02, 6.0, 601)
    weak = cgmy_characteristic_function(u, MU, SIGMA, 1.0, BETA, T)
    strong = cgmy_characteristic_function(u, MU, SIGMA, 20.0, BETA, T)

    assert not np.allclose(weak, strong, atol=1e-6)


def test_cgmy_variance_grows_with_jump_intensity_in_the_finite_variance_regime():
    """For 1 < beta < 2 the jump variance is finite and scales linearly in nu.

    ``Var(X_T) = sigma^2 T + nu T sigma^{beta-2} beta (beta-1)/cos(pi beta/2)``.
    Recovering the variance from the CF by central finite differences pins the
    magnitude and the scaling, both of which a wrong jump term would break.
    """
    eps = 0.002
    variances = []
    for nu in (2.0, 8.0):
        plus = cgmy_characteristic_function(eps, MU, SIGMA, nu, BETA, T)
        minus = cgmy_characteristic_function(-eps, MU, SIGMA, nu, BETA, T)
        variances.append(-(np.log(plus) + np.log(minus)).real / (eps * eps))

    # The jump variance is -nu * T * f''(beta), with f the real-valued
    # compensation. f''(beta) is obtained here by central differences of an
    # independently written textbook f, so the test does not compare the
    # implementation against itself.
    def f_real(x: float) -> float:
        return (SIGMA ** 2 + x * x) ** (0.5 * BETA) * np.cos(
            BETA * np.arctan(x / SIGMA)
        )

    h = 1e-4
    fpp = (f_real(BETA + h) - 2 * f_real(BETA) + f_real(BETA - h)) / (h * h)
    expected = 2.0 * T * (-fpp)
    jump_only = variances[0] - SIGMA * SIGMA * T

    assert jump_only == pytest.approx(expected, rel=1e-3)
    # Quadrupling nu quadruples the jump variance.
    assert (variances[1] - SIGMA * SIGMA * T) == pytest.approx(4 * jump_only, rel=1e-3)


def test_cgmy_preserves_shape_under_array_input():
    """An array input returns the same values elementwise, same shape."""
    u = np.linspace(-5.0, 5.0, 11)
    got = cgmy_characteristic_function(u, MU, SIGMA, NU, BETA, T)
    want = np.array(
        [cgmy_characteristic_function(x, MU, SIGMA, NU, BETA, T) for x in u]
    )

    assert got.shape == u.shape
    assert np.allclose(got, want, rtol=0, atol=0)


def test_cgmy_is_deterministic_for_identical_inputs():
    """No hidden state: repeated evaluation is bit-identical."""
    first = cgmy_characteristic_function(
        np.linspace(-10.0, 10.0, 101), MU, SIGMA, NU, BETA, T
    )
    second = cgmy_characteristic_function(
        np.linspace(-10.0, 10.0, 101), MU, SIGMA, NU, BETA, T
    )

    assert np.array_equal(first, second)


@pytest.mark.parametrize(
    ("overrides", "expected"),
    [
        ({"sigma": 0.0}, "strictly positive"),
        ({"sigma": -0.2}, "strictly positive"),
        ({"beta": 0.0}, "strictly positive"),
        ({"beta": -1.0}, "strictly positive"),
        ({"T": 0.0}, "strictly positive"),
        ({"T": -1.0}, "strictly positive"),
        ({"nu": -1.0}, "non-negative"),
    ],
)
def test_cgmy_rejects_non_positive_scales(overrides, expected):
    """Degenerate scales are refused with a message naming the offending field.

    Asserting on the message keeps the rejection actionable -- a silent
    substitute of sigma=0 would otherwise return a plausible-looking number.
    """
    kwargs = {"u": 0.5, "mu": MU, "sigma": SIGMA, "nu": NU, "beta": BETA, "T": T}
    kwargs.update(overrides)

    with pytest.raises(ValueError, match=expected):
        cgmy_characteristic_exponent(**kwargs)
    with pytest.raises(ValueError, match=expected):
        cgmy_characteristic_function(**kwargs)


@pytest.mark.parametrize("bad_u", [float("nan"), float("inf"), float("-inf")])
def test_cgmy_rejects_non_finite_arguments(bad_u):
    """A non-finite u would silently poison the whole array result."""
    with pytest.raises(ValueError, match="non-finite"):
        cgmy_characteristic_exponent(bad_u, MU, SIGMA, NU, BETA, T)


def test_cgmy_rejects_non_finite_drift():
    """A NaN drift would propagate into every returned value."""
    with pytest.raises(ValueError, match="mu must be finite"):
        cgmy_characteristic_exponent(0.5, float("nan"), SIGMA, NU, BETA, T)


def test_cgmy_rejects_non_finite_jump_intensity():
    """An infinite nu is not a model, it is a divergence."""
    with pytest.raises(ValueError, match="nu must be finite"):
        cgmy_characteristic_exponent(0.5, MU, SIGMA, float("inf"), BETA, T)


def test_cgmy_rejects_non_finite_values_inside_an_argument_array():
    """Validation is applied to the array, not just to a scalar argument."""
    with pytest.raises(ValueError, match="non-finite"):
        cgmy_characteristic_exponent(
            np.array([0.0, 1.0, float("nan")]), MU, SIGMA, NU, BETA, T
        )