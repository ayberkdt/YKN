# Shows ykn.evidence.expanded.coverage_factor#main: no more than beyond of the errors
# lie outside k standard uncertainties, within 1e-6 (relative)

import pytest

from ykn.evidence.expanded import coverage_factor
from ykn.evidence.pytest_plugin import observe_scenario

EXPECTED = {
    # beyond, distribution: coverage_factor
    # normal: SciPy 1.18.1, stats.norm.isf(0.025); JCGM 100:2008, Table G.1, prints 1.960.
    # The bounds by hand: Vysochanskij and Petunin, 2 / (3 sqrt(beyond)), and Chebyshev,
    # 1 / sqrt(beyond)
    (0.05, "normal"): 1.959963985,
    (0.05, "unimodal"): 2.981423970,
    (0.05, "any"): 4.472135955,
}


@pytest.mark.ykn_claim("ykn.evidence.expanded.coverage_factor#main")
@pytest.mark.parametrize(("beyond", "distribution"), EXPECTED)
def test_coverage_factor(beyond, distribution):
    observe_scenario(beyond=beyond, distribution=distribution)
    expected = EXPECTED[beyond, distribution]
    if expected is ...:
        pytest.skip("not filled in yet")
    found = coverage_factor(beyond=beyond, distribution=distribution)
    # an expected value of 0 needs an absolute tolerance: abs=...
    assert found == pytest.approx(expected, rel=1e-6, abs=0)
