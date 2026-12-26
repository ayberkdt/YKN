"""The first claim about a function, for a person who has not made one before (ADR-0043).

``ykn start`` finds the function that a person means (:class:`Opening`), asks what should be true
of its result, for which inputs that is to be shown and how close the result has to come
(:func:`converse`), and turns the answers into two files (:func:`draft`):

* the claim, in a file beside the code, which declares the function as well unless that is done;
* a test that runs every case, with ``...`` where the expected values go. When what is said is a
  formula and an input has a range, the test reads the function instead, and is complete
  (:mod:`ykn.evidence.formula_claim`).

The code itself is not changed and nothing is guessed: an expected value taken from the code
would show nothing, so it is left to the person, and the test is skipped until it is there.
"""

from __future__ import annotations

import ast
import itertools
import json
import math
import operator
import re
import tomllib
from collections.abc import Callable, Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from pathlib import Path, PurePosixPath
from typing import TYPE_CHECKING, Any, Final

from ykn._core.config import CONFIG_FILE, ProjectConfig, with_settings
from ykn._core.identifiers import IdKind, is_valid
from ykn._core.text import alike
from ykn.catalog.build import collect_inputs, guess_roots
from ykn.catalog.signatures import Function, Parameter, functions, matching
from ykn.catalog.survey import Project, SurveyedFunction, read_project
from ykn.contracts.spec import SCOPE_SCHEMA_VERSION
from ykn.evidence.audit import known_claims
from ykn.evidence.skeletons import comment, literal

if TYPE_CHECKING:
    from ykn.evidence.formula_claim import Shown

__all__ = [
    "MAX_CASES",
    "WITHIN",
    "Answers",
    "Draft",
    "Opening",
    "Value",
    "answered",
    "converse",
    "draft",
    "read_closeness",
    "read_values",
    "split_input",
]

#: Most cases that one first claim lists: each needs an expected value that a person writes.
MAX_CASES: Final = 64
#: The relative tolerance unless the person names one.
WITHIN: Final = "1e-6"
_WIDTH: Final = 88
_SEPARATE: Final = "list the values that matter, separated by commas, such as 0, 0.5, 1"
_CONSTANTS: Final[Mapping[str, float]] = {"pi": math.pi, "tau": math.tau}
_OPERATORS: Final[Mapping[type[ast.operator], Callable[[Any, Any], Any]]] = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.Pow: operator.pow,
}
_LARGEST: Final = 1e300


@dataclass(frozen=True, slots=True)
class Value:
    """One value of an input."""

    code: str  # how the test writes it: 7000, math.pi / 4, "lu", True
    kept: int | float | str  # what the scope says of it
    named: bool = False  # ``kept`` is only a name: of a function, an array, a constant
    upto: int | float | None = None  # the other end of a range that starts at ``kept``


@dataclass(frozen=True, slots=True)
class Answers:
    """What a person said about a function."""

    says: str
    values: Mapping[str, Sequence[Value]]  # the inputs that were given values
    kept: Mapping[str, Value] = field(default_factory=dict)  # the ones left at their defaults
    within: str = WITHIN

    @property
    def ranged(self) -> bool:
        """Whether an input has a range, so that the source has to show the claim (ADR-0052)."""
        return _ranged(self.values)


@dataclass(frozen=True, slots=True)
class Draft:
    """The files of a first claim; a path is relative to the project."""

    claim_id: str
    claim_path: str
    claim_text: str
    test_path: str
    test_text: str
    cases: int  # 0: the test reads the function and runs no case
    settings: str | None  # the new text of pyproject.toml, or None when it has all that is needed
    added: tuple[str, ...]  # the keys that this adds to [tool.ykn]


