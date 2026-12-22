"""Experimental design of NEES, V&V 20 and precision studies (ADR-0021, roadmap WP00).

Adversarial fixtures A04 (NEES from repeated, dependent samples), A05 (a V&V 20 comparison
whose errors may be correlated) and A06 (one precision presented as a sweep), each of which
was ``verified`` before ADR-0021. Expected values are derived by hand; the correlated
validation uncertainty is checked against a NumPy quadratic form, written independently of
the implementation's sum of terms.
"""

from __future__ import annotations

import math
from typing import Any

import pytest

from ykn.evidence.order import check_study


def _nees(samples: list[dict[str, Any]], **fields: Any) -> dict[str, Any]:
    return {"kind": "nees", "statistic": "nees", "confidence": 0.95, "samples": samples, **fields}


def _distinct(count: int, run: bool = True) -> list[dict[str, Any]]:
    """``count`` different 2-D errors, each with NEES exactly 2 under the identity."""
    rows = []
    for k in range(count):
        angle = 2.0 * math.pi * k / count
        row: dict[str, Any] = {
            "error": [math.sqrt(2.0) * math.cos(angle), math.sqrt(2.0) * math.sin(angle)],
            "covariance": [[1.0, 0.0], [0.0, 1.0]],
        }
        if run:
            row["run"] = f"mc-{k}"
        rows.append(row)
    return rows


def test_nees_from_one_sample_repeated_a_hundred_times_is_conditional() -> None:
    # A04: the summed NEES is 200 for 200 degrees of freedom, inside the band, so the
    # numbers alone passed before ADR-0021
    repeated = [{"error": [1.0, 1.0], "covariance": [[1.0, 0.0], [0.0, 1.0]]}] * 100
    found = check_study(_nees(repeated))
    assert found["verdict"] == "conditional"
    assert found["values"]["sum"] == pytest.approx(200.0)
    assert any("99 sample(s) repeat another exactly" in r for r in found["reasons"])
    assert any("not declared independent" in r for r in found["reasons"])
    labelled = [dict(r, run=f"mc-{k}") for k, r in enumerate(repeated)]
    declared = check_study(_nees(labelled, independence="independent_runs"))
    assert declared["verdict"] == "conditional"  # distinct labels do not make copies independent


def test_nees_over_distinct_independent_runs_is_verified() -> None:
    found = check_study(_nees(_distinct(50), independence="independent_runs"))
    assert found["verdict"] == "verified"
    assert found["values"]["sum"] == pytest.approx(100.0)
    assert found["values"]["independent_runs"] == 50


def test_nees_samples_that_share_a_run_or_follow_one_run_are_conditional() -> None:
    shared = _distinct(50)
    for row in shared[25:]:
        row["run"] = "mc-0"
    found = check_study(_nees(shared, independence="independent_runs"))
    assert found["verdict"] == "conditional"
    assert found["values"]["independent_runs"] == 25
    series = check_study(_nees(_distinct(50, run=False), independence="time_series"))
    assert series["verdict"] == "conditional"
    assert "autocorrelated" in series["reasons"][0]


def test_nees_design_errors_are_invalid_and_failing_numbers_still_fail() -> None:
    missing = check_study(_nees(_distinct(10, run=False), independence="independent_runs"))
    assert missing["verdict"] == "invalid"
    assert "run" in missing["reasons"][0]
    assert check_study(_nees(_distinct(10), independence="iid"))["verdict"] == "invalid"
    # every NEES 2 * 25 = 50 for 2 degrees of freedom each: optimistic, whatever the design
    loud = [dict(r, error=[5 * v for v in r["error"]]) for r in _distinct(10)]
    assert check_study(_nees(loud))["verdict"] == "not_verified"


# --- V&V 20 --------------------------------------------------------------------------------

BASE = {
    "kind": "validation",
    "simulation": 10.0,
    "measured": 9.5,
    "u_num": 0.3,
    "u_input": 0.3,
    "u_measured": 0.1,
    "required": 2.0,
    "confidence": 0.95,
    "error_distribution": "normal",
}


def test_a_validation_without_independence_or_correlations_is_conditional() -> None:
    # A05: the root-sum-square was taken for granted before ADR-0021
    found = check_study(BASE)
    assert found["verdict"] == "conditional"
    assert found["values"]["validation_uncertainty"] == pytest.approx(math.sqrt(0.19))
    (reason,) = found["reasons"]
    assert "independent" in reason
    declared = check_study({**BASE, "independence": "declared"})
    assert declared["verdict"] == "verified"
    assert declared["values"]["validation_uncertainty"] == pytest.approx(math.sqrt(0.19))


