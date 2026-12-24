# Shows ykn.evidence.reliability.chi_square_quantile#main: P(X <= x) = probability for
# the chi-square distribution, within 1e-6 (relative)

import pytest

from ykn.evidence.pytest_plugin import observe_scenario
from ykn.evidence.reliability import chi_square_quantile

EXPECTED = {
    # probability, freedom: chi_square_quantile
    # two degrees by hand: -2 ln(1 - probability); ten: SciPy 1.18.1, stats.chi2.ppf
    (0.5, 2): 1.386294361,
    (0.5, 10): 9.341817766,
    (0.95, 2): 5.991464547,
    (0.95, 10): 18.30703805,
}


@pytest.mark.ykn_claim("ykn.evidence.reliability.chi_square_quantile#main")
@pytest.mark.parametrize(("probability", "freedom"), EXPECTED)
def test_chi_square_quantile(probability, freedom):
    observe_scenario(probability=probability, freedom=freedom)
    expected = EXPECTED[probability, freedom]
    if expected is ...:
        pytest.skip("not filled in yet")
    found = chi_square_quantile(probability=probability, freedom=freedom)
    # an expected value of 0 needs an absolute tolerance: abs=...
    assert found == pytest.approx(expected, rel=1e-6, abs=0)
