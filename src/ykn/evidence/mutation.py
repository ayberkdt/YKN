"""Scientific mutation analysis: would the tests notice a wrong formula? (ADR-0016)

A passing test shows that the code agrees with the test on the inputs it ran.
It does not show that the test would *fail* on wrong code. Mutation analysis
asks exactly that. It changes one thing in the method's own function (a
mutant), runs the user's test command, and records whether the tests failed:

- ``killed``: the tests noticed;
- ``survived``: they did not;
- ``timeout``: the run did not finish.

Operators (each changes one node of the function, nothing else in the file):

======================  ====================================================
``arithmetic``          ``+`` and ``-``, ``*`` and ``/``, ``**`` to ``*``
``comparison``          ``<`` and ``<=``, ``>`` and ``>=``, ``==`` and ``!=``
``constant``            an integer ``n`` to ``n + 1``; a float ``c`` to
                        ``c * (1 + 1e-3)`` (a coefficient slightly wrong),
                        ``0.0`` to ``1e-3``
``sign``                unary minus removed
======================  ====================================================

This module only builds mutants (pure, from the parsed source): the evidence
layer runs no code. :mod:`ykn.adapters.mutation` copies the project and runs
the tests. Safeguards there:

- **Work on a copy.** Every run happens in a temporary copy of the project, so
  the user's files are never written. The copy's import roots are put first on
  ``PYTHONPATH``, so an editable install of the original does not shadow it.
- **Baseline first.** The tests must pass on the unchanged copy. Otherwise
  there is nothing to measure.
- **Canary.** A mutant whose function raises at once must be killed.
  Otherwise the tests do not call the method, or the copy is not the code that
  ran, and every survivor would be meaningless. The result is then
  ``not_exercised``.

The rest of the file is kept as written. Only the function's lines are
replaced by the unparsed mutated function, so comments inside the function are
lost in the mutant.

A survivor is either a gap in the tests or an *equivalent* mutant (one that
computes the same values). Equivalence is not decided, so a survivor is a
question, not a verdict. Counts are reported, never a single score.
"""

from __future__ import annotations

import ast
import copy
import functools
from collections.abc import Callable, Iterator, Sequence
from dataclasses import dataclass
from typing import Any, Final

__all__ = [
    "MAX_MUTANTS",
    "OPERATORS",
    "Mutant",
    "mutants",
]

OPERATORS: Final = ("arithmetic", "comparison", "constant", "sign")
#: Most mutants one analysis runs (each is a full run of the test command).
MAX_MUTANTS: Final = 200
#: Relative change of a float constant.
FLOAT_STEP: Final = 1e-3
#: Larger relative changes tried on a float constant whose mutant survived, when the
#: caller asks how large a coefficient error the tests notice (``--sensitivity``).
SENSITIVITY_STEPS: Final = (1e-2, 1e-1)

_SWAP_BIN: Final = {
    ast.Add: ast.Sub,
    ast.Sub: ast.Add,
    ast.Mult: ast.Div,
    ast.Div: ast.Mult,
    ast.Pow: ast.Mult,
}
_SWAP_CMP: Final = {
    ast.Lt: ast.LtE,
    ast.LtE: ast.Lt,
    ast.Gt: ast.GtE,
    ast.GtE: ast.Gt,
    ast.Eq: ast.NotEq,
    ast.NotEq: ast.Eq,
}
_SYMBOL: Final = {
    ast.Add: "+",
    ast.Sub: "-",
    ast.Mult: "*",
    ast.Div: "/",
    ast.Pow: "**",
    ast.Lt: "<",
    ast.LtE: "<=",
    ast.Gt: ">",
    ast.GtE: ">=",
    ast.Eq: "==",
    ast.NotEq: "!=",
}


@dataclass(frozen=True)
class Mutant:
    """One change to the function: where, which operator, what it does."""

    mutant_id: str
    operator: str
    line: int
    description: str
    source: str  # the whole file with the function replaced
    #: relative change of a float constant (``None`` for other operators)
    step: float | None = None
    #: the same constant changed by each of :data:`SENSITIVITY_STEPS`, in order
    escalations: tuple[Mutant, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return {
            "mutant_id": self.mutant_id,
            "operator": self.operator,
            "line": self.line,
            "description": self.description,
        }


def _find(tree: ast.Module, qualname: str) -> ast.FunctionDef | ast.AsyncFunctionDef:
    body: Sequence[ast.stmt] = tree.body
    parts = qualname.split(".")
    for depth, part in enumerate(parts):
        for node in body:
            if isinstance(node, ast.ClassDef) and node.name == part and depth < len(parts) - 1:
                body = node.body
                break
            if (
                isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
                and node.name == part
                and depth == len(parts) - 1
            ):
                return node
        else:
            break
    raise ValueError(f"no function {qualname!r} in the file")


def _nudged(value: float, step: float = FLOAT_STEP) -> float:
    """A float slightly wrong: ``c * (1 + step)``, and ``step`` for zero (where a
    relative step changes nothing; found on Uncertis, where 0.0 -> 0.0 survived)."""
    return value * (1 + step) if value != 0 else step


def _sites(function: ast.AST) -> Iterator[tuple[str, ast.AST, str]]:
    """``(operator, node, description)`` for every mutable node (breadth first)."""
    for node in ast.walk(function):
        if isinstance(node, ast.BinOp) and type(node.op) in _SWAP_BIN:
            new = _SWAP_BIN[type(node.op)]
            yield (
                "arithmetic",
                node,
                f"{_SYMBOL[type(node.op)]} -> {_SYMBOL[new]}",
            )
        elif (
            isinstance(node, ast.Compare) and len(node.ops) == 1 and type(node.ops[0]) in _SWAP_CMP
        ):
            swapped = _SWAP_CMP[type(node.ops[0])]
            yield ("comparison", node, f"{_SYMBOL[type(node.ops[0])]} -> {_SYMBOL[swapped]}")
        elif (
            isinstance(node, ast.Constant)
            and isinstance(node.value, (int, float))
            and not isinstance(node.value, bool)
        ):
            if isinstance(node.value, int):
                yield ("constant", node, f"{node.value} -> {node.value + 1}")
            else:
                yield ("constant", node, f"{node.value!r} -> {_nudged(node.value)!r}")
        elif isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub):
            yield ("sign", node, "unary minus removed")


