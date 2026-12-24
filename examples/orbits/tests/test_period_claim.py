# Shows orbits.kepler.period#main: T = 2 pi sqrt(a^3 / mu), within 1e-6 (relative)
#
# Replace every ... by the expected value. It must not come from the code under test:
# take it from a book, a calculation by hand, another program or a measurement, and say
# here from which one. Then run: ykn test

import pytest
from ykn.evidence.pytest_plugin import observe_scenario

from orbits.kepler import period

EXPECTED = {
    # a, mu: period
    # by hand: 2 pi at a = 1, and 8 times that at a = 4, where the root of a^3 is 8
    (1, 1): 6.283185307,
    (4, 1): 50.26548246,
}


@pytest.mark.ykn_claim("orbits.kepler.period#main")
@pytest.mark.parametrize(("a", "mu"), EXPECTED)
def test_period(a, mu):
    observe_scenario(a=a, mu=mu)
    expected = EXPECTED[a, mu]
    if expected is ...:
        pytest.skip("not filled in yet")
    found = period(a=a, mu=mu)
    # an expected value of 0 needs an absolute tolerance: abs=...
    assert found == pytest.approx(expected, rel=1e-6, abs=0)
