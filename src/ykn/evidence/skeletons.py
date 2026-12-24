"""Test skeletons for the evidence gaps of claims (``ykn verification compile``, ADR-0031).

:func:`compile_tests` turns the steps of :func:`ykn.evidence.coverage.plan` into the source of
a pytest module. What the project states is written out: the import of the implementation, the
claim marker with its kind and the scope that is still open, the parameters and the ``observe``
calls. What only a person knows is left as ``...``: the oracle, the expected value, the
tolerance.

A skeleton is skipped until it is written, so it is never evidence and never a failure: its
body starts with ``pytest.skip``, and the plugin skips a test whose marker still holds a
``...``. No property of the code is guessed. A test made from what the code does would pass and
show nothing.

A step that a test cannot take is a comment: which tests to run again, which failure to look
at first, what needs a person. Text of the project appears only in comments and in quoted
strings.
"""

from __future__ import annotations

import json
import keyword
import re
import shlex
from collections.abc import Iterable, Mapping, Sequence
from fractions import Fraction
from typing import Any, Final

from ykn.evidence.coverage import plan
from ykn.evidence.order import SOLUTION_ORACLES
from ykn.evidence.records import ORACLE_KINDS
from ykn.evidence.regions import region_text
from ykn.evidence.scope import ends, number, range_of, scenario_text, written

__all__ = ["compile_tests"]

#: Kinds whose records are tested values: they never cover a range.
_TESTED: Final = ("code_test", "benchmark", "independent_numerical_test")
#: The oracles each kind may name.
_ORACLES: Final[Mapping[str, Sequence[str]]] = {
    "independent_numerical_test": [kind for kind in ORACLE_KINDS if kind != "none"],
    "convergence_study": sorted(SOLUTION_ORACLES),
    "certified_numeric_bound": ["certified_bound"],
    "experimental_validation": ["experimental"],
}
#: The helper that reports the numbers of a study, and the rest of its test.
_STUDIES: Final[Mapping[str, tuple[str, Sequence[str]]]] = {
    "convergence_study": (
        "observe_order",
        [
            "    # (step size, error against the exact solution) for at least three step sizes;",
            "    # without an exact solution report three grids with observe_grids (ADR-0018)",
            "    levels = ...",
            "    observe_order(levels, formal_order=..., tolerance=...)",
        ],
    ),
    "certified_numeric_bound": (
        "observe_study",
        [
            "    # form is linear_system, positive_definite, stability, eigenvalue or",
            "    # linear_program; add the fields of that form (ADR-0025)",
            '    observe_study("certificate", form=...)',
        ],
    ),
    "enclosure": (
        "observe_study",
        [
            "    # what a validated-numerics tool showed for the whole range (ADR-0020)",
            "    observe_study(",
            '        "enclosure",',
            "        tool=...,  # its name and version",
            "        certificate_path=...,  # the output of the tool, a file of this project",
            "        certificate=...,  # the SHA-256 of that file",
            '        intervals=...,  # [{"lower": ..., "upper": ...}, ...]',
            "        max_width=...,",
            "    )",
        ],
    ),
    "experimental_validation": (
        "observe_validation",
        [
            "    # one measured quantity and the standard uncertainties of both sides (ADR-0019)",
            "    observe_validation(",
            "        simulation=...,",
            "        measured=...,",
            "        u_num=...,",
            "        u_input=...,",
            "        u_measured=...,",
            "        required=...,  # the largest error the intended use allows",
            '        independence=...,  # "declared" when the three errors are independent',
            "        confidence=...,  # that the model error is within required, such as 0.95",
            '        error_distribution=...,  # of the three together: "normal", "unimodal", "any"',
            "    )",
        ],
    ),
}
_NOTE: Final = """\
Every ``...`` stands for what only a person knows. Until all of them are replaced the test
is skipped and is no evidence. Take the expected value from a source other than the code,
and choose the tolerance before you see the result."""
_WIDTH: Final = 96
_LINE: Final = 88  # what the usual formatters allow
_STATEMENT: Final = 200
#: Names the module itself uses: no implementation and no dimension may take one.
_RESERVED: Final = frozenset(
    {
        *("abs", "at", "cover", "expected", "falsify", "found", "itertools", "levels", "margin"),
        *("observe", "observe_order", "observe_scenario", "observe_study"),
        *("observe_validation", "pytest", "tolerance"),
    }
)
_SKIP: Final = '    pytest.skip("not written yet")  # delete this line when every ... is replaced'


