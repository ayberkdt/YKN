"""Tests of the trapezoid rule against its error bound."""

import math

import pytest

from quad.rules import trapezoid
from ykn.evidence.pytest_plugin import observe_scenario

CLAIM = "quad.rules.trapezoid#error_bound"
SCOPE = {"integrand": {"set": ["sin", "exp"]}, "n": {"points": [8, 64]}}
# integrand -> (f, exact integral over [0, 1], max |f''| on [0, 1])
CASES = {
    "sin": (math.sin, 1.0 - math.cos(1.0), math.sin(1.0)),
    "exp": (math.exp, math.e - 1.0, math.e),
}


@pytest.mark.ykn_claim(CLAIM, scope=SCOPE)
def test_error_within_the_bound():
    # three of the four target scenarios: (exp, 64) is never run
    for name, n in (("sin", 8), ("sin", 64), ("exp", 8)):
        observe_scenario(integrand=name, n=n)
        f, exact, curvature = CASES[name]
        bound = curvature / (12 * n**2)
        error = abs(trapezoid(f, 0.0, 1.0, n) - exact)
        assert 0.25 * bound < error <= bound  # the bound holds and is not loose


def test_rejects_no_panels():
    with pytest.raises(ValueError):
        trapezoid(math.sin, 0.0, 1.0, 0)
