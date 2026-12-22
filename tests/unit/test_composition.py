"""Assume-guarantee composition of component claims (ADR-0029)."""

from __future__ import annotations

import copy
import random
from collections.abc import Callable
from fractions import Fraction
from typing import Any

import pytest

from ykn._core.enums import ConditionKind
from ykn.contracts.spec import Condition, Constraint, Variable
from ykn.evidence.composition import evaluate
from ykn.evidence.studybase import Invalid

SURROGATE, ORBIT = "lunar.surrogate#accuracy", "orbit.propagate#error_growth"


def _le(terms: dict[str, Any], value: Any, op: str = "<=") -> dict[str, Any]:
    return {"terms": terms, "op": op, "value": value}


def _claim(claim_id: str, scope: dict[str, Any], support: str = "supported") -> dict[str, Any]:
    return {
        "claim_id": claim_id,
        "proposition": f"what {claim_id} says",
        "scope": scope,
        "support": support,
        "evidence": [],
    }


def _km(low: int, high: int) -> dict[str, Any]:
    return {"quantity": {"interval": [low, high], "unit": "km"}}


def _nm(low: float, high: float) -> dict[str, Any]:
    return {"quantity": {"interval": [low, high], "unit": "nm/s^2"}}


def _lunar() -> tuple[dict[str, Any], dict[str, Any]]:
    """A gravity surrogate feeds an orbit propagator: the example of the module."""
    document = {
        "schema": "ykn-composition/1",
        "composition_id": "lunar.position_error",
        "proposition": "the position error after a day is at most 1 m between 20 and 100 km",
        "scope": {"altitude": _km(20, 100), "dtype": {"set": ["float64"]}},
        "units": {"accel_error": "nm/s^2", "position_error": "m"},
        "components": [
            {
                "claim_id": SURROGATE,
                "gives": ["accel_error"],
                "guarantee": [_le({"accel_error": 1}, 0, ">="), _le({"accel_error": 1}, 1)],
            },
            {
                "claim_id": ORBIT,
                "gives": ["position_error"],
                "rename": {"acc": "accel_error"},
                "guarantee": [_le({"position_error": 1, "accel_error": -0.5}, 0.2)],
            },
        ],
        "guarantee": [_le({"position_error": 1}, 1)],
    }
    claims = {
        SURROGATE: _claim(
            SURROGATE, {"altitude": _km(15, 100), "dtype": {"set": ["float32", "float64"]}}
        ),
        ORBIT: _claim(ORBIT, {"acc": _nm(0, 10), "dtype": {"set": ["float64"]}}),
    }
    return document, claims


def _changed(change: Callable[[dict[str, Any], dict[str, Any]], object]) -> dict[str, Any]:
    document, claims = _lunar()
    change(document, claims)
    return evaluate(document, claims, {})


def test_an_error_budget_that_adds_up() -> None:
    document, claims = _lunar()
    kept = copy.deepcopy((document, claims))
    found = evaluate(document, claims, {})
    assert (document, claims) == kept
    assert (found["verdict"], found["reasons"]) == ("holds", [])
    (whole,) = found["guarantee"]
    assert whole == {
        "constraint": "position_error <= 1",
        "shown": True,
        "bounds": [
            {
                "bound": "position_error <= 0.7",
                "from": [
                    {"times": "0.5", "of": f"{SURROGATE}: accel_error <= 1"},
                    {"times": "1", "of": f"{ORBIT}: position_error - 0.5*accel_error <= 0.2"},
                ],
            }
        ],
    }
    # the propagator was shown for errors up to 10 nm/s^2; the surrogate keeps them below 1
    needs = {
        n["constraint"]: [b["bound"] for b in n["bounds"]] for n in found["components"][1]["needs"]
    }
    assert needs == {
        "accel_error within [0, 10] nm/s^2": ["accel_error >= 0", "accel_error <= 1"],
        "dtype within {float64}": ["dtype within {float64}"],
    }
    assert found["components"][0]["proposition"] == f"what {SURROGATE} says"
    assert [c["silent_on"] for c in found["components"]] == [[], ["altitude"]]
    assert found["joint_confidence"] is None


def test_a_promise_that_is_too_large_comes_with_a_point_that_breaks_it() -> None:
    found = _changed(lambda d, _: d.update(guarantee=[_le({"position_error": 1}, 0.5)]))
    assert found["verdict"] == "not_shown"
    (reason,) = found["reasons"]
    assert reason.startswith("the whole promises position_error <= 0.5, which does not follow: at ")
    assert "accel_error = 1," in reason
    assert found["guarantee"] == [
        {"constraint": "position_error <= 0.5", "shown": False, "bounds": []}
    ]