def _literal(value: Any) -> str:
    """``value`` as Python source; text that is not printable is escaped."""
    if isinstance(value, str):
        return json.dumps(value, ensure_ascii=False) if value.isprintable() else ascii(value)
    if isinstance(value, Mapping):
        return "{" + ", ".join(f"{_literal(k)}: {_literal(v)}" for k, v in value.items()) + "}"
    if isinstance(value, list | tuple):
        return "[" + ", ".join(_literal(v) for v in value) + "]"
    return repr(value)


def _comment(text: object, start: str = "# ") -> list[str]:
    """``text`` as comment lines; nothing in it can end the comment or reorder the line."""
    lines, line = [], start
    for word in str(text).split():
        shown = "".join(ch for ch in word if ch.isprintable())
        if len(line) + len(shown) > _WIDTH and line != start:
            lines.append(line.rstrip())
            line = start
        line += shown + " "
    return [*lines, line.rstrip()]


def _import(module: str, names: Sequence[str]) -> list[str]:
    line = f"from {module} import {', '.join(names)}"
    if len(line) <= _LINE:
        return [line]
    return [f"from {module} import (", *(f"    {name}," for name in names), ")"]


def _source(entry: Mapping[str, Any] | None) -> tuple[str, str] | None:
    """``(module, name in it)`` of the implementation of a catalog method."""
    symbol = entry.get("symbol") if entry is not None else None
    location = str(entry.get("location") or "") if entry is not None else ""
    if not isinstance(symbol, str):
        return None
    parts = symbol.split(".")
    path = location.rpartition(":")[0].removesuffix(".py").removesuffix("/__init__").split("/")
    for length in range(len(parts) - 1, 0, -1):
        if path[-length:] == parts[:length] and all(p.isidentifier() for p in parts):
            return ".".join(parts[:length]), ".".join(parts[length:])
    return None


class _Module:
    """The module under construction: its imports, its names and its blocks of lines."""

    def __init__(self) -> None:
        self.imports: dict[str, dict[str, str]] = {}  # module -> name -> name used here
        self.standard: set[str] = set()
        self.plugin: set[str] = set()
        self.names: set[str] = set(_RESERVED)
        self.blocks: list[list[str]] = []
        self.tests = 0

    def implementation(self, entry: Mapping[str, Any] | None) -> str | None:
        """The expression that names the implementation, importing it once."""
        found = _source(entry)
        if found is None:
            return None
        module, inside = found
        head, _, rest = inside.partition(".")
        known = self.imports.setdefault(module, {})
        if head not in known:
            name = f"{module.rpartition('.')[2]}_{head}" if head in self.names else head
            # pytest would take an imported name that starts with "test" for a test
            while name in self.names or name.lower().startswith("test"):
                name = f"its_{name}"
            known[head] = name
            self.names.add(name)
        # a method needs an object, and how to make one is not in the catalog
        return f"{known[head]}(...).{rest}" if rest else known[head]

    def parameters(self, dimensions: Iterable[str], taken: Iterable[str] = ()) -> dict[str, str]:
        """A Python name for each dimension; it hides no name of the module or of the test."""
        out: dict[str, str] = {}
        used = {*self.names, *taken}
        for dimension in dimensions:
            name = re.sub(r"\W", "_", dimension)
            while not name.isidentifier() or keyword.iskeyword(name) or name in used:
                name = f"v_{name}"
            used.add(name)
            out[dimension] = name
        return out

    def test_name(self, claim_id: str, suffix: str) -> str:
        method, _, claim = claim_id.partition("#")
        base = f"test_{method.rpartition('.')[2]}_{claim}_{suffix}"
        name, number = base, 2
        while name in self.names:
            name, number = f"{base}_{number}", number + 1
        self.names.add(name)
        return name

    def source(self) -> str:
        blocks = self.blocks
        if self.tests:
            head = ['"""Test skeletons for evidence gaps, by ``ykn verification compile``.', ""]
            head += [_NOTE, '"""', ""]
            if self.standard:
                head += [*(f"import {name}" for name in sorted(self.standard)), ""]
            head.append("import pytest")
            if self.plugin:
                head += _import("ykn.evidence.pytest_plugin", sorted(self.plugin))
            if self.imports:
                head.append("")
            for module, names in sorted(self.imports.items()):
                used = [n if n == a else f"{n} as {a}" for n, a in sorted(names.items())]
                head += _import(module, used)
            blocks = [head, *blocks]
        return "\n\n\n".join("\n".join(block) for block in blocks) + "\n" if blocks else ""


