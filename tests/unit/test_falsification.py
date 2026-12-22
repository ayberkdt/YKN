"""The ``falsification`` study: the audit draws the inputs again, judges the margins (ADR-0024)."""

from __future__ import annotations

import hashlib
import itertools
import math
import random
from typing import Any

import pytest

from ykn.evidence.falsification import candidates, read_search
from ykn.evidence.order import check_study, encode, fits
from ykn.evidence.pytest_plugin import falsify


def _run(margin: Any, **fields: Any) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """The study a test would report for ``margin``, and the inputs it was asked at."""
    study: dict[str, Any] = {
        "kind": "falsification",
        "statement": "the margin is not negative",
        "box": {"x": [0.0, 1.0]},
        "trials": 100,
        "directed": 0,
        "max_failure_rate": 0.05,
        "confidence": 0.95,
        **fields,
    }
    plan = read_search(encode(study))
    search = candidates(plan.box, plan.seed, plan.trials, plan.directed)
    points = [next(search)]
    margins = []
    while True:
        margins.append(margin(**points[-1]))
        try:
            points.append(search.send(margins[-1]))
        except StopIteration:
            break
    study["margins"] = margins
    return encode(study), points


def test_no_failure_bounds_the_rate_and_nothing_more() -> None:
    study, points = _run(lambda x: 1.0 + x)
    found = check_study(study)
    assert (found["verdict"], found["reasons"]) == ("verified", [])
    values = found["values"]
    # P(no failure in 100 inputs) = (1 - p)^100 = 0.05 at the bound
    assert (1.0 - values["failure_rate_upper"]) ** 100 == pytest.approx(0.05, rel=1e-9)
    assert values["failures"] == 0
    # Hoeffding's bound (Corso et al., eq. 17) holds too and is wider: 2 exp(-2 N p^2) = 0.05
    hoeffding = math.sqrt(math.log(2 / 0.05) / (2 * 100))
    assert values["failure_rate_upper"] < hoeffding
    lowest = min(points, key=lambda p: p["x"])
    assert values["at"] == lowest
    assert values["min_margin"] == 1.0 + lowest["x"]


def test_too_few_inputs_do_not_show_the_declared_rate() -> None:
    study, _ = _run(lambda x: 1.0, trials=20)
    found = check_study(study)
    assert found["verdict"] == "not_verified"
    assert "20 random inputs without a failure" in found["reasons"][0]
    assert check_study(_run(lambda x: 1.0, trials=59)[0])["verdict"] == "verified"
    assert check_study(_run(lambda x: 1.0, trials=58)[0])["verdict"] == "not_verified"


def test_the_random_inputs_are_those_of_the_seed() -> None:
    study, points = _run(lambda x, y: 1.0, box={"y": [2.0, 4.0], "x": [-1.0, 1.0]}, seed=7)
    rng = random.Random(7)
    expected = []
    for _ in range(100):  # the axes in name order
        x, y = rng.random(), rng.random()
        expected.append({"x": -1.0 + 2.0 * x, "y": 2.0 + 2.0 * y})
    assert points == expected
    assert check_study(study)["values"]["seed"] == 7
    # the generator is the one the language documents as reproducible
    assert random.Random(1).random() == 0.13436424411240122