# --- the function -------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class Opening:
    """What is known of a project before anything is asked."""

    config: ProjectConfig  # with its source roots, guessed when it names none
    functions: tuple[Function, ...]
    methods: Mapping[str, str]  # by import name: the id under which a function is declared
    claims: frozenset[str]  # the ids of the claims that are there

    @classmethod
    def of(cls, config: ProjectConfig) -> Opening:
        config = config if config.roots else replace(config, roots=(*guess_roots(config.root),))
        inputs = collect_inputs(config)
        catalog = inputs.build().catalog
        if catalog is None:
            raise ValueError("two declarations of the project disagree: see 'ykn catalog build'")
        methods: dict[str, str] = {}
        for entry in catalog["methods"]:
            for made in [entry, *(entry["spec"].get("implementations") or [])]:
                methods.setdefault(str(made.get("symbol")), str(entry["method_id"]))
        listed = tuple(functions(inputs.sources))
        return cls(config, listed, methods, known_claims(config, catalog))

    def find(self, text: str) -> Function:
        """The function that ``text`` means; :class:`ValueError` names those that it could mean."""
        roots = ", ".join(self.config.roots)
        found = matching(self.functions, text)
        if not found:
            near = alike(text.replace(":", "."), [f.symbol for f in self.functions])
            hint = f"; did you mean {' or '.join(near)}?" if near else ""
            raise ValueError(f"no public function {text!r} in {roots}{hint}")
        if len(found) > 1:
            said = ", ".join(f.symbol for f in found[:8])
            more = f" and {len(found) - 8} more" if len(found) > 8 else ""
            raise ValueError(f"{text!r} can mean {len(found)} functions: {said}{more}; name one")
        if (why := _refusal(found[0])) is not None:
            raise ValueError(f"no claim can be started for {found[0].symbol}: {why}")
        return found[0]

    def claim_id(self, function: Function, name: str) -> str:
        """The id of a new claim about ``function``; :class:`ValueError` when it is taken."""
        method_id = self.methods.get(function.symbol) or _method_id(function.symbol)
        claim_id = f"{method_id}#{name}"
        if not is_valid(IdKind.CLAIM_ID, claim_id):
            raise ValueError(f"{name!r} is not a name for a claim: small letters, digits and _")
        if claim_id in self.claims:
            raise ValueError(
                f"there is a claim {claim_id} already; give this one another name (--name)"
            )
        return claim_id

    def suggested(
        self, project: Project | None = None, most: int | None = 5
    ) -> list[tuple[Function, SurveyedFunction]]:
        """Functions that a first claim is easy for, those that the most others rest on first."""
        read = project or read_project(self.config.root, roots=self.config.roots)
        surveyed = {f.symbol: f for f in read.functions}
        fit = [
            (f, seen)
            for f in self.functions
            if (seen := surveyed.get(f.symbol)) is not None
            and seen.numeric
            and f.valued
            and not f.bound
            and f.symbol not in self.methods
            and _refusal(f) is None
            and sum(p.default is None for p in f.parameters) <= 4
        ]
        fit.sort(key=lambda pair: (-pair[1].dependents, len(pair[0].parameters), pair[0].symbol))
        return fit[:most]


def _refusal(function: Function) -> str | None:
    """Why a claim cannot be started for ``function``, or ``None``."""
    if function.attribute:
        return "it is an attribute, not a function that is called with inputs"
    if function.awaited:
        return "it is asynchronous, and the test that would be written calls a plain function"
    if not function.parameters:
        return "it takes no named input, and a claim says for which inputs it holds"
    return None


# --- reading the answers ------------------------------------------------------------------------


def _number(node: ast.expr) -> int | float:
    """The number that a small piece of arithmetic gives; :class:`ValueError` for anything else."""
    value: int | float
    if isinstance(node, ast.Constant) and isinstance(node.value, int | float):
        value = node.value
    elif isinstance(node, ast.Name) and node.id in _CONSTANTS:
        value = _CONSTANTS[node.id]
    elif isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub | ast.UAdd):
        value = _number(node.operand) * (-1 if isinstance(node.op, ast.USub) else 1)
    elif isinstance(node, ast.BinOp) and type(node.op) in _OPERATORS:
        left, right = _number(node.left), _number(node.right)
        work = _OPERATORS[type(node.op)]
        try:
            rough = work(float(left), float(right))  # before any large whole number is made
            value = work(left, right) if abs(rough) < _LARGEST else rough
        except OverflowError:
            value = math.inf
        except (ArithmeticError, TypeError):
            raise ValueError(f"{ast.unparse(node)} is not a number") from None
    else:
        raise ValueError(f"{ast.unparse(node)} is not a value")
    if isinstance(value, complex) or not abs(value) < _LARGEST:
        raise ValueError(f"{ast.unparse(node)} is not a number that a record can hold")
    return value


def _spelled(node: ast.expr) -> str:
    """Arithmetic as Python runs it: ``pi / 4`` is ``math.pi / 4``."""

    class Constants(ast.NodeTransformer):
        def visit_Name(self, name: ast.Name) -> ast.expr:
            return ast.Attribute(ast.Name("math", ast.Load()), name.id, ast.Load())

    copied = ast.parse(ast.unparse(node), mode="eval").body
    return ast.unparse(ast.fix_missing_locations(Constants().visit(copied)))