@pytest.mark.parametrize(
    ("change", "reason"),
    [
        (
            lambda d, c: d["scope"].update(altitude=_km(10, 100)),
            f"{SURROGATE} was shown only for altitude within [15, 100] km; "
            "here it lies within [10, 100]",
        ),
        (
            lambda d, c: d["scope"].update(dtype={"set": ["float32", "float64"]}),
            f"{ORBIT} was shown only for dtype within {{float64}}; "
            "the whole is about dtype within {float32, float64}",
        ),
        (
            lambda d, c: d["scope"].pop("dtype"),
            f"{ORBIT} was shown only for dtype within {{float64}}; nothing before it bounds dtype",
        ),
        (
            lambda d, c: c[ORBIT]["scope"].update(acc=_nm(0, 0.1)),
            f"{ORBIT} was shown only for accel_error within [0, 0.1] nm/s^2 (its acc); "
            "here it lies within [0, 1]",
        ),
        (
            lambda d, c: d["components"][0]["guarantee"].pop(0),
            f"{ORBIT} was shown only for accel_error within [0, 10] nm/s^2 (its acc); "
            "nothing before it bounds accel_error",
        ),
        (
            lambda d, c: c[ORBIT]["scope"].update(degree={"points": [50, 100]}),
            f"{ORBIT} was shown only for degree within {{50, 100}}; "
            "nothing before it bounds degree",
        ),
        (
            lambda d, c: d["components"][1]["rename"].update(accel="accel_error"),
            f"rename names accel, no dimension of {ORBIT}",
        ),
        (
            lambda d, c: d["components"][1].update(assume=[_le({"accel_error": 1}, "1/2")]),
            f"{ORBIT} needs accel_error <= 0.5, which does not follow: at accel_error = 1,",
        ),
    ],
)
def test_a_component_is_used_only_where_its_claim_was_shown(change: Any, reason: str) -> None:
    found = _changed(change)
    assert found["verdict"] == "not_shown"
    assert any(r.startswith(reason) for r in found["reasons"]), found["reasons"]


def test_tested_points_are_met_only_by_a_value() -> None:
    def at(values: list[int]) -> str:
        def change(d: dict[str, Any], c: dict[str, Any]) -> None:
            d["scope"]["degree"] = {"points": values}
            c[ORBIT]["scope"]["degree"] = {"points": [50, 100]}

        return str(_changed(change)["verdict"])

    assert (at([50]), at([100, 50]), at([50, 60]), at([60])) == (
        "holds",
        "holds",
        "not_shown",
        "not_shown",
    )

    def given(value: int, op: str = "==") -> str:
        """The surrogate decides the degree and says which one it takes."""

        def change(d: dict[str, Any], c: dict[str, Any]) -> None:
            d["components"][0]["gives"].append("degree")
            d["components"][0]["guarantee"] += [_le({"degree": 1}, value, op)]
            c[ORBIT]["scope"]["degree"] = {"points": [50, 100]}

        return str(_changed(change)["verdict"])

    assert (given(100), given(60), given(100, "<=")) == ("holds", "not_shown", "not_shown")


def test_what_is_shown_is_said_as_it_is() -> None:
    """Bounds other than zero, a term with a minus in front, versions and mixed sets."""

    def change(d: dict[str, Any], c: dict[str, Any]) -> None:
        d["scope"]["numpy"] = {"version_range": ["2.0", "2.4"]}
        d["scope"]["python"] = {"version_range": ["3.11", None]}
        d["scope"]["mode"] = {"set": [1, "auto"]}
        c[ORBIT]["scope"].update({k: d["scope"][k] for k in ("numpy", "python", "mode")})
        d["components"][0]["guarantee"][0] = _le({"accel_error": 1}, 0.25, ">=")
        d["components"][1]["assume"] = [_le({"accel_error": -1}, "-1/5")]
        d["guarantee"].append(_le({"position_error": 1, "accel_error": -1}, 3, "<"))
        d["guarantee"].append(_le({"position_error": 0.5}, "5/7"))

    found = _changed(change)
    assert (found["verdict"], found["reasons"]) == ("holds", [])
    needs = found["components"][1]["needs"]
    assert all(need["shown"] is True for need in needs)
    assert {n["constraint"]: [b["bound"] for b in n["bounds"]] for n in needs} == {
        "accel_error within [0, 10] nm/s^2": ["accel_error >= 0.25", "accel_error <= 1"],
        "dtype within {float64}": ["dtype within {float64}"],
        "mode within {1, auto}": ["mode within {1, auto}"],
        "numpy within versions 2.0 <= v < 2.4": ["numpy within versions 2.0 <= v < 2.4"],
        "python within versions 3.11 <= v": ["python within versions 3.11 <= v"],
        "-accel_error <= -0.2": ["-accel_error <= -0.25"],
    }
    assert found["guarantee"][1]["bounds"][0]["bound"] == "position_error - accel_error <= 0.075"
    assert found["guarantee"][2]["constraint"] == "0.5*position_error <= 5/7"
    assert found["guarantee"][2]["bounds"][0]["bound"] == "0.5*position_error <= 0.35"

    def fail(d: dict[str, Any], c: dict[str, Any]) -> None:
        d["scope"].pop("dtype")

    found = _changed(fail)
    assert [n["shown"] for n in found["components"][1]["needs"]] == [True, False]