@pytest.mark.parametrize(
    ("correlations", "variance"),
    [
        # 0.09 + 0.09 + 0.01 + 2 (0.5)(0.3)(0.3): input and numerical errors move together
        ({"u_num,u_input": 0.5}, 0.28),
        # delta_D enters E with a minus sign: a positive correlation with it cancels
        ({"u_input,u_measured": 0.5}, 0.16),
        ({"u_num,u_measured": -1.0}, 0.19 + 2 * 0.3 * 0.1),
    ],
)
def test_correlated_errors_follow_gum_eq_16(
    correlations: dict[str, float], variance: float
) -> None:
    found = check_study({**BASE, "correlations": correlations})
    assert found["verdict"] == "verified"
    assert found["values"]["validation_uncertainty"] == pytest.approx(math.sqrt(variance))
    # independent oracle: c^T diag(u) R diag(u) c with c = (1, 1, -1),
    # written as the double sum of GUM eq. 16 (no numpy: CI does not install it)
    names = ["u_num", "u_input", "u_measured"]
    r = [[1.0 if i == j else 0.0 for j in range(3)] for i in range(3)]
    for key, value in correlations.items():
        i, j = (names.index(n) for n in key.split(","))
        r[i][j] = r[j][i] = value
    u = [float(BASE[n]) for n in names]
    c = [1.0, 1.0, -1.0]
    expected = math.sqrt(
        sum(c[i] * u[i] * r[i][j] * u[j] * c[j] for i in range(3) for j in range(3))
    )
    assert found["values"]["validation_uncertainty"] == pytest.approx(expected)


def test_broken_correlations_are_invalid() -> None:
    bad = {"u_num,u_input": 0.9, "u_num,u_measured": 0.9, "u_input,u_measured": -0.9}
    assert check_study({**BASE, "correlations": bad})["verdict"] == "invalid"
    assert check_study({**BASE, "correlations": {"u_num,u_input": 1.5}})["verdict"] == "invalid"
    assert check_study({**BASE, "correlations": {"u_num,u_x": 0.1}})["verdict"] == "invalid"
    both = {**BASE, "independence": "declared", "correlations": {"u_num,u_input": 0.1}}
    assert check_study(both)["verdict"] == "invalid"
    assert check_study({**BASE, "independence": "yes"})["verdict"] == "invalid"


def test_a_validation_set_needs_the_same_statement() -> None:
    points = [
        {
            "condition": c,
            "simulation": 1.0,
            "measured": 1.0,
            "u_num": 0.1,
            "u_input": 0.1,
            "u_measured": 0.1,
        }
        for c in ("a", "b")
    ]
    study = {"kind": "validation_set", "points": points, "required": 1.0}
    level = {"confidence": 0.95, "error_distribution": "normal"}
    assert len(check_study(study)["reasons"]) == 2  # silent on independence and on confidence
    for part in (level, {"independence": "declared"}):
        found = check_study({**study, **part})
        assert (found["verdict"], len(found["reasons"])) == ("conditional", 1)
    assert check_study({**study, **level, "independence": "declared"})["verdict"] == "verified"


# --- precision -----------------------------------------------------------------------------


def test_one_precision_is_not_a_sweep() -> None:
    # A06: one 53-bit result was verified as a sweep before ADR-0021
    one = {
        "kind": "precision",
        "reference": "0.1",
        "tolerance": 1e-6,
        "production_bits": 53,
        "results": [{"bits": 53, "value": "0.1"}],
    }
    found = check_study(one)
    assert found["verdict"] == "invalid"
    assert "two or more precisions" in found["reasons"][0]
    two = {**one, "results": [{"bits": 53, "value": "0.1"}, {"bits": 113, "value": "0.1"}]}
    assert check_study(two)["verdict"] == "verified"
    missing = {k: v for k, v in two.items() if k != "production_bits"}
    assert "production_bits" in check_study(missing)["reasons"][0]


def test_repeated_samples_are_found_by_value_and_runs_by_name() -> None:
    # second reading, 21 December: copies written differently ("1", "1.0", 1) were distinct
    forms: list[Any] = [1, 1.0, "1", "1.0", "1.00", "1e0"]
    copies = [
        {
            "error": [forms[k % len(forms)], forms[(k + 1) % len(forms)]],
            "covariance": [[1.0, 0.0], [0.0, 1.0]],
            "run": f"mc-{k}",
        }
        for k in range(100)
    ]
    found = check_study(_nees(copies, independence="independent_runs"))
    assert found["values"]["sum"] == pytest.approx(200.0)
    assert found["verdict"] == "conditional"
    assert any("99 sample(s) repeat another exactly" in r for r in found["reasons"])
    # run 1 and run "1" are one run
    pair = _distinct(2)
    pair[0]["run"], pair[1]["run"] = 1, "1"
    shared = check_study(_nees(pair, independence="independent_runs"))
    assert shared["values"]["independent_runs"] == 1
    assert shared["verdict"] == "conditional"