def _value(node: ast.expr, text: str) -> Value:
    if isinstance(node, ast.Constant) and isinstance(node.value, bool):
        return Value(repr(node.value), str(node.value).lower())
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return Value(literal(node.value), node.value)
    if isinstance(node, ast.Name) and node.id not in _CONSTANTS:
        return Value(literal(node.id), node.id, named=True)
    if (
        isinstance(node, ast.BinOp)
        and isinstance(node.op, ast.Sub)
        and isinstance(node.left, ast.Constant)
        and isinstance(node.right, ast.Constant)
        and _number(node.left) < _number(node.right)
    ):
        raise ValueError(
            f"{ast.unparse(node).replace(' ', '')} reads like a range, and a test shows only the "
            f"values that it runs: {_SEPARATE}"
        )
    number = _number(node)
    alone = isinstance(node, ast.Constant)
    code = (ast.get_source_segment(text, node) or "") if alone else _spelled(node)
    return Value(code, number)


def _range(text: str) -> Value:
    """``6500..42000``: every number between two."""
    ends = [end.strip() for end in text.strip().strip("[]").split("..", 1)]
    try:
        low, high = (_number(ast.parse(end, mode="eval").body) for end in ends)
    except (SyntaxError, ValueError):
        raise ValueError(
            f"{text.strip()!r} is no range between two numbers, such as 6500..42000"
        ) from None
    if not low < high:
        raise ValueError(f"{text.strip()!r} is no range: {ends[0]} is not below {ends[1]}")
    return Value(repr(low), low, upto=high)


def _ranged(values: Mapping[str, Sequence[Value]]) -> bool:
    return any(value.upto is not None for listed in values.values() for value in listed)


def read_values(text: str) -> list[Value]:
    """The values of one input from what a person typed; :class:`ValueError` says what to type.

    ``7000, 42164.5, pi/4`` are numbers, ``"lu"`` is a text and ``sin`` the name of something
    that the test has to make, such as a function or an array. ``6500..42000`` is a range: only
    a formula can be shown for it.
    """
    if ".." in text and not re.search("[\"']", text):
        return [_range(text)]
    source = f"[{text}\n]"
    try:
        listed = ast.parse(source, mode="eval").body
    except (SyntaxError, ValueError):
        listed = None
    if not isinstance(listed, ast.List):
        raise ValueError(
            f"{text.strip()!r} is not a list of values. A test shows only the values that it "
            f"runs, so {_SEPARATE}"
        )
    given = listed.elts
    if len(given) == 1 and isinstance(given[0], ast.List | ast.Tuple | ast.Set):
        given = given[0].elts  # with the brackets
    values: dict[Any, Value] = {}
    for node in given:
        try:
            value = _value(node, source)
        except ValueError as exc:
            hint = "" if _SEPARATE in str(exc) else f"; {_SEPARATE}"
            raise ValueError(f"{exc}{hint}") from None
        values.setdefault((value.kept, isinstance(value.kept, str)), value)
    if not values:
        raise ValueError(f"give at least one value: {_SEPARATE}")
    truths = [value.code in ("True", "False") for value in values.values()]
    if any(truths) and not all(truths):
        raise ValueError("True and False cannot be mixed with other values: 1 == True in Python")
    return list(values.values())


def read_closeness(text: str) -> str:
    """A relative tolerance as it was typed; :class:`ValueError` unless it lies below 1."""
    try:
        close = float(text)
    except ValueError:
        close = math.nan
    if not 0 <= close < 1:
        raise ValueError(
            f"{text!r} is not a relative tolerance: a number from 0 to below 1, such as {WITHIN}"
        )
    return text.strip()


def _sentence(text: str) -> str:
    said = " ".join(text.split())
    if not said:
        raise ValueError("one sentence is needed, such as: the area is pi r^2")
    if len(said) > 900:
        raise ValueError("that is too long for one claim: at most 900 characters")
    return said


def _default(parameter: Parameter) -> Value | None:
    """The default of an input, as far as its text says what it is."""
    if parameter.default is None:
        return None
    node = ast.parse(parameter.default, mode="eval").body
    if isinstance(node, ast.Name | ast.Attribute):  # MU_EARTH, np.inf: the name is all we have
        return Value(literal(parameter.default), parameter.default, named=True)
    try:
        return _value(node, parameter.default)
    except ValueError:
        return None