def test_units_must_be_the_same_on_both_sides() -> None:
    def verdict(unit: str | None, there: str) -> tuple[str, list[str]]:
        def change(d: dict[str, Any], c: dict[str, Any]) -> None:
            d["units"] = {} if unit is None else {"accel_error": unit}
            c[ORBIT]["scope"]["acc"] = {"quantity": {"interval": [0, 10], "unit": there}}

        found = _changed(change)
        return found["verdict"], found["reasons"]

    assert verdict("mm/s^2", "mm/s^2") == ("holds", [])
    for unit in ("nm/s^2", None):
        found, (reason,) = verdict(unit, "mm/s^2")
        assert found == "not_shown"
        assert reason.endswith(f"its unit is {unit or 'not stated'} here, mm/s^2 there")


@pytest.mark.parametrize(
    ("change", "reason"),
    [
        (
            # at most 1 and at least a fiftieth of the altitude: above 50 km no value is left
            lambda d, c: d["components"][0]["guarantee"].extend(
                [_le({"accel_error": 50, "altitude": -1}, 0, ">=")]
            ),
            "at altitude = ",
        ),
        (
            lambda d, c: d["components"][0]["guarantee"].append(_le({"altitude": 1}, 50)),
            "at altitude = ",
        ),
        (
            lambda d, c: d.update(assume=[_le({"altitude": 1}, 10, "<")]),
            "the assumptions of the whole cannot hold together: "
            "scope: altitude within [20, 100] km; assumed: altitude < 10",
        ),
    ],
    ids=["no-output", "restricted-input", "no-input"],
)
def test_nothing_follows_from_what_cannot_happen(change: Any, reason: str) -> None:
    """Each document would otherwise "prove" its promise for want of a counterexample."""
    found = _changed(change)
    assert found["verdict"] == "vacuous"
    assert found["reasons"][0].startswith(reason), found["reasons"]
    assert found["guarantee"][0]["shown"] is False


def test_conditions_that_exclude_each_other_make_it_vacuous() -> None:
    def condition(name: str, op: str, value: int) -> Condition:
        limit = Constraint((("n", 1),), op, value)
        size = (("n", Variable("stats.sample_size")),)
        return Condition(name, ConditionKind.ANALYTIC, "a limit", None, (limit,), size)

    document, claims = _lunar()
    large, small = condition("A.large", ">=", 30), condition("A.small", "<=", 10)
    found = evaluate(document, claims, {SURROGATE: [large], ORBIT: None})
    assert (found["verdict"], found["conditions"]) == ("holds", ["A.large"])
    assert found["conditions_not_declared"] == [ORBIT]
    found = evaluate(document, claims, {SURROGATE: [large], ORBIT: [small]})
    assert found["verdict"] == "vacuous"
    assert "A.large: n >= 30; A.small: n <= 10" in found["reasons"][0]


def test_every_component_claim_must_be_supported() -> None:
    found = _changed(lambda d, c: c[ORBIT].update(support="review_required"))
    assert (found["verdict"], found["reasons"]) == ("open", [f"{ORBIT} is review_required"])
    assert found["guarantee"][0]["shown"] is True  # the argument itself is sound
    found = _changed(lambda d, c: c.pop(ORBIT))
    assert (found["verdict"], found["reasons"]) == ("open", [f"no claim {ORBIT} in the audit"])
    found = _changed(lambda d, c: c[ORBIT].update(scope={}))
    assert found["verdict"] == "not_shown"  # its rename names a dimension it does not state
    assert any("states no target scope" in r for r in found["reasons"])


