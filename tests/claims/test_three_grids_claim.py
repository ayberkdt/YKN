# Shows ykn.evidence.order.three_grids#main: the order, the limit and the convergence
# indices of three grids, within 1e-5 (relative)

import pytest

from ykn.evidence.order import three_grids
from ykn.evidence.pytest_plugin import observe_scenario

EXPECTED = {
    # fine, medium, coarse, ratio: three_grids
    # the worked example of "Examining Spatial (Grid) Convergence", NPARC Alliance (NASA
    # Glenn), with the digits that it prints
    (0.97050, 0.96854, 0.96178, 2): {
        "observed_order": 1.786170,
        "extrapolated": 0.971300,
        "gci_fine": 0.00103083,
        "gci_coarse": 0.00356249,
        "asymptotic_ratio": 1.002019,
    },
}


@pytest.mark.ykn_claim("ykn.evidence.order.three_grids#main")
@pytest.mark.parametrize(("fine", "medium", "coarse", "ratio"), EXPECTED)
def test_three_grids(fine, medium, coarse, ratio):
    observe_scenario(fine=fine, medium=medium, coarse=coarse, ratio=ratio)
    expected = EXPECTED[fine, medium, coarse, ratio]
    if expected is ...:
        pytest.skip("not filled in yet")
    found = three_grids(fine=fine, medium=medium, coarse=coarse, ratio=ratio)
    # an expected value of 0 needs an absolute tolerance: abs=...
    assert found == pytest.approx(expected, rel=1e-5, abs=0)
