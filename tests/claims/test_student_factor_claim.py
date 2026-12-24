# Shows ykn.evidence.expanded.student_factor#main: P(|T| > t) = beyond for Student's
# distribution, within 1e-6 (relative)

import pytest

from ykn.evidence.expanded import student_factor
from ykn.evidence.pytest_plugin import observe_scenario

EXPECTED = {
    # beyond, degrees: student_factor
    # one degree: cot(pi beyond / 2); two: (1 - beyond) sqrt(2 / (beyond (2 - beyond)));
    # ten: SciPy 1.18.1, stats.t.isf(beyond / 2, 10). JCGM 100:2008, Table G.2, prints
    # 12.71, 4.30 and 2.23 for 95 %, and 63.66, 9.92 and 3.17 for 99 %
    (0.05, 1): 12.70620474,
    (0.05, 2): 4.302652730,
    (0.05, 10): 2.228138852,
    (0.01, 1): 63.65674116,
    (0.01, 2): 9.924843201,
    (0.01, 10): 3.169272673,
}


@pytest.mark.ykn_claim("ykn.evidence.expanded.student_factor#main")
@pytest.mark.parametrize(("beyond", "degrees"), EXPECTED)
def test_student_factor(beyond, degrees):
    observe_scenario(beyond=beyond, degrees=degrees)
    expected = EXPECTED[beyond, degrees]
    if expected is ...:
        pytest.skip("not filled in yet")
    found = student_factor(beyond=beyond, degrees=degrees)
    # an expected value of 0 needs an absolute tolerance: abs=...
    assert found == pytest.approx(expected, rel=1e-6, abs=0)