def _own(value: Any) -> Any:
    """A decimal string as the float a test works with, when that float is written like it."""
    if isinstance(number(value), Fraction):
        near = float(value)
        return near if written(near) == written(value) else value
    return value


def _spelled(constraint: Mapping[str, Any]) -> dict[str, Any]:
    """A constraint as a person writes it in a marker: ``0.1`` and not ``"0.1"`` (ADR-0042)."""
    ((kind, value),) = constraint.items()
    if kind == "quantity":
        return {kind: {**value, "interval": [_own(v) for v in value["interval"]]}}
    if kind in ("points", "interval"):
        return {kind: [_own(v) for v in value]}
    return dict(constraint)


def _listed(constraint: Mapping[str, Any]) -> list[Any] | None:
    """The single values of a constraint, or ``None`` when it is a range or a rule."""
    if "interval" in constraint and range_of(constraint) is None:
        return [_own(constraint["interval"][0])]
    if "points" in constraint:
        return [_own(v) for v in constraint["points"]]
    values = constraint.get("set")  # its decimal strings are text
    return None if values is None else list(values)


def _marker(claim_id: str, kind: str, scope: Mapping[str, Any]) -> list[str]:
    lines = ["@pytest.mark.ykn_claim(", f"    {_literal(claim_id)},", f"    kind={_literal(kind)},"]
    if scope:
        lines.append("    scope={")
        lines += [f"        {_literal(n)}: {_literal(_spelled(c))}," for n, c in scope.items()]
        lines.append("    },")
    oracles = _ORACLES.get(kind)
    if oracles is not None:
        lines.append("    oracle={")
        if len(oracles) == 1:
            lines.append(f'        "kind": {_literal(oracles[0])},')
        else:
            lines += _comment(f"one of {', '.join(oracles)}", "        # ")
            lines.append('        "kind": ...,')
        lines.append("        # which paper, table, program or measurement, with its version")
        lines.append('        "revision": ...,')
        if kind == "independent_numerical_test":
            lines += _comment(
                "what it shares with the code under test; [] when they share nothing", "        # "
            )
            lines.append('        "shared_dependencies": ...,')
        lines.append("    },")
    return [*lines, ")"]


def _values(scope: Mapping[str, Any]) -> dict[str, list[Any]]:
    """The dimensions of a scope that list their values."""
    return {name: values for name, c in scope.items() if (values := _listed(c)) is not None}


def _marked(
    claim: Mapping[str, Any], kind: str, scope: Mapping[str, Any], above: Sequence[str] = ()
) -> list[str]:
    """The marker of a test, under the decorators ``above``; what it claims whole is said."""
    listed = _values(scope)
    lines = []
    if whole := [name for name in scope if name not in listed]:
        lines += _comment(
            f"The record claims the whole range of {', '.join(whole)}. Keep that only if the test "
            "shows it."
        )
    # a range of one value is a listed value: a test may state it only that way
    stated = {
        name: {"points": listed[name]} if name in listed and "interval" in c else c
        for name, c in scope.items()
    }
    return [*lines, *above, *_marker(claim["claim_id"], kind, stated)]


def _per_case(
    module: _Module, claim: Mapping[str, Any], kind: str, scope: Mapping[str, Any], suffix: str
) -> tuple[list[str], dict[str, str]]:
    """The start of a test that runs once for each listed case, as a study has to.

    Also the name of the parameter that stands for each listed dimension.
    """
    listed = _values(scope)
    names = module.parameters(listed)
    if names:
        module.plugin.add("observe")
    cases = [
        f"@pytest.mark.parametrize({_literal(used)}, {_literal(listed[name])})"
        for name, used in names.items()
    ]
    return [
        *_marked(claim, kind, scope, cases),
        f"def {module.test_name(claim['claim_id'], suffix)}({', '.join(names.values())}):",
        _SKIP,
        *(f"    observe({_literal(name)}, {used})" for name, used in names.items()),
    ], names


def _ports(entry: Mapping[str, Any] | None, side: str) -> list[tuple[str, str]]:
    """``(name, what it is and in which unit)`` of the inputs or outputs of a method."""
    ports = entry["spec"].get(side) if entry is not None else None
    out = []
    for port in ports if isinstance(ports, list) else []:
        name = port.get("name") if isinstance(port, dict) else None
        if isinstance(name, str) and name.isidentifier():
            unit = port.get("unit") or "not stated"
            out.append((name, f"{name} ({port.get('semantic')}), unit {unit}"))
    return out


