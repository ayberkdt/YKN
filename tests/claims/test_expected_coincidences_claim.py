# Shows ykn.evidence.diversity.expected_coincidences#main: mean and deviation of the
# inputs on which two or more programs fail by chance, within 1e-6 (relative)

import pytest

from ykn.evidence.diversity import expected_coincidences
from ykn.evidence.pytest_plugin import observe_scenario

# what each name in the table stands for
NAMED = {
    "two": [10, 20],
    "three": [50, 50, 50],
}

EXPECTED = {
    # failures, trials: expected_coincidences
    # by hand: both fail with probability 0.1 * 0.2, and two or three of three with 4/8;
    # the deviation is sqrt(100 p (1 - p))
    ("two", 100): (2, 1.4),
    ("three", 100): (50, 5),
}


@pytest.mark.ykn_claim("ykn.evidence.diversity.expected_coincidences#main")
@pytest.mark.parametrize(("failures", "trials"), EXPECTED)
def test_expected_coincidences(failures, trials):
    observe_scenario(failures=failures, trials=trials)
    expected = EXPECTED[failures, trials]
    if expected is ... or NAMED[failures] is ...:
        pytest.skip("not filled in yet")
    found = expected_coincidences(failures=NAMED[failures], trials=trials)
    # an expected value of 0 needs an absolute tolerance: abs=...
    assert found == pytest.approx(expected, rel=1e-6, abs=0)