def converse(
    function: Function,
    ask: Callable[[str], str],
    tell: Callable[[str], None],
    *,
    says: str | None = None,
    values: Mapping[str, Sequence[Value]] | None = None,
    within: str | None = None,
) -> Answers:
    """Ask for what was not given; an answer that cannot be used is explained and asked again."""

    def answer(prompt: str, read: Callable[[str], Any]) -> Any:
        while True:
            try:
                return read(ask(prompt))
            except ValueError as exc:
                tell(f"  {exc}")

    given = dict(values or {})

    def of(name: str) -> Callable[[str], list[Value]]:
        def read(text: str) -> list[Value]:
            found = read_values(text)
            if _ranged({**given, name: found}):
                _one_side_each(says or "", {**given, name: found})
            _counted({**given, name: found})
            return found

        return read

    def named(text: str) -> tuple[str, list[Value]] | None:
        if not text.strip():
            return None
        name, listed = split_input(function, text)
        return name, of(name)(listed)

    if says is None:
        tell("\nWhat should be true of its result? One sentence, as you would write it in a paper.")
        says = answer("> ", _sentence)
    asked = [p for p in function.parameters if p.name not in given]
    if asked:
        tell("\nFor which inputs will you show it? Values separated by commas, such as 0, 0.5, 1.")
        tell("Every combination is one case, and each needs a result to compare with.")
        if _is_formula(says, function):
            tell("What you said is a formula, so a range such as 0..1 can be shown as well.")
    for parameter in asked:
        if parameter.default is None:
            given[parameter.name] = answer(f"{parameter.name}> ", of(parameter.name))
    while optional := [p for p in function.parameters if p.name not in given]:
        tell(f"\nThese keep their defaults: {', '.join(map(str, optional))}")
        tell(f"Enter goes on; {optional[0].name}=1, 2 would give values to {optional[0].name}.")
        more = answer("> ", named)
        if more is None:
            break
        given[more[0]] = more[1]
    if within is None:
        tell("\nHow close does the result have to come, relative to the expected one?")
        within = answer(f"[{WITHIN}]> ", lambda text: read_closeness(text or WITHIN))
    return answered(function, says, given, within)


def _is_formula(says: str, function: Function) -> bool:
    from ykn.evidence.formula_claim import no_formula

    return not function.bound and not no_formula(says, [p.name for p in function.parameters])


def split_input(function: Function, text: str) -> tuple[str, str]:
    """``a=7000, 42164`` as the name of an input of ``function`` and the text of its values."""
    name, equals, listed = text.partition("=")
    name = name.strip()
    inputs = [p.name for p in function.parameters]
    if not equals or name not in inputs:
        raise ValueError(
            f"write NAME=VALUES, where NAME is {' or '.join(inputs)}, such as {inputs[0]}=0, 0.5"
        )
    return name, listed


def answered(
    function: Function, says: str, values: Mapping[str, Sequence[Value]], within: str = WITHIN
) -> Answers:
    """The answers with the defaults that were kept; :class:`ValueError` when one is missing."""
    missing = [p.name for p in function.parameters if p.default is None and p.name not in values]
    if missing:
        raise ValueError(f"no values are given for {', '.join(missing)}")
    kept = {
        p.name: value
        for p in function.parameters
        if p.name not in values and (value := _default(p)) is not None
    }
    given = {p.name: values[p.name] for p in function.parameters if p.name in values}
    if not given:  # every input has a default, and none was given another value
        given = {name: [value] for name, value in kept.items() if not value.named}
        kept = {name: value for name, value in kept.items() if value.named}
    if not given:
        raise ValueError("a claim says for which inputs it holds: give at least one of them values")
    if _ranged(given):
        _one_side_each(says, given)
    _counted(given)
    return Answers(_sentence(says), given, kept, read_closeness(within))


def _one_side_each(says: str, values: Mapping[str, Sequence[Value]]) -> None:
    """What a claim about a range needs; :class:`ValueError` names what is missing."""
    from ykn.evidence.formula_claim import no_formula  # only a claim about a range needs it

    name = next(n for n, listed in values.items() if _ranged({n: listed}))
    if (why := no_formula(says, list(values))) is not None:
        raise ValueError(
            f"a test shows only the values that it runs, so {name} needs a list of them. For a "
            "range the source is read instead, and for that the claim has to be a formula, "
            f"such as T = 2*pi*sqrt(a^3/mu); this is none: {why}"
        )
    several = [n for n, listed in values.items() if len(listed) > 1 or listed[0].named]
    if several:
        raise ValueError(f"{name} has a range, so {several[0]} needs a range or one number as well")