def _apply(node: ast.AST, operator: str) -> ast.AST:
    """The mutated replacement of ``node`` (a new node; the original is untouched)."""
    if operator == "arithmetic":
        assert isinstance(node, ast.BinOp)
        changed = copy.copy(node)
        changed.op = _SWAP_BIN[type(node.op)]()
        return changed
    if operator == "comparison":
        assert isinstance(node, ast.Compare)
        changed_cmp = copy.copy(node)
        changed_cmp.ops = [_SWAP_CMP[type(node.ops[0])]()]
        return changed_cmp
    if operator == "constant":
        assert isinstance(node, ast.Constant)
        value = node.value
        assert isinstance(value, (int, float))
        new_value = value + 1 if isinstance(value, int) else _nudged(value)
        return ast.copy_location(ast.Constant(new_value), node)
    assert isinstance(node, ast.UnaryOp)
    return node.operand


def _set_value(value: float) -> Callable[[ast.AST], ast.AST]:
    """A replacement maker: the constant at ``target`` becomes ``value``."""

    def make(target: ast.AST) -> ast.AST:
        return ast.copy_location(ast.Constant(value), target)

    return make


class _Replace(ast.NodeTransformer):
    def __init__(self, target: ast.AST, replacement: ast.AST) -> None:
        self.target = target
        self.replacement = replacement

    def visit(self, node: ast.AST) -> Any:
        if node is self.target:
            return self.replacement
        return super().visit(node)


def _splice(source: str, function: ast.FunctionDef | ast.AsyncFunctionDef, new: ast.AST) -> str:
    """``source`` with the function's lines (decorators included) replaced by ``new``."""
    lines = source.splitlines(keepends=True)
    start = min([function.lineno, *(d.lineno for d in function.decorator_list)]) - 1
    end = function.end_lineno or function.lineno
    indent = " " * function.col_offset
    text = ast.unparse(ast.fix_missing_locations(new))
    body = "".join(indent + line + "\n" if line else "\n" for line in text.splitlines())
    return "".join(lines[:start]) + body + "".join(lines[end:])


def mutants(
    source: str, qualname: str, operators: Sequence[str] = OPERATORS
) -> tuple[Mutant, list[Mutant]]:
    """The canary and the mutants of function ``qualname`` in ``source``.

    Raises :class:`ValueError` when the function is not in the file or an
    operator is unknown.
    """
    unknown = sorted(set(operators) - set(OPERATORS))
    if unknown:
        raise ValueError(f"unknown mutation operator(s): {', '.join(unknown)}")
    tree = ast.parse(source)
    function = _find(tree, qualname)
    raising = copy.deepcopy(function)
    raising.body = [
        *(
            [function.body[0]]
            if function.body
            and isinstance(function.body[0], ast.Expr)
            and isinstance(function.body[0].value, ast.Constant)
            and isinstance(function.body[0].value.value, str)
            else []
        ),
        ast.parse("raise AssertionError('ykn mutation canary')").body[0],
    ]
    canary = Mutant(
        "canary",
        "canary",
        function.lineno,
        "the function raises",
        _splice(source, function, raising),
    )
    out = []
    unchanged = _splice(source, function, function)
    order = list(ast.walk(function))
    sites = sorted(
        _sites(function),
        key=lambda s: (getattr(s[1], "lineno", 0), getattr(s[1], "col_offset", 0), s[0]),
    )

    def mutated(node: ast.AST, replace: Callable[[ast.AST], ast.AST]) -> str:
        clone = copy.deepcopy(function)
        target = list(ast.walk(clone))[next(i for i, n in enumerate(order) if n is node)]
        return _splice(source, function, _Replace(target, replace(target)).visit(clone))

    for number, (operator, node, description) in enumerate(sites):  # in source order
        if operator not in operators:
            continue
        text = mutated(node, functools.partial(_apply, operator=operator))
        if text == unchanged:
            continue  # changes nothing (it would only ever "survive"): not a mutant
        line = getattr(node, "lineno", function.lineno)
        step = None
        escalations: list[Mutant] = []
        if operator == "constant" and isinstance(node, ast.Constant):
            value = node.value
            if isinstance(value, float):
                step = FLOAT_STEP
                for larger in SENSITIVITY_STEPS:
                    bigger = _nudged(value, larger)
                    escalations.append(
                        Mutant(
                            f"M{number:03d}@{larger:g}",
                            operator,
                            line,
                            f"{value!r} -> {bigger!r}",
                            mutated(node, _set_value(bigger)),
                            larger,
                        )
                    )
        out.append(
            Mutant(f"M{number:03d}", operator, line, description, text, step, tuple(escalations))
        )
    return canary, out
