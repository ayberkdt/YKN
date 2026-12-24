# Shows ykn.evidence.order.clopper_pearson#main: the two-sided interval of Clopper and
# Pearson for a rate, within 1e-6 (relative)

import pytest

from ykn.evidence.order import clopper_pearson
from ykn.evidence.pytest_plugin import observe_scenario

EXPECTED = {
    # successes, trials, confidence: clopper_pearson
    # by hand: with no success in n trials the upper end p has (1 - p)^n = (1 - confidence) / 2,
    # and with nothing but successes the interval is the same one seen from the other side
    (0, 10, 0.95): (0, 0.3084971078),
    (0, 10, 0.99): (0, 0.4112959813),
    (10, 10, 0.95): (0.6915028922, 1),
    (10, 10, 0.99): (0.5887040187, 1),
}


@pytest.mark.ykn_claim("ykn.evidence.order.clopper_pearson#main")
@pytest.mark.parametrize(("successes", "trials", "confidence"), EXPECTED)
def test_clopper_pearson(successes, trials, confidence):
    observe_scenario(successes=successes, trials=trials, confidence=confidence)
    expected = EXPECTED[successes, trials, confidence]
    if expected is ...:
        pytest.skip("not filled in yet")
    found = clopper_pearson(successes=successes, trials=trials, confidence=confidence)
    # an expected value of 0 needs an absolute tolerance: abs=...
    assert found == pytest.approx(expected, rel=1e-6, abs=0)
