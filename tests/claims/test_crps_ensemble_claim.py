# Shows ykn.evidence.reliability.crps_ensemble#main: E|X - y| - E|X - X'| / 2 for X and
# X' drawn from the members, within 1e-6 (relative)

import pytest

from ykn.evidence.pytest_plugin import observe_scenario
from ykn.evidence.reliability import crps_ensemble

# what each name in the table stands for
NAMED = {
    "pair": [0.0, 2.0],
}

EXPECTED = {
    # members, observed: crps_ensemble
    # by hand: the mean of |X - y| is 1, 1 and 2, and half the mean of |X - X'| is 1/2
    ("pair", 0): 0.5,
    ("pair", 1): 0.5,
    ("pair", 3): 1.5,
}


@pytest.mark.ykn_claim("ykn.evidence.reliability.crps_ensemble#main")
@pytest.mark.parametrize(("members", "observed"), EXPECTED)
def test_crps_ensemble(members, observed):
    observe_scenario(members=members, observed=observed)
    expected = EXPECTED[members, observed]
    if expected is ... or NAMED[members] is ...:
        pytest.skip("not filled in yet")
    found = crps_ensemble(members=NAMED[members], observed=observed)
    # an expected value of 0 needs an absolute tolerance: abs=...
    assert found == pytest.approx(expected, rel=1e-6, abs=0)