def _counted(values: Mapping[str, Sequence[Value]]) -> int:
    count = math.prod(len(listed) for listed in values.values())
    if count > MAX_CASES:
        raise ValueError(
            f"that makes {count} cases, and each needs an expected value: list fewer values, at "
            f"most {MAX_CASES} combinations"
        )
    return count


# --- the claim ----------------------------------------------------------------------------------


def _method_id(symbol: str) -> str:
    """A method id from an import name: ``mylib.orbit.period`` as it is, others made to fit."""
    words = [re.sub(r"[^a-z0-9_]", "_", part.lower()) for part in symbol.split(".")]
    parts = [word.lstrip("_0123456789") for word in words if word.strip("_0123456789")]
    if len(parts) > 6:
        parts = [parts[0], *parts[-5:]]
    found = ".".join(["project", *parts] if len(parts) == 1 else parts)
    if not is_valid(IdKind.METHOD_ID, found):
        raise ValueError(f"no method id can be made from {symbol!r}")
    return found


def _scope(answers: Answers) -> dict[str, Any]:
    listed = {**answers.values, **{name: [value] for name, value in answers.kept.items()}}
    return {
        name: {
            "set" if any(isinstance(v.kept, str) for v in values) else "points": [
                v.kept for v in values
            ]
        }
        for name, values in listed.items()
    }


def _statement(answers: Answers) -> str:
    """The sentence of the person, with the tolerance that the test uses."""
    return f"{answers.says.rstrip('. ')}, within {answers.within} (relative)"


def _claim(answers: Answers, claim_id: str, shown: Shown | None) -> dict[str, Any]:
    kind = "code_test" if shown is None else "certified_numeric_bound"
    return {
        "claim_id": claim_id,
        "proposition": _statement(answers),
        "scope": _scope(answers) if shown is None else shown.scope,
        "requirement": {"kind": kind},
    }


def _side_file(function: Function, claim: Mapping[str, Any]) -> dict[str, Any]:
    """The declaration of ``function`` with its first claim."""
    summary = function.summary
    return {
        "schema_version": SCOPE_SCHEMA_VERSION,
        "method_id": claim["claim_id"].partition("#")[0],
        **({"summary": summary} if summary and len(summary) <= 200 else {}),
        "implementations": [{"symbol": function.symbol}],
        "citations": [],
        "required_claims": [claim],
    }


def _claim_file(claim: Mapping[str, Any]) -> dict[str, Any]:
    """A claim about a method that is declared already."""
    claim_id = claim["claim_id"]
    subject = {"kind": "method", "id": claim_id.partition("#")[0]}
    return {"schema_version": "1.0", "claim_id": claim_id, "subject": subject, **claim}


def _json(document: Any, indent: str = "") -> str:
    """JSON that a person can read and change: a small part stays on its line."""
    flat = json.dumps(document, ensure_ascii=False)
    if not isinstance(document, dict | list) or not document:
        return flat
    parts = list(document.values()) if isinstance(document, dict) else document
    deep = any(isinstance(v, dict | list) and v for part in parts for v in _inside(part))
    if indent and not deep and len(indent) + len(flat) <= _WIDTH:
        return flat
    inner = indent + "  "
    if isinstance(document, dict):
        names = [f"{json.dumps(name, ensure_ascii=False)}: " for name in document]
        ends = "{}"
    else:
        names, ends = [""] * len(parts), "[]"
    lines = [f"{inner}{name}{_json(part, inner)}" for name, part in zip(names, parts, strict=True)]
    return ends[0] + "\n" + ",\n".join(lines) + f"\n{indent}{ends[1]}"


def _inside(value: Any) -> Iterable[Any]:
    return value.values() if isinstance(value, dict) else value if isinstance(value, list) else ()


# --- the test -----------------------------------------------------------------------------------

_NOTE: Final = (
    "Replace every ... by the expected value. It must not come from the code under test: take "
    "it from a book, a calculation by hand, another program or a measurement, and say here from "
    "which one. Then run: ykn test"
)


