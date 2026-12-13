"""Bounded reasoning over declared contracts (ROADMAP, external review P2).

``assumptions``, ``alternatives`` and ``compose`` over a catalog built from a
project that is never imported, ``obligations`` over evidence requirements,
and the CLI commands that print them.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from ykn.catalog.build import load_catalog
from ykn.catalog.query import QueryError
from ykn.catalog.reasoning import Rules, alternatives, assumptions, compose, parse_rules, propagate
from ykn.cli import ENVELOPE_FIELDS, ExitCode, main
from ykn.evidence.support import MAX_OBLIGATIONS, obligations
from ykn.tracing import ScientificSession


def _cond(cid: str, kind: str, checker: str | None = None) -> str:
    return (
        f'{{"id": "{cid}", "kind": "{kind}", "description": "{cid} holds", '
        f'"checker": {json.dumps(checker) if checker else None}}}'
    )


def _port(name: str, semantic: str, unit: str | None, shape: str = '["n"]') -> str:
    return (
        f'{{"name": "{name}", "semantic": "{semantic}", "shape": {shape}, '
        f'"unit": {json.dumps(unit) if unit else None}}}'
    )


def _method(
    name: str, operation: str, conditions: list[str], inputs: list[str], outputs: list[str]
) -> str:
    return f"""
@scientific_method(
    "rs.m.{name}",
    operation="{operation}",
    summary="method {name}",
    inputs=[{", ".join(inputs)}],
    outputs=[{", ".join(outputs)}],
    conditions=[{", ".join(conditions)}],
    capabilities={{"pure": True}},
    limitations=[],
    required_claims=[],
)
@source("REF-A", where="eq. 1")
def {name}(x):
    return x