def test_the_sequence_of_inputs_is_frozen() -> None:
    """A record holds margins only: the inputs are drawn again, by the code of that day.

    When this test fails, every search recorded so far can no longer be read. Keep the old
    generator for them, or give the new one a study kind of its own.
    """
    box = {"n": {"integer": [-3, 4]}, "s": {"log": [0.001, 1000.0]}, "x": [-1.0, 2.0]}
    study, points = _run(
        lambda n, s, x: abs(n) + abs(x), statement="frozen", box=box, trials=3, directed=9
    )
    assert read_search(study).seed == 5159407869019438445
    near, far = 0.7039505714796324, -0.04604942852036753
    expected = [
        (-1, 0.0016746947529062658, near),
        (4, 0.0010960842743382032, 0.1376002565550971),
        (4, 1.4364535536538778, 1.7446922847266748),
        # around the lowest: each axis up, then down; a step that gains is kept
        (1, 0.0016746947529062658, near),
        (-3, 0.0016746947529062658, near),
        (-1, 0.0529584980471669, near),
        (-1, 0.001, near),
        (-1, 0.0016746947529062658, 1.4539505714796324),
        (-1, 0.0016746947529062658, far),
        (1, 0.0016746947529062658, far),
        (-3, 0.0016746947529062658, far),
        (-1, 0.0529584980471669, far),
    ]
    assert [(p["n"], p["x"]) for p in points] == [(n, x) for n, _, x in expected]
    # exp and log may differ in the last place between platforms
    assert [p["s"] for p in points] == pytest.approx([s for _, s, _ in expected], rel=1e-12)

    def plateau(x: float, y: float) -> float:
        return float(int(8 * abs(x - 0.3)) + int(8 * abs(y - 0.6)))

    # long enough for the step to run out and the search to start again elsewhere, with ties
    box = {"x": [0.0, 1.0], "y": [0.0, 1.0]}
    _, points = _run(plateau, statement="frozen", box=box, trials=4, directed=600)
    assert len(points) == 604
    assert hashlib.sha256(repr(points).encode()).hexdigest() == (
        "1b00d04c0effac4b6fbfde4d97ec009b3929daadd62e302909e2d6952a705681"
    )


def test_a_derived_seed_is_a_digest_of_the_plan() -> None:
    study, _ = _run(lambda x: 1.0, trials=60, directed=3)
    plan = '["the margin is not negative",[["x","uniform","0.0","1.0"]],60,3]'
    digest = hashlib.sha256(b"ykn-falsification/1\n" + plan.encode()).digest()
    assert read_search(study).seed == int.from_bytes(digest[:8], "big") // 2


def test_a_margin_can_be_neither_dropped_nor_added() -> None:
    study, points = _run(lambda x: x - 0.02)
    margins = study["margins"]
    failing = [i for i, m in enumerate(margins) if float(m) < 0.0]
    assert failing, "the example needs a failing input"
    assert check_study(study)["verdict"] == "not_verified"
    hidden = {**study, "margins": [m for i, m in enumerate(margins) if i not in failing]}
    found = check_study(hidden)
    assert (found["verdict"], "missing or added" in found["reasons"][0]) == ("invalid", True)
    longer = {**study, "trials": 101}
    assert check_study(longer)["verdict"] == "invalid"
    extra = {**study, "directed": 5, "margins": [*margins, "1.0"]}
    assert check_study(extra)["verdict"] == "invalid"
    assert len(points) == 100


def test_the_directed_phase_finds_a_failure_the_random_one_misses() -> None:
    def margin(x: float, y: float) -> float:
        return math.hypot(x - 0.7312, y - 0.2087) - 1e-4

    box = {"x": [0.0, 1.0], "y": [0.0, 1.0]}
    study, points = _run(margin, box=box, trials=60, directed=140)
    assert min(margin(**p) for p in points[:60]) > 0.0
    found = check_study(study)
    assert found["verdict"] == "not_verified"
    values = found["values"]
    assert (values["failures"], values["found_by"]) == (0, "directed")
    worst = values["counterexamples"][0]
    assert math.hypot(worst["point"]["x"] - 0.7312, worst["point"]["y"] - 0.2087) < 1e-4
    assert worst["margin"] == min(margin(**p) for p in points)
    # what the directed inputs find says nothing about the rate
    assert values["failure_rate_upper"] == pytest.approx(1.0 - 0.05 ** (1 / 60), rel=1e-9)


