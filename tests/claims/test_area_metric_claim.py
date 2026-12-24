# Shows ykn.evidence.order.area_metric#main: the area between two empirical distribution
# functions, within 1e-6 (relative)

import pytest

from ykn.evidence.order import area_metric
from ykn.evidence.pytest_plugin import observe_scenario

# what each name in the table stands for
NAMED = {
    "zero_and_one": [0.0, 1.0],
    "two": [2.0],
}

EXPECTED = {
    # predictions, measurements: area_metric
    # by hand: 1/2 between 0 and 1, and 1 between 1 and 2; nothing between equal ones
    ("zero_and_one", "two"): 1.5,
    ("zero_and_one", "zero_and_one"): 0,
}


@pytest.mark.ykn_claim("ykn.evidence.order.area_metric#main")
@pytest.mark.parametrize(("predictions", "measurements"), EXPECTED)
def test_area_metric(predictions, measurements):
    observe_scenario(predictions=predictions, measurements=measurements)
    expected = EXPECTED[predictions, measurements]
    if expected is ... or NAMED[predictions] is ... or NAMED[measurements] is ...:
        pytest.skip("not filled in yet")
    found = area_metric(predictions=NAMED[predictions], measurements=NAMED[measurements])
    # an expected value of 0 needs an absolute tolerance: abs=...
    assert found == pytest.approx(expected, rel=1e-6, abs=0)