def _free(name: str, taken: Collection[str]) -> str:
    while name in taken:
        name += "_"
    return name


def _test(function: Function, answers: Answers, claim_id: str) -> str:
    """The source of a test for every case of the claim, skipped until its value is written."""
    head, _, rest = function.name.partition(".")
    used = {"pytest", "math", "observe_scenario", "EXPECTED", "NAMED"}
    used |= {"expected", "found", "subject", "request"}
    inputs = {name: _free(name, used) for name in answers.values}
    imported = _free(head, {*used, *inputs.values()})
    listed = [value for values in answers.values.values() for value in values]
    names = list(dict.fromkeys(value.code for value in listed if value.named))
    listed += answers.kept.values()
    shows = comment(f"Shows {claim_id}: {_statement(answers)}", width=_WIDTH)
    lines = [*shows, "#", *comment(_NOTE, width=_WIDTH), ""]
    if any("math." in v.code and not v.named and isinstance(v.kept, float) for v in listed):
        lines += ["import math", ""]
    lines += [
        "import pytest",
        "from ykn.evidence.pytest_plugin import observe_scenario",
        "",
        f"from {function.module} import {head}{'' if imported == head else f' as {imported}'}",
        "",
    ]
    if names:
        lines += [
            "# what each name in the table stands for",
            "NAMED = {",
            *(f"    {name}: ...," for name in names),
            "}",
            "",
        ]
    header = ", ".join(inputs.values())
    listed_names = [literal(name) for name in inputs.values()]
    named = listed_names[0] if len(inputs) == 1 else f"({', '.join(listed_names)})"
    said = {**inputs, **{name: value.code for name, value in answers.kept.items()}}
    # the expected values stay out of the ids of the cases, so that a corrected one is the same test
    cases = [
        ", ".join(value.code for value in case)
        for case in itertools.product(*answers.values.values())
    ]
    lines += [
        "EXPECTED = {",
        f"    # {header}: {function.name.rpartition('.')[2]}",
        *(f"    {case if len(inputs) == 1 else f'({case})'}: ...," for case in cases),
        "}",
        "",
        "",
        f"@pytest.mark.ykn_claim({literal(claim_id)})",
        f"@pytest.mark.parametrize({named}, EXPECTED)",
        f"def {_test_name(function, claim_id)}({header}):",
        f"    observe_scenario({', '.join(f'{name}={code}' for name, code in said.items())})",
        f"    expected = EXPECTED[{header}]",
    ]
    waiting = ["expected is ..."]
    called = f"{imported}.{rest}" if rest else imported
    if function.bound:
        lines.append(f"    subject = ...  # the {head} to call it on, such as {imported}(...)")
        waiting.append("subject is ...")
        called = f"subject.{rest}"
    passed = {name: _passed(inputs[name], values) for name, values in answers.values.items()}
    waiting += [f"{passed[name]} is ..." for name in inputs if passed[name] != inputs[name]]
    passed |= {name: value.code for name, value in answers.kept.items() if not value.named}
    return "\n".join(
        [
            *lines,
            f"    if {' or '.join(waiting)}:",
            '        pytest.skip("not filled in yet")',
            f"    found = {called}({', '.join(_arguments(function, answers, passed))})",
            "    # an expected value of 0 needs an absolute tolerance: abs=...",
            f"    assert found == pytest.approx(expected, rel={answers.within}, abs=0)",
            "",
        ]
    )


def _box(answers: Answers) -> dict[str, Any]:
    """The numbers and the ranges that were given, as the texts of a study."""
    return {
        name: value.code if value.upto is None else [value.code, repr(value.upto)]
        for name, (value,) in answers.values.items()
    }


def _shown(config: ProjectConfig, function: Function, answers: Answers) -> Shown:
    from ykn.evidence.formula_claim import from_source

    return from_source(config, function, answers.says, _box(answers), answers.within)


def _ranged_test(function: Function, answers: Answers, claim_id: str, shown: Shown) -> str:
    from ykn.evidence.formula_claim import test_source

    return test_source(
        function,
        claim_id,
        _statement(answers),
        answers.says,
        _box(answers),
        answers.within,
        shown,
        _test_name(function, claim_id),
    )


def _passed(given: str, values: Sequence[Value]) -> str:
    """An input as the call takes it: a name stands for what NAMED holds."""
    if all(value.named for value in values):
        return f"NAMED[{given}]"
    return f"NAMED.get({given}, {given})" if any(v.named for v in values) else given


