# Shows orbits.kepler.eccentric_anomaly#main: E - e sin E = mean, within 1e-6 (relative)
#
# Replace every ... by the expected value. It must not come from the code under test:
# take it from a book, a calculation by hand, another program or a measurement, and say
# here from which one. Then run: ykn test

import math

import pytest
from ykn.evidence.pytest_plugin import observe_scenario

from orbits.kepler import eccentric_anomaly

EXPECTED = {
    # mean, e: eccentric_anomaly
    # by hand, from the answer to the question: E = pi/2 and E = pi give these means
    (math.pi / 2 - 0.5, 0.5): 1.570796327,
    (math.pi, 0.5): 3.141592654,
}


@pytest.mark.ykn_claim("orbits.kepler.eccentric_anomaly#main")
@pytest.mark.parametrize(("mean", "e"), EXPECTED)
def test_eccentric_anomaly(mean, e):
    observe_scenario(mean=mean, e=e)
    expected = EXPECTED[mean, e]
    if expected is ...:
        pytest.skip("not filled in yet")
    found = eccentric_anomaly(mean=mean, e=e)
    # an expected value of 0 needs an absolute tolerance: abs=...
    assert found == pytest.approx(expected, rel=1e-6, abs=0)
