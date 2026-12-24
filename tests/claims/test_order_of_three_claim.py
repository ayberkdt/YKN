# Shows ykn.evidence.studybase.order_of_three#main: growth = r21^p (r32^p - 1) / (r21^p
# - 1) for three grids of order p, within 1e-6 (relative)

import pytest

from ykn.evidence.pytest_plugin import observe_scenario
from ykn.evidence.studybase import order_of_three

EXPECTED = {
    # growth, fine_ratio, coarse_ratio: order_of_three
    # by hand, from the order: 1.5 (2 - 1) / (1.5 - 1) = 3 and 2.25 (4 - 1) / (2.25 - 1) = 5.4
    (3, 1.5, 2): 1,
    (5.4, 1.5, 2): 2,
}


@pytest.mark.ykn_claim("ykn.evidence.studybase.order_of_three#main")
@pytest.mark.parametrize(("growth", "fine_ratio", "coarse_ratio"), EXPECTED)
def test_order_of_three(growth, fine_ratio, coarse_ratio):
    observe_scenario(growth=growth, fine_ratio=fine_ratio, coarse_ratio=coarse_ratio)
    expected = EXPECTED[growth, fine_ratio, coarse_ratio]
    if expected is ...:
        pytest.skip("not filled in yet")
    found = order_of_three(growth=growth, fine_ratio=fine_ratio, coarse_ratio=coarse_ratio)
    # an expected value of 0 needs an absolute tolerance: abs=...
    assert found == pytest.approx(expected, rel=1e-6, abs=0)