def _arguments(function: Function, answers: Answers, passed: Mapping[str, str]) -> list[str]:
    """The arguments of the call; one that is left out cannot be followed by position."""
    arguments = []
    gap: str | None = None
    for parameter in function.parameters:
        name = parameter.name
        if not parameter.positional_only:
            arguments += [f"{name}={passed[name]}"] if name in passed else []
        elif name not in passed:
            gap = gap or name
        elif gap is None:
            arguments.append(passed[name])
        elif name in answers.values:
            raise ValueError(f"{name} is given by its place, so give values for {gap} as well")
    return arguments


def _test_name(function: Function, claim_id: str) -> str:
    claim = claim_id.partition("#")[2]
    name = re.sub(r"\W", "_", function.name).lower()
    return f"test_{name}" if claim == "main" else f"test_{name}_{claim}"


# --- the files ----------------------------------------------------------------------------------

_SIDE_FILES: Final = "claims/*.method.json"
_CLAIM_FILES: Final = "claims/*.claim.json"


def _place(patterns: Sequence[str], usual: str, stem: str, key: str) -> str:
    """The path for ``stem`` that one of ``patterns`` finds (``usual`` when there are none)."""
    for pattern in patterns or (usual,):
        path = PurePosixPath(pattern.replace("**/", ""))
        if path.name.count("*") == 1 and not re.search(r"[*?\[]", f"{path.parent}"):
            return (path.parent / path.name.replace("*", stem)).as_posix()
    raise ValueError(f'add "{usual}" to {key} in [tool.ykn] of {CONFIG_FILE}, then run this again')


def _test_directory(root: Path, settings: Mapping[str, Any]) -> str:
    """Where the tests of the project are, as pytest is told or as the directories say."""
    options = settings.get("tool", {}).get("pytest", {})
    paths = options.get("ini_options", options).get("testpaths", [])
    paths = paths.split() if isinstance(paths, str) else paths if isinstance(paths, list) else []
    known = [str(path).rstrip("/") for path in paths]
    return next((p for p in [*known, "tests", "test"] if (root / p).is_dir()), "tests")


def draft(opening: Opening, function: Function, answers: Answers, claim_id: str) -> Draft:
    """The files for the claim ``claim_id`` about ``function``; nothing is written.

    :class:`ValueError` says what stands in the way: a file that is there already, a pattern that
    is missing.
    """
    config = opening.config
    root = config.root
    path = root / CONFIG_FILE if config.source is None else config.source
    text = path.read_bytes().decode("utf-8") if path.is_file() else ""
    stem, _, name = claim_id.partition("#")
    wanted: dict[str, Any] = {"roots": list(config.roots)}
    if not config.declared:
        # it is off by default only because turning it on makes earlier evidence stale
        wanted["static-dependencies"] = True
    shown = _shown(config, function, answers) if answers.ranged else None
    claim = _claim(answers, claim_id, shown)
    if function.symbol not in opening.methods:
        claim_path = _place(config.sidecars, _SIDE_FILES, stem, "sidecars")
        document = _side_file(function, claim)
        wanted["sidecars"] = [_SIDE_FILES]
    else:
        claim_path = _place(config.claims, _CLAIM_FILES, f"{stem}.{name}", "claims")
        document = _claim_file(claim)
        wanted["claims"] = [_CLAIM_FILES]
    settings, added = with_settings(text, wanted)
    directory = _test_directory(root, tomllib.loads(text))
    words = _test_name(function, claim_id)
    where = re.sub(r"\W", "_", function.module.rpartition(".")[2])
    tests = [f"{words}_claim.py", f"test_{where}_{words.removeprefix('test_')}_claim.py"]
    test_path = next((p for t in tests if not (root / (p := f"{directory}/{t}")).exists()), None)
    for taken in (claim_path, test_path or f"{directory}/{tests[0]}"):
        if (root / taken).exists():
            raise ValueError(f"{taken} is there already; it is not overwritten")
    assert test_path is not None
    return Draft(
        claim_id=claim_id,
        claim_path=claim_path,
        claim_text=_json(document) + "\n",
        test_path=test_path,
        test_text=(
            _test(function, answers, claim_id)
            if shown is None
            else _ranged_test(function, answers, claim_id, shown)
        ),
        cases=_counted(answers.values) if shown is None else 0,
        settings=settings if added else None,
        added=tuple(added),
    )
