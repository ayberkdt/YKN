# Shows ykn.evidence.studybase.binomial_upper#main: n runs without a failure leave a
# rate p with (1 - p)^n = 1 - confidence, within 1e-6 (relative)

import pytest

from ykn.evidence.pytest_plugin import observe_scenario
from ykn.evidence.studybase import binomial_upper

EXPECTED = {
    # successes, trials, confidence: binomial_upper
    # by hand: 1 - 0.05^(1/59) and 1 - 0.05^(1/300)
    (0, 59, 0.95): 0.04950760989,
    (0, 300, 0.95): 0.009936081944,
}


@pytest.mark.ykn_claim("ykn.evidence.studybase.binomial_upper#main")
@pytest.mark.parametrize(("successes", "trials", "confidence"), EXPECTED)
def test_binomial_upper(successes, trials, confidence):
    observe_scenario(successes=successes, trials=trials, confidence=confidence)
    expected = EXPECTED[successes, trials, confidence]
    if expected is ...:
        pytest.skip("not filled in yet")
    found = binomial_upper(successes=successes, trials=trials, confidence=confidence)
    # an expected value of 0 needs an absolute tolerance: abs=...
    assert found == pytest.approx(expected, rel=1e-6, abs=0)