def test_the_confidences_behind_the_components_add_up() -> None:
    def record(confidence: str | None, **changes: Any) -> dict[str, Any]:
        values = {} if confidence is None else {"confidence": confidence}
        return {
            "counted": True,
            "outcome": "pass",
            "applicability": "applicable",
            "supports": not changes,  # neither stale nor left out by the audit
            "study": {"values": values},
            **changes,
        }

    def change(d: dict[str, Any], c: dict[str, Any]) -> None:
        c[SURROGATE]["evidence"] = [record("0.95"), record(None), record("0.5", counted=False)]
        c[ORBIT]["evidence"] = [
            record("0.99"),
            record("0.5", applicability="stale"),
            {"study": None},
        ]

    assert _changed(change)["joint_confidence"] == {"records": 2, "at_least": "0.94"}


def test_one_claim_may_be_used_twice() -> None:
    """Two passes of one filter: its records count once."""
    claim = _claim("f.filter#gain", {"noise": {"interval": [0, 4]}})
    claim["evidence"] = [
        {
            "counted": True,
            "outcome": "pass",
            "applicability": "applicable",
            "supports": True,
            "study": {"values": {"confidence": "0.95"}},
        }
    ]
    document = {
        "schema": "ykn-composition/1",
        "composition_id": "f.twice",
        "proposition": "two passes halve the noise twice",
        "scope": {"noise": {"interval": [0, 4]}},
        "components": [
            {
                "claim_id": "f.filter#gain",
                "gives": [after],
                "rename": {"noise": before},
                "guarantee": [_le({after: 1}, 0, ">="), _le({after: 1, before: "-1/2"}, 0)],
            }
            for before, after in (("noise", "once"), ("once", "twice"))
        ],
        "guarantee": [_le({"twice": 1}, 1)],
    }
    found = evaluate(document, {"f.filter#gain": claim}, {})
    assert (found["verdict"], found["reasons"]) == ("holds", [])
    assert found["joint_confidence"] == {"records": 1, "at_least": "0.95"}


def test_numbers_mean_what_is_written() -> None:
    """0.1 + 0.2 <= 0.3 is false for the binary floats and true for the numbers written."""

    def change(d: dict[str, Any], c: dict[str, Any]) -> None:
        d["components"][0]["guarantee"] = [
            _le({"accel_error": 1}, 0, ">="),
            _le({"accel_error": 1}, 0.1),
        ]
        d["components"][1]["guarantee"] = [_le({"position_error": 1, "accel_error": -1}, 0.2)]
        d["guarantee"] = [_le({"position_error": 1}, 0.3)]
        c[ORBIT]["scope"]["acc"] = _nm(0, 0.1)

    assert 0.1 + 0.2 > 0.3
    found = _changed(change)
    assert (found["verdict"], found["guarantee"][0]["bounds"][0]["bound"]) == (
        "holds",
        "position_error <= 0.3",
    )


def test_an_equation_is_shown_from_both_sides() -> None:
    def change(d: dict[str, Any], c: dict[str, Any]) -> None:
        d["components"][1]["guarantee"] = [
            _le({"position_error": 2, "accel_error": "-1/3"}, 0, "==")
        ]
        d["guarantee"] = [_le({"position_error": 6, "accel_error": -1}, 0, "==")]

    found = _changed(change)
    assert found["verdict"] == "holds"
    (whole,) = found["guarantee"]
    assert [b["bound"] for b in whole["bounds"]] == [
        "6*position_error - accel_error <= 0",
        "6*position_error - accel_error >= 0",
    ]
    assert [b["from"][0]["times"] for b in whole["bounds"]] == ["3", "3"]