"""


GAUSS = _cond("A.gaussian", "analytic")


def _full(name: str, semantic: str, unit: str, shape: str) -> str:
    """A port with every field declared, so that only the tested one can differ."""
    return (
        f'{{"name": "{name}", "semantic": "{semantic}", "shape": {shape}, '
        f'"unit": "{unit}", "frame": "ECI", "dtype": "float64"}}'
    )


TWO_OUT = [_full("u", "s.one", "m", '["n"]'), _full("v", "s.two", "m", '["n"]')]
TWO_IN = [_full("a", "s.one", "m", '["k"]'), _full("b", "s.two", "m", '["k"]')]
MEAN_M = [_port("x", "state.mean", "m")]
MEAN_OUT_M = [_port("y", "state.mean", "m")]
MODULE = (
    'raise RuntimeError("never import this module")\n'
    "from ykn import scientific_method, source\n"
    + _method(
        "lin",
        "uq.mean.propagate",
        [_cond("A.linear", "analytic"), GAUSS],
        MEAN_M,
        MEAN_OUT_M,
    )
    + _method(
        "mc",
        "uq.mean.propagate",
        [_cond("C.samples", "executable", "sampling.size")],
        MEAN_M,
        MEAN_OUT_M,
    )
    + _method("ut", "uq.mean.propagate", [GAUSS, _cond("A.smooth", "analytic")], MEAN_M, MEAN_OUT_M)
    + _method("km", "units.scale", [], [_port("x", "state.mean", "km")], MEAN_OUT_M)
    + _method("sym", "units.scale", [], [_port("x", "state.mean", "m", '["k"]')], MEAN_OUT_M)
    + _method("cov", "uq.cov.propagate", [], [_port("c", "state.covariance", None)], MEAN_OUT_M)
    + _method("clash", "uq.mean.propagate", [_cond("A.linear", "intended_use")], MEAN_M, MEAN_OUT_M)
    + _method("src2", "cp.source", [_cond("A.linear", "analytic")], MEAN_M, TWO_OUT)
    + _method("sinkok", "cp.sink", [GAUSS], TWO_IN, MEAN_OUT_M)
    + _method(
        "sinkbad",
        "cp.sink",
        [GAUSS],
        [_full("a", "s.one", "m", '["k"]'), _full("b", "s.two", "km", '["k"]')],
        MEAN_OUT_M,
    )
    + _method("sinkclash", "cp.sink", [_cond("A.linear", "intended_use")], TWO_IN, MEAN_OUT_M)
    + _method("sinkfixed", "cp.sink", [], [_full("a", "s.one", "m", "[3]")], MEAN_OUT_M)
    + _method(
        "srcfixed",
        "cp.source",
        [],
        MEAN_M,
        [_full("u", "s.one", "m", "[3]"), _full("v", "s.two", "m", "[4]")],
    )
    # a symbol repeated in one input (a square matrix) takes one size (external review)
    + _method("rect", "cp.mat.src", [], MEAN_M, [_full("m", "s.mat", "m", "[2, 3]")])
    + _method("sq3", "cp.mat.src", [], MEAN_M, [_full("m", "s.mat", "m", "[3, 3]")])
    + _method("symsq", "cp.mat.src", [], MEAN_M, [_full("m", "s.mat", "m", '["r", "c"]')])
    + _method("square", "cp.mat.sink", [], [_full("c", "s.mat", "m", '["n", "n"]')], MEAN_OUT_M)
    # two outputs could feed input a; only one agrees with b on k, in either order
    + _method(
        "orda",
        "cp.ord.src",
        [],
        MEAN_M,
        [
            _full("p", "s.cov", "m", "[3]"),
            _full("q", "s.cov", "m", "[4]"),
            _full("w", "s.two", "m", "[4]"),
        ],
    )
    + _method(
        "ordb",
        "cp.ord.src",
        [],
        MEAN_M,
        [
            _full("q", "s.cov", "m", "[4]"),
            _full("p", "s.cov", "m", "[3]"),
            _full("w", "s.two", "m", "[4]"),
        ],
    )
    + _method(
        "pick",
        "cp.ord.sink",
        [],
        [_full("a", "s.cov", "m", '["k"]'), _full("b", "s.two", "m", '["k"]')],
        MEAN_OUT_M,
    )
    # 17 outputs per input, 4913 assignments: more than compose tries (external review)
    + _method(
        "many",
        "cp.lim.src",
        [],
        MEAN_M,
        [
            _full(f"{s}{i:02d}", f"s.{s}", "m", f"[{size}]")
            for s, base in (("p", 0), ("q", 100), ("r", 200))
            for i, size in enumerate([*range(base + 1, base + 17), 50])
        ],
    )
    # the same, but the 16 wrong outputs of each input are alike
    + _method(
        "alike",
        "cp.lim.src",
        [],
        MEAN_M,
        [
            _full(f"{s}{i:02d}", f"s.{s}", "m", f"[{size}]")
            for s, first, wrong in (("p", 1, 7), ("q", 2, 8), ("r", 3, 9))
            for i, size in enumerate([first, *([wrong] * 15), 50])
        ],
    )
    + _method(
        "three",
        "cp.lim.sink",
        [],
        [_full(n, f"s.{n}", "m", '["k"]') for n in ("p", "q", "r")],
        MEAN_OUT_M,
    )
    + '\n@scientific_method("rs.m.bare", operation="uq.mean.propagate")\ndef bare(x):\n'
    "    return x\n"
)


@pytest.fixture
def project(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    (tmp_path / "pyproject.toml").write_text('[tool.ykn]\nroots = ["src"]\n', encoding="utf-8")
    package = tmp_path / "src" / "pkg"
    package.mkdir(parents=True)
    (package / "__init__.py").write_text("", encoding="utf-8")
    (package / "rs.py").write_text(MODULE, encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    assert main(["catalog", "build"]) == ExitCode.OK
    return tmp_path


@pytest.fixture
def catalog(project: Path) -> Any:
    return load_catalog(project / ".science" / "catalog.json")


def _json(capsys: pytest.CaptureFixture[str], *argv: str) -> tuple[int, dict[str, Any]]:
    capsys.readouterr()
    code = main([*argv, "--json"])
    document: dict[str, Any] = json.loads(capsys.readouterr().out)
    assert set(ENVELOPE_FIELDS) <= document.keys()
    return code, document


# --- assumptions -----------------------------------------------------------------------


def test_assumptions_join_conditions_by_id(catalog: Any) -> None:
    found = assumptions(catalog, ["rs.m.lin", "rs.m.ut"])
    rows = {r["condition_id"]: r for r in found["conditions"]}
    assert list(rows) == ["A.gaussian", "A.linear", "A.smooth"]
    assert rows["A.gaussian"]["methods"] == ["rs.m.lin", "rs.m.ut"]
    assert rows["A.gaussian"]["assessment"] == ["expert_review"]
    assert found["status"] == "unknown"  # nothing asserted is never pass
    assert found["undeclared"] == []


def test_assumptions_follow_the_known_assertions(catalog: Any) -> None:
    known = {"A.gaussian": "pass", "A.linear": "pass", "A.smooth": "pass"}
    assert assumptions(catalog, ["rs.m.lin", "rs.m.ut"], known)["status"] == "pass"
    known["A.linear"] = "fail"
    assert assumptions(catalog, ["rs.m.lin", "rs.m.ut"], known)["status"] == "fail"


def test_an_undeclared_method_keeps_the_answer_unknown(catalog: Any) -> None:
    known = {"A.gaussian": "pass", "A.linear": "pass"}
    found = assumptions(catalog, ["rs.m.lin", "rs.m.bare", "rs.m.nowhere"], known)
    assert [u["method_id"] for u in found["undeclared"]] == ["rs.m.bare", "rs.m.nowhere"]
    assert found["status"] == "unknown"


def test_one_condition_id_with_two_kinds_is_a_conflict(catalog: Any) -> None:
    found = assumptions(catalog, ["rs.m.lin", "rs.m.clash"])
    row = next(r for r in found["conditions"] if r["condition_id"] == "A.linear")
    assert row["conflict"] is True
    assert row["kinds"] == ["analytic", "intended_use"]


# --- rules between conditions -------------------------------------------------------------


def rules(*items: dict[str, str]) -> Rules:
    return parse_rules({"schema_version": "1", "rules": list(items)})


def implies(a: str, b: str) -> dict[str, str]:
    return {"kind": "implies", "if": a, "then": b, "reason": f"{a} gives {b}"}


def excludes(a: str, b: str) -> dict[str, str]:
    return {"kind": "excludes", "a": a, "b": b, "reason": f"{a} rules out {b}"}


def test_propagation_follows_implication_contrapositive_and_exclusion() -> None:
    r = rules(implies("A.x", "A.y"), implies("A.y", "A.z"), excludes("A.z", "A.w"))
    derived, clashes = propagate(r, {"A.x": "pass"})
    assert {c: v for c, (v, _) in derived.items()} == {"A.y": "pass", "A.z": "pass", "A.w": "fail"}
    assert clashes == []
    derived, _ = propagate(r, {"A.z": "fail"})
    assert {c: v for c, (v, _) in derived.items()} == {"A.y": "fail", "A.x": "fail"}
    derived, _ = propagate(r, {"A.x": "unknown"})
    assert derived == {}
    _, clashes = propagate(r, {"A.x": "pass", "A.w": "pass"})
    assert [c["condition_id"] for c in clashes] == ["A.w", "A.z"]  # both ends clash


def test_implied_conditions_must_hold_too(catalog: Any) -> None:
    r = rules(implies("A.gaussian", "A.finite_variance"))
    found = assumptions(catalog, ["rs.m.ut"], {"A.gaussian": "pass", "A.smooth": "pass"}, r)
    assert [i["condition_id"] for i in found["implied"]] == ["A.finite_variance"]
    assert found["implied"][0]["check"] == "pass"  # follows from A.gaussian pass
    assert found["status"] == "pass"
    found = assumptions(catalog, ["rs.m.ut"], {"A.finite_variance": "fail"}, r)
    gauss = next(c for c in found["conditions"] if c["condition_id"] == "A.gaussian")
    assert gauss["check"] == "fail"  # contrapositive
    assert "implies" in gauss["reason"]
    assert found["status"] == "fail"


def test_two_excluding_assumptions_are_a_contradiction(catalog: Any) -> None:
    r = rules(excludes("A.linear", "A.smooth"))
    found = assumptions(catalog, ["rs.m.lin", "rs.m.ut"], None, r)
    assert found["contradictions"] == [
        {"a": "A.linear", "b": "A.smooth", "reason": "A.linear rules out A.smooth"}
    ]
    assert found["status"] == "fail"
    assert assumptions(catalog, ["rs.m.lin"], None, r)["contradictions"] == []


def test_inconsistent_known_keeps_the_status_from_pass(catalog: Any) -> None:
    r = rules(implies("A.linear", "A.gaussian"))
    known = {"A.linear": "pass", "A.gaussian": "pass"}
    assert assumptions(catalog, ["rs.m.lin"], known, r)["status"] == "pass"
    r = rules(excludes("A.linear", "A.gaussian"))
    found = assumptions(catalog, ["rs.m.lin"], known, r)
    assert found["inconsistent"] != []
    assert found["status"] == "fail"  # and the two also contradict each other


@pytest.mark.parametrize(
    ("document", "message"),
    [
        ({"rules": []}, "exactly schema_version and rules"),
        ({"schema_version": "2", "rules": []}, "schema_version"),
        ({"schema_version": "1", "rules": [implies("A.x", "A.x")]}, "two different"),
        ({"schema_version": "1", "rules": [implies("x", "A.y")]}, "condition ids"),
        ({"schema_version": "1", "rules": [{"kind": "implies", "if": "A.x"}]}, "takes if"),
        (
            {
                "schema_version": "1",
                "rules": [{"kind": "or", "a": "A.x", "b": "A.y", "reason": "r"}],
            },
            "implies or excludes",
        ),
    ],
)
def test_bad_rules(document: dict[str, Any], message: str) -> None:
    with pytest.raises(QueryError, match=message):
        parse_rules(document)


# --- alternatives ---------------------------------------------------------------------


def test_alternatives_drop_one_assumption(catalog: Any) -> None:
    found = alternatives(catalog, "rs.m.lin", "A.gaussian")
    routes = {r["method_id"]: r for r in found["alternatives"]}
    assert "rs.m.mc" in routes
    assert routes["rs.m.mc"]["status"] == "conditional"
    assert routes["rs.m.mc"]["unknown"] == ["C.samples"]
    assert routes["rs.m.bare"]["unknown"] == ["contract:incomplete"]
    assert found["also_assume_it"] == ["rs.m.ut"]
    assert "rs.m.km" not in routes  # another operation
    known = {"C.samples": "pass"}
    routes = {
        r["method_id"]: r
        for r in alternatives(catalog, "rs.m.lin", "A.gaussian", known)["alternatives"]
    }
    assert routes["rs.m.mc"]["status"] == "compatible"


def test_alternatives_need_a_declared_condition(catalog: Any) -> None:
    with pytest.raises(QueryError, match="does not declare"):
        alternatives(catalog, "rs.m.lin", "A.smooth")
    with pytest.raises(QueryError, match="no method"):
        alternatives(catalog, "rs.m.none", "A.smooth")


# --- compose -----------------------------------------------------------------------------


def test_compose_matches_semantics_then_unit_frame_and_shape(catalog: Any) -> None:
    same = compose(catalog, "rs.m.lin", "rs.m.ut")
    assert same["status"] == "conditional"  # frame and dtype are declared by neither side
    pair = same["pairs"][0]
    assert pair["checks"] == {
        "unit": "pass",
        "frame": "unknown",
        "dtype": "unknown",
        "shape": "pass",
    }
    assert same["conditions"] == ["A.gaussian", "A.linear", "A.smooth"]
    unit = compose(catalog, "rs.m.lin", "rs.m.km")
    assert unit["status"] == "incompatible"
    assert unit["pairs"][0]["checks"]["unit"] == "fail"
    symbolic = compose(catalog, "rs.m.lin", "rs.m.sym")
    # the input's own symbol k takes the output's size n: names mean nothing across methods
    assert symbolic["pairs"][0]["checks"]["shape"] == "pass"
    none = compose(catalog, "rs.m.lin", "rs.m.cov")
    assert none["status"] == "no_connection"
    assert none["inputs_external"] == ["c"]


def test_one_failing_input_makes_the_composition_incompatible(catalog: Any) -> None:
    whole = compose(catalog, "rs.m.src2", "rs.m.sinkok")
    assert (whole["status"], whole["inputs_fed"], whole["partial"]) == (
        "compatible",
        ["a", "b"],
        False,
    )
    # a feeds, b does not (m against km): a partial connection is not a valid one
    found = compose(catalog, "rs.m.src2", "rs.m.sinkbad")
    assert {p["input"]: p["status"] for p in found["pairs"]} == {"a": "pass", "b": "fail"}
    assert (found["status"], found["inputs_failed"]) == ("incompatible", ["b"])


def test_a_condition_defined_two_ways_keeps_the_composition_from_compatible(
    catalog: Any,
) -> None:
    found = compose(catalog, "rs.m.src2", "rs.m.sinkclash")
    assert {p["status"] for p in found["pairs"]} == {"pass"}
    assert found["condition_conflicts"] == ["A.linear"]
    assert (found["status"], found["review_required"]) == ("conditional", True)


def test_input_symbols_take_one_size_across_inputs(catalog: Any) -> None:
    # k is fed 3 by one output and 4 by the other: the input cannot take both
    found = compose(catalog, "rs.m.srcfixed", "rs.m.sinkok")
    assert {p["input"]: p["checks"]["shape"] for p in found["pairs"]} == {
        "a": "fail",
        "b": "fail",
    }
    assert found["status"] == "incompatible"
    # a fixed input size against a symbolic output axis is unknown, never pass
    fixed = compose(catalog, "rs.m.src2", "rs.m.sinkfixed")
    assert fixed["pairs"][0]["checks"]["shape"] == "unknown"
    assert fixed["status"] == "conditional"


def test_compose_reports_condition_conflicts_and_refuses_incomplete(catalog: Any) -> None:
    assert compose(catalog, "rs.m.lin", "rs.m.clash")["condition_conflicts"] == ["A.linear"]
    with pytest.raises(QueryError, match="no complete contract"):
        compose(catalog, "rs.m.lin", "rs.m.bare")


# --- obligations -------------------------------------------------------------------------


def _pass(kind: str) -> dict[str, Any]:
    return {"kind": kind, "outcome": "pass", "applicability": "applicable"}


def test_obligations_are_the_smallest_missing_sets() -> None:
    requirement = {
        "any_of": [
            {"all_of": [{"kind": "formal_proof"}, {"kind": "independent_numerical_test"}]},
            {"kind": "benchmark"},
        ]
    }
    assert obligations(requirement, [_pass("formal_proof")]) == (
        [["benchmark"], ["independent_numerical_test"]],
        False,
    )
    assert obligations(requirement, [_pass("benchmark")]) == ([[]], False)
    stale = {"kind": "formal_proof", "outcome": "pass", "applicability": "stale"}
    assert obligations({"kind": "formal_proof"}, [stale]) == ([["formal_proof"]], False)


def test_obligations_drop_supersets() -> None:
    requirement = {
        "any_of": [
            {"kind": "formal_proof"},
            {"all_of": [{"kind": "formal_proof"}, {"kind": "benchmark"}]},
        ]
    }
    assert obligations(requirement, []) == ([["formal_proof"]], False)


def test_obligations_are_bounded() -> None:
    kinds = [
        "reference_existence",
        "source_text_review",
        "equation_to_code_review",
        "analytic_derivation",
        "formal_proof",
        "code_test",
        "independent_numerical_test",
        "convergence_study",
        "certified_numeric_bound",
        "benchmark",
    ]
    # Five disjoint choices of two: 2**5 = 32 smallest sets, of which 16 are kept.
    pairs = [{"any_of": [{"kind": kinds[i]}, {"kind": kinds[i + 1]}]} for i in range(0, 10, 2)]
    routes, cut = obligations({"all_of": pairs}, [])
    assert cut is True
    assert len(routes) == MAX_OBLIGATIONS
    assert all(len(r) == 5 for r in routes)
    assert routes == sorted(routes)


# --- CLI -----------------------------------------------------------------------------------


def test_method_reasoning_commands(project: Path, capsys: pytest.CaptureFixture[str]) -> None:
    code, doc = _json(capsys, "method", "assumptions", "rs.m.lin", "rs.m.ut")
    assert code == ExitCode.OK
    assert doc["command"] == "method assumptions"
    assert doc["status"] == "unknown"
    code, doc = _json(capsys, "method", "alternatives", "rs.m.lin", "--without", "A.gaussian")
    assert code == ExitCode.OK
    assert "rs.m.mc" in [r["method_id"] for r in doc["alternatives"]]
    code, doc = _json(capsys, "method", "compose", "rs.m.lin", "rs.m.km")
    assert code == ExitCode.OK
    assert doc["status"] == "incompatible"
    code, doc = _json(capsys, "method", "compose", "rs.m.lin", "rs.m.bare")
    assert code != ExitCode.OK
    capsys.readouterr()
    assert main(["method", "compose", "rs.m.lin", "rs.m.ut"]) == ExitCode.OK
    text = capsys.readouterr().out
    assert "rs.m.lin -> rs.m.ut: conditional" in text


def test_rules_on_the_command_line(project: Path, capsys: pytest.CaptureFixture[str]) -> None:
    path = project / "rules.json"
    path.write_text(
        json.dumps({"schema_version": "1", "rules": [excludes("A.linear", "A.smooth")]}),
        encoding="utf-8",
    )
    code, doc = _json(capsys, "method", "assumptions", "rs.m.lin", "rs.m.ut", "--rules", str(path))
    assert code == ExitCode.OK
    assert doc["status"] == "fail"
    capsys.readouterr()
    main(["method", "assumptions", "rs.m.lin", "rs.m.ut", "--rules", str(path)])
    assert "CONTRADICTION: A.linear excludes A.smooth" in capsys.readouterr().out
    path.write_text("{}", encoding="utf-8")
    code, doc = _json(capsys, "method", "assumptions", "rs.m.lin", "--rules", str(path))
    assert code != ExitCode.OK


def test_trace_assumptions_follow_the_lineage(
    project: Path, catalog: Any, capsys: pytest.CaptureFixture[str]
) -> None:
    run = "RUN-00000000000000d2"
    with ScientificSession(
        catalog, run_id=run, clock=lambda: None, persist_to=project / ".science" / "runs"
    ) as s:
        x = s.input([1.0, 2.0], semantic="state.mean")
        y = s.apply("rs.m.lin", list, inputs=(x,))
        z = s.apply("rs.m.mc", list, inputs=(x,))
        s.output("y", y)
        s.output("z", z)
    code, doc = _json(capsys, "trace", "assumptions", run, "y")
    assert doc["command"] == "trace assumptions"
    assert [r["condition_id"] for r in doc["conditions"]] == ["A.gaussian", "A.linear"]
    assert code == (ExitCode.OK if doc["trace_complete"] else ExitCode.INCOMPLETE)
    code, doc = _json(capsys, "trace", "assumptions", run, "z")
    assert [r["condition_id"] for r in doc["conditions"]] == ["C.samples"]
    code, doc = _json(capsys, "trace", "assumptions", run, "nope")
    assert code != ExitCode.OK


def test_a_square_input_does_not_take_a_rectangular_output(catalog: Any) -> None:
    # external review, 13 Dec 2026: [2, 3] into [n, n] was compatible
    found = compose(catalog, "rs.m.rect", "rs.m.square")
    assert found["pairs"][0]["checks"]["shape"] == "fail"
    assert found["status"] == "incompatible"
    assert compose(catalog, "rs.m.sq3", "rs.m.square")["status"] == "compatible"
    # [r, c] into [n, n]: the output's axes may or may not be equal
    symbolic = compose(catalog, "rs.m.symsq", "rs.m.square")
    assert symbolic["pairs"][0]["checks"]["shape"] == "unknown"
    assert symbolic["status"] == "conditional"


def test_the_decision_does_not_depend_on_the_order_of_the_outputs(catalog: Any) -> None:
    # external review, 13 Dec 2026: the first match of a was kept, then k clashed with b
    first = compose(catalog, "rs.m.orda", "rs.m.pick")
    second = compose(catalog, "rs.m.ordb", "rs.m.pick")
    assert first["status"] == second["status"] == "compatible"
    assert first["chosen"] == second["chosen"] == {"a": "q", "b": "w"}
    assert [(p["output"], p["chosen"]) for p in first["pairs"] if p["input"] == "a"] == [
        ("p", False),
        ("q", True),
    ]


def test_a_search_cut_short_never_reports_a_failure_it_did_not_find(catalog: Any) -> None:
    # external review, 14 Dec 2026: past 4096 assignments, compose kept each input's
    # first match and reported "incompatible" although all three can take 50
    found = compose(catalog, "rs.m.many", "rs.m.three")
    assert found["assignment_search"] == "per_input"
    assert found["status"] == "conditional"
    assert found["inputs_failed"] == []
    assert sorted(found["inputs_unsettled"]) == ["p", "q", "r"]
    # alike candidates are tried once: 3 x 3 x 3 kinds, and the answer is exact
    # (only 50 fits all three inputs)
    alike = compose(catalog, "rs.m.alike", "rs.m.three")
    assert alike["assignment_search"] == "exhaustive"
    assert alike["status"] == "compatible"
    assert alike["chosen"] == {"p": "p16", "q": "q16", "r": "r16"}
