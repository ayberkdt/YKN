"""A first claim for a whole range: its test reads the function instead of running it (ADR-0052).

``ykn start`` turns the answers of a person into such a test when what is said of the function is
a formula and an input has a range, such as ``6500..42000``. The formula is looked at before
anything is written: a claim that the source contradicts, or that this version of YKN cannot read,
is refused with the reason, so that nobody is left with a test that cannot pass.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any, Final

from ykn._core.config import ProjectConfig
from ykn.catalog.signatures import Function
from ykn.evidence.formula import ACCEPTABLE, judge_formula, shown_scope
from ykn.evidence.skeletons import comment, literal
from ykn.evidence.studybase import ASSUMPTIONS
from ykn.reading.project import Sources
from ykn.theory.formulas import FormulaError, parse, parse_expression

__all__ = ["Shown", "from_source", "no_formula", "test_source"]

_WIDTH: Final = 88
_NOTE: Final = (
    "The function is read, not run: for every input of the box its source has to compute this "
    "formula, and the rounding of floats has to stay within the error. The formula must not come "
    "from the code: say here from which paper or book it is."
)


@dataclass(frozen=True, slots=True)
class Shown:
    """What was found when the claim was tried."""

    scope: dict[str, Any]
    #: What the study has to accept by name, with the reason.
    accept: dict[str, str]
    #: The inputs that keep their defaults, with these.
    defaults: dict[str, Any]


def no_formula(text: str, inputs: Sequence[str]) -> str | None:
    """Why ``text`` is no formula about ``inputs`` in the way YKN reads them, or ``None``."""
    try:
        if "=" in text:
            left, relation, right = parse(text)
            if relation != "=":
                return "it is no equation"
            names = left.names() | right.names()
        else:
            names = parse_expression(text).names()
    except FormulaError as error:
        return str(error)
    return None if names & set(inputs) else f"it does not speak of {' or '.join(inputs)}"


def from_source(
    config: ProjectConfig,
    function: Function,
    formula: str,
    box: Mapping[str, Any],
    relative_error: str,
) -> Shown:
    """Try the claim; :class:`ValueError` says why it cannot be shown."""
    if function.bound:
        raise ValueError(
            "a range is shown for a function so far, not for a method of an object: list values"
        )
    study = {
        "kind": "formula",
        "function": function.symbol,
        "formula": formula,
        "box": dict(box),
        "relative_error": relative_error,
        "accept": list(ACCEPTABLE),
    }
    reasons, values = judge_formula(study, Sources.of(config))
    if reasons:
        raise ValueError(
            f"it is not shown for the whole range: {'; '.join(reasons)}. A list of values, such "
            "as 1, 2, 5, makes a test that runs the function instead"
        )
    assert not values[ASSUMPTIONS]  # all of it was accepted
    library = values["c_library"]
    accept = {}
    if library:
        are = "is as accurate as it was" if len(library) == 1 else "are as accurate as they were"
        accept["c_library"] = f"{_listed(library)} {are} measured to be"
    if len(values["granted"]) > len(library):
        accept["reading"] = "; ".join(values["granted"][len(library) :])
    shown = {**{n: low for n, (low, _) in values["box"].items()}, **values["read_for"]}
    defaults = {name: value for name, value in shown.items() if name not in box}
    return Shown(shown_scope(values), accept, defaults)


def test_source(
    function: Function,
    claim_id: str,
    statement: str,
    formula: str,
    box: Mapping[str, Any],
    relative_error: str,
    shown: Shown,
    name: str,
) -> str:
    """The test, complete as it stands."""
    lines = [
        *comment(f"Shows {claim_id}: {statement}", width=_WIDTH),
        "#",
        *comment(_NOTE, width=_WIDTH),
        "",
        "import pytest",
        "from ykn.evidence.pytest_plugin import prove_formula",
        "",
        f"from {function.module} import {function.name}",
        "",
        "",
        f'@pytest.mark.ykn_claim({literal(claim_id)}, kind="certified_numeric_bound")',
        f"def {name}():",
        "    prove_formula(",
        f"        {function.name},",
        f"        {literal(formula)},",
        "        box={",
        *(f"            {literal(n)}: {_side(side)}," for n, side in box.items()),
        "        },",
    ]
    if shown.defaults:
        kept = ", ".join(f"{n} = {value}" for n, value in shown.defaults.items())
        lines[-1:-1] = comment(f"left at the default: {kept}", "            # ", _WIDTH)
    lines.append(f"        relative_error={relative_error},")
    if shown.accept:
        lines.append("        # taken for granted:")
        for key, why in shown.accept.items():
            first, *rest = comment(f"- {key}: {why}", "        # ", _WIDTH - 2)
            lines += [first, *(line.replace("# ", "#   ", 1) for line in rest)]
        lines.append(f"        accept={literal(list(shown.accept))},")
    return "\n".join([*lines, "    )", ""])


test_source.__test__ = False  # type: ignore[attr-defined]  # no test of pytest


def _listed(names: Sequence[str]) -> str:
    return " and ".join([", ".join(names[:-1]), names[-1]] if len(names) > 1 else names)


def _side(side: Any) -> str:
    """A side of the box as Python writes it; the ends are texts of numbers."""
    return f"[{', '.join(map(str, side))}]" if isinstance(side, list | tuple) else str(side)