def test_a_failure_belongs_to_the_phase_that_found_it() -> None:
    def study_with(margins: dict[int, float]) -> dict[str, Any]:
        number = itertools.count()
        study, _ = _run(lambda x: margins.get(next(number), 1.0), trials=60, directed=10)
        return check_study(study)

    # the last random input and the first directed one
    last = study_with({59: -1.0})
    assert (last["values"]["failures"], last["values"]["found_by"]) == (1, "random")
    first = study_with({60: -1.0})
    assert (first["values"]["failures"], first["values"]["found_by"]) == (0, "directed")
    assert "0 of 60 random and 1 of 10 directed inputs fail" in first["reasons"][0]
    # a margin of zero is not negative
    zero = study_with({5: 0.0})
    assert (zero["verdict"], zero["values"]["min_margin"]) == ("verified", 0.0)
    # the worst comes first, and no more than five are listed
    many = study_with({i: -1.0 - i for i in range(8)})
    assert [c["margin"] for c in many["values"]["counterexamples"]] == [
        -8.0,
        -7.0,
        -6.0,
        -5.0,
        -4.0,
    ]
    assert "(margin -8)" in many["reasons"][0]
    assert "8 of 60 random and 0 of 10 directed inputs fail" in many["reasons"][0]


def test_the_directed_phase_stays_in_the_box_and_in_its_budget() -> None:
    box = {"x": [-3.0, 5.0], "n": {"integer": [2, 9]}, "s": {"log": [1e-6, 1e3]}}
    study, points = _run(
        lambda x, n, s: 10.0 + x + n + math.log10(s), box=box, trials=30, directed=70
    )
    assert len(points) == 100
    for p in points:
        assert -3.0 <= p["x"] <= 5.0
        assert isinstance(p["n"], int)
        assert 2 <= p["n"] <= 9
        assert 1e-6 <= p["s"] <= 1e3
    lowest = check_study(study)["values"]["at"]
    assert (lowest["x"], lowest["n"]) == (-3.0, 2)  # the corner where the margin is least
    assert lowest["s"] == pytest.approx(1e-6)


def test_a_box_of_integers_runs_out_of_inputs() -> None:
    study, points = _run(lambda n: 1.0, box={"n": {"integer": [1, 6]}}, trials=60, directed=50)
    assert {p["n"] for p in points} == set(range(1, 7))
    assert len(points) < 110
    assert check_study(study)["verdict"] == "verified"


def test_axes_sample_what_they_say() -> None:
    box = {"n": {"integer": [0, 4]}, "s": {"log": [1e-4, 1e4]}, "x": [10.0, 30.0]}
    _, points = _run(lambda n, s, x: 1.0, box=box, trials=5000)
    counts = [sum(p["n"] == k for p in points) for k in range(5)]
    # five equally likely values: chi-square with 4 degrees of freedom, 99.9 % point 18.47
    assert sum((c - 1000) ** 2 / 1000 for c in counts) < 18.47
    # half of a logarithmic range lies below its geometric mean, here 1; 4 sigma of 5000 draws
    below = sum(p["s"] < 1.0 for p in points) / 5000
    assert abs(below - 0.5) < 4 * 0.5 / math.sqrt(5000)
    mean = math.fsum(p["x"] for p in points) / 5000
    assert abs(mean - 20.0) < 4 * (20.0 / math.sqrt(12)) / math.sqrt(5000)


def test_an_integer_axis_reaches_every_value_equally_often() -> None:
    _, points = _run(lambda n: 1.0, box={"n": {"integer": [3, 7]}}, trials=5000)
    counts = [sum(p["n"] == k for p in points) for k in range(3, 8)]
    assert sum(counts) == 5000
    assert sum((c - 1000) ** 2 / 1000 for c in counts) < 18.47


def test_the_smallest_search_and_the_ends_of_the_seed() -> None:
    one = check_study(_run(lambda x: 1.0, trials=1)[0])
    assert (one["verdict"], one["values"]["failure_rate_upper"]) == ("not_verified", 0.95)
    for seed in (0, 2**63 - 1):
        assert check_study(_run(lambda x: 1.0, seed=seed)[0])["verdict"] == "conditional"
    study, _ = _run(lambda x: 1.0)
    del study["directed"]
    found = check_study(study)
    assert found["verdict"] == "verified"  # the same plan: no directed input was asked for
    assert found["values"]["directed"] == 0