def _against(
    module: _Module, entry: Mapping[str, Any] | None, given: Mapping[str, str], indent: str
) -> list[str]:
    """``expected``, ``tolerance`` and ``found``, the call of the implementation.

    ``given`` maps the dimensions of the scope to their names; an input that is none of them is
    left open.
    """
    note = f"{indent}# "
    results = "; ".join(about for _, about in _ports(entry, "outputs"))
    lines = [
        *_comment("from a source other than the code under test", note),
        *(_comment(results, note) if results else []),
        f"{indent}expected = ...",
        *_comment("chosen before the run, from what the claim says", note),
        f"{indent}tolerance = ...",
    ]
    call = module.implementation(entry)
    if call is None:
        return [*lines, *_comment("call the implementation", note), f"{indent}found = ..."]
    inputs = dict(_ports(entry, "inputs"))
    for name, about in inputs.items():
        if name not in given:
            lines += _comment(about, note)
    if aside := [used for name, used in given.items() if name not in inputs]:
        lines += _comment(f"not used by this call yet: {', '.join(aside)}", note)
    arguments = ", ".join(f"{name}={given.get(name, '...')}" for name in inputs)
    return [*lines, f"{indent}found = {call}({arguments})"]


def _compare(
    module: _Module, claim: Mapping[str, Any], kind: str, scope: Mapping[str, Any], entry: Any
) -> list[str]:
    """One test that compares the implementation with an expected value at every listed case."""
    listed = _values(scope)
    names = module.parameters(listed)
    lines = [
        *_marked(claim, kind, scope),
        f"def {module.test_name(claim['claim_id'], kind)}():",
        _SKIP,
    ]
    indent, case = "    ", ", ".join(names.values())
    if len(names) == 1:
        module.plugin.add("observe")
        ((name, values),) = listed.items()
        lines += [
            f"    for {case} in {_literal(values)}:",
            f"        observe({_literal(name)}, {case})",
        ]
    elif names:
        module.plugin.add("observe_scenario")
        module.standard.add("itertools")
        plain = all(name.isidentifier() and not keyword.iskeyword(name) for name in names)
        given = ", ".join(
            f"{name}={used}" if plain else f"{_literal(name)}: {used}"
            for name, used in names.items()
        )
        lines += [
            f"    for {case} in itertools.product(",
            *(f"        {_literal(values)}," for values in listed.values()),
            "    ):",
            f"        observe_scenario({given if plain else '**{' + given + '}'})",
        ]
    if names:
        indent, case = "        ", f", ({case},)" if len(names) == 1 else f", ({case})"
    against = _against(module, entry, names, indent)
    return [*lines, *against, f"{indent}assert abs(found - expected) <= tolerance{case}"]


def _ranges(scope: Mapping[str, Any]) -> dict[str, list[Any]]:
    """The ends of the dimensions of a scope that no tested value covers."""
    found = {name: pair for name, c in scope.items() if (pair := range_of(c)) is not None}
    return {name: [_own(end) for end in pair] for name, pair in found.items()}


def _box(ranges: Mapping[str, Sequence[Any]]) -> dict[str, Sequence[Any]]:
    """The ranges that hold more than one value."""
    return {n: pair for n, pair in ranges.items() if len(set(ends(pair))) > 1}


def _margin(module: _Module, entry: Any, names: Mapping[str, str], box: Iterable[str]) -> list[str]:
    """The function that says how far the claim is from failing at one input of the box."""
    used = module.parameters(box, taken=names.values())
    plain = all(name == parameter for name, parameter in used.items())
    lines = ["", f"    def margin({', '.join(used) if plain else '**at'}):"]
    if not plain:  # a dimension whose name is no Python name keeps it in the record
        lines += [f"        {p} = at[{_literal(name)}]" for name, p in used.items()]
    return [
        *lines,
        *_against(module, entry, {**names, **used}, "        "),
        "        return tolerance - abs(found - expected)  # negative where the claim is false",
        "",
    ]


def _stated(claim: Mapping[str, Any], box: Mapping[str, Sequence[Any]]) -> list[str]:
    """What a search or a cover study says of the claim: the statement and its box."""
    statement = " ".join(str(claim["proposition"]).split())[:_STATEMENT]
    return [f"        statement={_literal(statement)},", f"        box={_literal(box)},"]


