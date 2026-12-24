# Shows ykn.evidence.reliability.runs_needed#main: the fewest runs n with probability^n
# <= 1 - confidence, within 1e-6 (relative)

import pytest

from ykn.evidence.pytest_plugin import observe_scenario
from ykn.evidence.reliability import runs_needed

EXPECTED = {
    # probability, confidence: runs_needed
    # by hand: ln 0.05 / ln probability is 28.4, 58.4 and 298.1
    (0.9, 0.95): 29,
    (0.95, 0.95): 59,
    (0.99, 0.95): 299,
}


@pytest.mark.ykn_claim("ykn.evidence.reliability.runs_needed#main")
@pytest.mark.parametrize(("probability", "confidence"), EXPECTED)
def test_runs_needed(probability, confidence):
    observe_scenario(probability=probability, confidence=confidence)
    expected = EXPECTED[probability, confidence]
    if expected is ...:
        pytest.skip("not filled in yet")
    found = runs_needed(probability=probability, confidence=confidence)
    # an expected value of 0 needs an absolute tolerance: abs=...
    assert found == pytest.approx(expected, rel=1e-6, abs=0)