@pytest.mark.parametrize(
    ("change", "message"),
    [
        (lambda d: d.update(schema="ykn-composition/2"), "schema must be"),
        (lambda d: d.update(note="x"), "a composition has the fields"),
        (lambda d: d.pop("scope"), "a composition has the fields"),
        (lambda d: d.update(composition_id="No"), "composition_id"),
        (lambda d: d.update(proposition=" "), "proposition"),
        (lambda d: d.update(scope={"a": {"interval": [2, 1]}}), "scope: "),
        (lambda d: d.update(components=[]), "components must be a list"),
        (lambda d: d["components"].reverse(), f"{ORBIT}.guarantee uses accel_error, which"),
        (lambda d: d["components"][0].pop("gives"), "has claim_id, gives, guarantee"),
        (lambda d: d["components"][0].update(gives=[]), "gives must be a list"),
        (lambda d: d["components"][0].update(gives=["accel_error", 3]), "gives must be a list"),
        (lambda d: d["components"][0].update(gives=["a b", "c"]), "gives must be a list"),
        (
            lambda d: d["components"][0].update(
                gives=["accel_error", *(f"v{i}" for i in range(46))]
            ),
            "more than 48 variables or 256 inequalities",
        ),
        (
            lambda d: [
                d["components"].insert(
                    0,
                    {
                        "claim_id": f"m.f{i}#x",
                        "gives": [f"g{i}"],
                        "guarantee": [_le({f"g{i}": 1}, k) for k in range(32)],
                    },
                )
                for i in range(8)
            ],
            "more than 48 variables or 256 inequalities",
        ),
        (lambda d: d["components"][1].update(gives=["accel_error"]), "which is known before it"),
        (lambda d: d["components"][0].update(gives=["altitude"]), "which is known before it"),
        (lambda d: d["components"][0].update(gives=["acel_error"]), "uses accel_error, which"),
        (lambda d: d["components"][0].update(guarantee=[]), "must be a list of 1 to"),
        (lambda d: d["components"][0].update(assume=[_le({"later": 1}, 1)]), "uses later"),
        (lambda d: d.update(guarantee=[_le({"typo": 1}, 1)]), "guarantee uses typo"),
        (lambda d: d.update(guarantee=[_le({"position_error": 0}, 1)]), "must not be zero"),
        (lambda d: d.update(guarantee=[_le({"position_error": 1}, 1, "!=")]), "op must be one of"),
        (lambda d: d.update(guarantee=[_le({"position_error": True}, 1)]), "a number of"),
        (lambda d: d.update(guarantee=[_le({"position_error": 1}, None)]), "a number of"),
        (lambda d: d.update(guarantee=[_le({"position_error": 1}, float("inf"))]), "a number of"),
        (lambda d: d.update(guarantee=[_le({"position_error": 1}, "1/0")]), "a number of"),
        (lambda d: d.update(guarantee=[_le({"position error": 1}, 1)]), "not a variable name"),
        (lambda d: d.update(guarantee=[{"terms": {"position_error": 1}}]), "terms, op and value"),
        (lambda d: d.update(guarantee=[_le({}, 1)]), "must name 1 to"),
        (lambda d: d["components"][1].update(rename=["acc"]), "must map names to texts"),
        (lambda d: d["components"][1].update(rename={"acc": 3}), "must map names to texts"),
        (
            lambda d: d.update(
                scope={"h": {"quantity": {"interval": [0, 1], "unit": "km"}}}, units={"h": "m"}
            ),
            "units gives h in m, scope in km",
        ),
    ],
)
def test_a_document_that_cannot_be_read_is_refused(change: Any, message: str) -> None:
    document, claims = _lunar()
    change(document)
    with pytest.raises(Invalid) as caught:
        evaluate(document, claims, {})
    assert message in str(caught.value)


def test_a_chain_gives_the_bound_of_the_closed_form() -> None:
    """e_i <= L_i e_(i-1) + d_i with e_0 <= d_0 gives e_n <= sum of d_i times the later L_j."""
    rng = random.Random(29)
    for _ in range(60):
        length = rng.randint(1, 8)
        gains = [Fraction(rng.randint(0, 40), 10) for _ in range(length)]
        errors = [Fraction(rng.randint(0, 100), 1000) for _ in range(length)]
        bound, components, claims = errors[0], [], {}
        for i, (gain, error) in enumerate(zip(gains, errors, strict=True)):
            if i:
                bound = gain * bound + error
            name, terms = f"m.step{i}#error", {f"e{i}": 1}
            if i and gain:
                terms[f"e{i - 1}"] = str(-gain)  # type: ignore[assignment]
            components.append(
                {
                    "claim_id": name,
                    "gives": [f"e{i}"],
                    "guarantee": [_le(terms, str(error)), _le({f"e{i}": 1}, 0, ">=")],
                }
            )
            claims[name] = _claim(name, {"x": {"any": True}})
        document = {
            "schema": "ykn-composition/1",
            "composition_id": "m.chain",
            "proposition": "the last error is bounded",
            "scope": {"x": {"interval": [0, 1]}},
            "components": components,
            "guarantee": [_le({f"e{length - 1}": 1}, str(bound))],
        }
        assert evaluate(document, claims, {})["verdict"] == "holds"
        if bound:
            document["guarantee"] = [_le({f"e{length - 1}": 1}, str(bound), "<")]
            assert evaluate(document, claims, {})["verdict"] == "not_shown"