def _search(
    module: _Module, claim: Mapping[str, Any], kind: str, scope: Mapping[str, Any], entry: Any
) -> list[str]:
    """A search for a case where the claim fails, over the ranges of the scope."""
    ranges = _ranges(scope)
    kept = {name: c for name, c in scope.items() if name not in ranges}
    note = _comment(
        f"Tested values never cover the range of {', '.join(ranges)} (SSS-PRV-006). Name the "
        "values that matter in the claim, or let its requirement ask for a bound or a proof. A "
        "search for a case where the claim fails is worth having either way."
    )
    box = _box(ranges)
    if not box:
        return [*note, *_compare(module, claim, kind, kept, entry)]
    module.plugin.add("falsify")
    head, names = _per_case(module, claim, kind, kept, "search")
    return [
        *note,
        *head,
        *_margin(module, entry, names, box),
        "    # a failure rate of 1% shows in 300 random cases with 95% confidence; a range of",
        '    # whole numbers is written {"integer": [low, high]}',
        "    falsify(",
        "        margin,",
        *_stated(claim, box),
        "        trials=300,",
        "        directed=100,",
        "        max_failure_rate=0.01,",
        "        confidence=0.95,",
        "    )",
    ]


def _whole_range(
    module: _Module, claim: Mapping[str, Any], kind: str, scope: Mapping[str, Any], entry: Any
) -> list[str]:
    """A test that shows the claim over the ranges of the scope, given how fast it can change."""
    box = _box(_ranges(scope))
    module.plugin.add("cover")
    head, names = _per_case(module, claim, kind, scope, kind)
    slopes = ", ".join(f"{_literal(name)}: ..." for name in box)
    return [
        *_comment(
            "Values at points cover the range only with a bound on how fast the margin changes "
            "(ADR-0035). The output of a tool for validated numerics shows it too: report that "
            'with observe_study("enclosure", tool=..., certificate_path=..., certificate=..., '
            "intervals=..., max_width=...) instead (ADR-0020)."
        ),
        *head,
        *_margin(module, entry, names, box),
        "    cover(",
        "        margin,",
        *_stated(claim, box),
        f"        slopes={{{slopes}}},  # the most the margin changes per unit of each input",
        "        slope_basis=...,  # what shows these slopes: a derivation, a paper, an enclosure",
        "        evaluation_error=...,  # the most a computed margin is off by rounding",
        "    )",
    ]


def _study(
    module: _Module, claim: Mapping[str, Any], kind: str, scope: Mapping[str, Any]
) -> list[str]:
    """A test that reports the raw numbers of a study; the audit works out the verdict."""
    form = kind
    if kind == "certified_numeric_bound" and _ranges(scope):
        form = "enclosure"  # a certificate holds for its own numbers only
    helper, body = _STUDIES[form]
    module.plugin.add(helper)
    head, _ = _per_case(module, claim, kind, scope, kind)
    return [*head, *body]


def _run_again(
    claim: Mapping[str, Any], ids: Sequence[str], why: str, options: str, also: Iterable[str] = ()
) -> list[str]:
    """The tests behind the records ``ids``, and those of ``also``, as a command."""
    named = {str(r["evidence_id"]): r["test"] for r in claim["evidence"]}
    tests = sorted({*also, *(named[i] for i in ids if named.get(i))})
    others = sorted(i for i in ids if not named.get(i))
    lines = _comment(why)
    if tests:
        command = " ".join(["python -m pytest", *(shlex.quote(t) for t in tests)]) + options
        lines.append("#   " + "".join(ch for ch in command if ch.isprintable()))
    if others:
        lines += _comment(f"recorded without a test: {', '.join(others)}", "#   ")
    return lines


def _skeleton(
    module: _Module, claim: Mapping[str, Any], kind: str, scope: Mapping[str, Any], entry: Any
) -> list[str]:
    if kind not in _TESTED and kind not in _STUDIES:
        return _comment(f"{kind}: needs a person or a document, not a test.")
    module.tests += 1
    if _by_margin(kind, scope):
        return _whole_range(module, claim, kind, scope, entry)
    if kind in _STUDIES:
        return _study(module, claim, kind, scope)
    return (_search if _ranges(scope) else _compare)(module, claim, kind, scope, entry)