def test_the_seed_follows_from_the_study_unless_the_test_picks_one() -> None:
    base = check_study(_run(lambda x: 1.0)[0])["values"]["seed"]
    assert check_study(_run(lambda x: 1.0)[0])["values"]["seed"] == base
    for change in (
        {"statement": "the margin is not negative!"},
        {"box": {"x": [0.0, 1.5]}},
        {"box": {"x": {"log": [0.5, 1.0]}}},
        {"trials": 101},
        {"directed": 1},
    ):
        assert check_study(_run(lambda x: 1.0, **change)[0])["values"]["seed"] != base
    picked = check_study(_run(lambda x: 1.0, seed=3)[0])
    assert picked["verdict"] == "conditional"
    assert "chose the seed (3)" in picked["reasons"][0]
    # a failure is a failure whatever the seed
    assert check_study(_run(lambda x: x - 0.5, seed=3)[0])["verdict"] == "not_verified"


def test_a_margin_that_is_not_finite_is_a_failure() -> None:
    study, _ = _run(lambda x: None if x > 0.9 else 1.0)
    found = check_study(study)
    assert found["verdict"] == "not_verified"
    assert found["values"]["min_margin"] is None
    assert found["values"]["counterexamples"][0]["margin"] is None
    assert "no finite margin" in found["reasons"][0]


def test_the_helper_asks_the_same_inputs_and_raises_with_the_worst_one() -> None:
    asked = []

    def margin(x: float) -> float:
        asked.append(x)
        return math.inf if x > 0.5 else 0.5

    values = falsify(
        margin,
        statement="the margin is not negative",
        box={"x": [0, 1]},
        trials=100,
        max_failure_rate=0.05,
        confidence=0.95,
    )
    _, points = _run(lambda x: 1.0)
    assert asked == [p["x"] for p in points]
    assert values["min_margin"] == 0.5
    for broken in (lambda x: math.nan, lambda x: -math.inf, lambda x: x - 0.5):
        with pytest.raises(AssertionError, match="counterexample to 'positive': x="):
            falsify(
                broken,
                statement="positive",
                box={"x": [0, 1]},
                trials=60,
                max_failure_rate=0.05,
                confidence=0.95,
            )
    with pytest.raises(ValueError, match="trials"):
        falsify(
            margin,
            statement="s",
            box={"x": [0, 1]},
            trials=0,
            max_failure_rate=0.1,
            confidence=0.95,
        )


@pytest.mark.parametrize(
    ("fields", "words"),
    [
        ({"statement": " "}, "statement"),
        ({"box": {}}, "box"),
        ({"box": {"x": [1.0, 1.0]}}, "low < high"),
        ({"box": {"x": [2.0]}}, "low and a high"),
        ({"box": {"not a name": [0, 1]}}, "plain name"),
        ({"box": {"x": {"log": [0.0, 1.0]}}}, "positive"),
        ({"box": {"x": {"integer": [0.5, 3]}}}, "integer ends"),
        ({"box": {"x": {"integer": [-(2**54), 1]}}}, "integer ends"),
        ({"box": {"x": {"integer": [1, 2**54]}}}, "integer ends"),
        ({"box": {"x": {"normal": [0, 1]}}}, "[low, high]"),
        ({"box": {"x": ["nan", 1]}}, "finite"),
        ({"trials": 10**6}, "at most"),
        ({"directed": -1}, "directed"),
        ({"seed": -1}, "seed"),
        ({"seed": 2**63}, "seed"),
        ({"max_failure_rate": 0}, "max_failure_rate"),
        ({"margins": []}, "margins"),
        ({"margins": ["inf"]}, "finite"),
    ],
)
def test_a_study_that_cannot_be_judged(fields: dict[str, Any], words: str) -> None:
    study, _ = _run(lambda x: 1.0)
    found = check_study({**study, **fields})
    assert found["verdict"] == "invalid"
    assert words in found["reasons"][0]


def test_only_a_test_of_the_method_carries_it() -> None:
    assert fits("falsification", "code_test", "none") is None
    assert fits("falsification", "certified_numeric_bound", "certified_bound") is not None
