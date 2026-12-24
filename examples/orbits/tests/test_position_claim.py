# Shows orbits.kepler.position#main: at t = 0 the body is closest: a (1 - e) from the
# Earth, within 1e-6 (relative)
#
# Replace every ... by the expected value. It must not come from the code under test:
# take it from a book, a calculation by hand, another program or a measurement, and say
# here from which one. Then run: ykn test

import pytest
from ykn.evidence.pytest_plugin import observe_scenario

from orbits.kepler import position

EXPECTED = {
    # t, a, e: position
    (0, 1, 0.5): ...,
}


@pytest.mark.ykn_claim("orbits.kepler.position#main")
@pytest.mark.parametrize(("t", "a", "e"), EXPECTED)
def test_position(t, a, e):
    observe_scenario(t=t, a=a, e=e, mu="MU_EARTH")
    expected = EXPECTED[t, a, e]
    if expected is ...:
        pytest.skip("not filled in yet")
    found = position(t=t, a=a, e=e)
    # an expected value of 0 needs an absolute tolerance: abs=...
    assert found == pytest.approx(expected, rel=1e-6, abs=0)