def _by_margin(kind: str, scope: Mapping[str, Any]) -> bool:
    return kind == "certified_numeric_bound" and bool(_box(_ranges(scope)))


def _calls(step: Mapping[str, Any]) -> bool:
    """Whether a skeleton of this step calls the implementation."""
    return step["action"] == "separate_oracle" or any(
        kind in _TESTED or _by_margin(kind, step.get("scope") or {})
        for kind in step.get("kinds", ())
    )


def _blocks(
    module: _Module, claim: Mapping[str, Any], step: Mapping[str, Any], entry: Any
) -> list[list[str]]:
    """What one step of the plan becomes: a comment, a skeleton or several."""
    action = step["action"]
    if action == "state_target":
        why = (
            "The claim does not say for which cases it holds. Give it a scope, then compile again."
        )
        inputs = "; ".join(about for _, about in _ports(entry, "inputs"))
        why += f" Its inputs: {inputs}." if inputs else ""
        ran = "; ".join(scenario_text(scope) for scope in step["ran"])
        return [_comment(why + (f" The tests so far ran at {ran}." if ran else ""))]
    if action == "new_evidence":
        left = "; ".join(region_text(region) for region in step["open_regions"])
        note = _comment(f"The records so far leave this open: {left}.") if left else []
        return [
            [*note, *_skeleton(module, claim, kind, step["scope"], entry)] for kind in step["kinds"]
        ]
    if action == "separate_oracle":
        shared = ", ".join(step["dependencies"])
        why = f"The oracle must not use {shared}: no record would show an error in it now."
        skeleton = _skeleton(module, claim, "independent_numerical_test", claim["scope"], entry)
        return [[*_comment(why), *skeleton]]
    if action == "review":
        kinds = ", ".join(step["kinds"])
        return [_comment(f"{kinds}: needs a person or a document, not a test.")]
    if action == "raise_level":
        return [_comment(f"No gap is left. The next level is {step['next']}: {step['hint']}")]
    why, options = {
        "mend_record": (
            "These records passed and do not count. To mend them, "
            f"{'; and '.join(step.get('hints', ()))}:",
            " --ykn-evidence",
        ),
        "run_skipped": (
            "These tests have no verdict yet"
            + (f" ({'; '.join(step['why'])})" if step.get("why") else "")
            + ". Run them where what they need is installed:",
            " --ykn-evidence",
        ),
        "investigate_failure": ("This failed. Look at it before writing anything new:", ""),
        "refresh_stale": (
            "These records are of older code or of an edited test. Run their tests again:",
            " --ykn-evidence",
        ),
        "state_scope": (
            "These records do not say which case they ran. Report it with observe() in the test:",
            "",
        ),
    }[action]
    return [_run_again(claim, step["evidence"], why, options, step.get("tests", ()))]


def compile_tests(
    report: Mapping[str, Any],
    claims: Sequence[Mapping[str, Any]],
    methods: Mapping[str, Mapping[str, Any]],
) -> tuple[str, int]:
    """``(source of a pytest module, how many skeletons it has)`` for the gaps of ``claims``.

    ``claims`` are the claim rows of an audit, ``report`` their
    :func:`~ykn.evidence.coverage.coverage` and ``methods`` the catalog entries by method id.
    Without a skeleton the source holds comments only, or is empty when nothing is open.
    """
    module = _Module()
    steps: dict[str, list[dict[str, Any]]] = {}
    for step in plan(report):
        steps.setdefault(step["claim_id"], []).append(step)
    broken = {c["claim_id"]: c["error"] for c in report["claims"] if "error" in c}
    calling = {cid for cid, listed in steps.items() if any(_calls(step) for step in listed)}
    for claim in claims:  # imports take their names first, so that no dimension hides one
        if claim["claim_id"] in calling:
            module.implementation(methods.get(str(claim["method_id"])))
    for claim in claims:
        cid = claim["claim_id"]
        entry = methods.get(str(claim["method_id"]))
        blocks = [
            _comment(f"{doubt['why']} (a test that would show it is an answer)")
            for doubt in claim["doubts"]
            if doubt["why"] is not None
        ]
        if cid in broken:
            blocks.append(_comment(f"No skeleton: {broken[cid]}."))
        for step in steps.get(cid, ()):
            blocks += _blocks(module, claim, step, entry)
        if blocks:
            title = [*_comment(f"--- {cid} ---"), *_comment(claim["proposition"])]
            module.blocks += [title, *blocks]
    return module.source(), module.tests
