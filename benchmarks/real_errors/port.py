"""Put a corrected mistake back into the newest version of a package.

What the correction changed inside the function is undone there and nowhere else: code, docstring
and comments. This is what the Magma benchmark calls forward-porting. A mistake is dropped when the
function has gone, when the corrected lines are no longer in it, or when the result would differ
from the newest version in anything else than the mistake.
"""

from __future__ import annotations

import ast
import difflib
from dataclasses import dataclass
from pathlib import Path

from edits import Blobs, Edit, Function, changed, functions, git, own_code


@dataclass(frozen=True)
class Ported:
    """The newest file of a package, and the same file with the mistake back in it."""

    path: str
    now: str
    wrong: str


class Gone(Exception):
    """Why a mistake cannot be put back."""


def _span(function: Function) -> tuple[int, int]:
    """First and last line, decorators included, counted from zero, end exclusive."""
    first = min([function.lineno, *(d.lineno for d in function.decorator_list)])
    return first - 1, function.end_lineno or function.lineno


def _home(repository: Path, blobs: Blobs, edit: Edit) -> str:
    """The file that holds the function today: the same one, or the only other one."""
    here = blobs.tree(f"HEAD:{edit.path}")
    if here is not None and edit.function in here[1]:
        return edit.path
    found = [
        path
        for path in git(
            repository, "grep", "-l", "-E", rf"^def {edit.function}\(", "HEAD", "--", "*.py"
        ).splitlines()
        if own_code(path.partition(":")[2])
    ]
    if len(found) != 1:
        raise Gone("the function is gone or stands in several files")
    return found[0].partition(":")[2]


def _undone(old: list[str], new: list[str], today: list[str]) -> list[str]:
    """``today`` with every change from ``old`` to ``new`` taken back, line by line."""
    out = list(today)
    bare = [line.rstrip() for line in out]
    for tag, a, b, c, d in reversed(
        difflib.SequenceMatcher(None, old, new, autojunk=False).get_opcodes()
    ):
        if tag == "equal":
            continue
        wanted = [line.rstrip() for line in new[c:d]]
        if wanted:
            at = [i for i in range(len(bare)) if bare[i : i + len(wanted)] == wanted]
            if len(at) > 1:
                at = [i for i in at if c and i and bare[i - 1] == new[c - 1].rstrip()]
            if len(at) != 1:
                raise Gone("the corrected lines are not in the function any more")
            start, end = at[0], at[0] + len(wanted)
        else:
            before = new[c - 1].rstrip() if c else ""
            at = [i for i, line in enumerate(bare) if line == before]
            if len(at) != 1 or not c:
                raise Gone("the place of the removed lines is not clear")
            start = end = at[0] + 1
        out[start:end] = old[a:b]
        bare[start:end] = [line.rstrip() for line in old[a:b]]
    return out


def _by_expression(edit: Edit, old: Function, new: Function, now: str) -> str:
    """The newest file with the wrong expressions in place of the right ones."""
    today = functions(ast.parse(now))[edit.function]
    if ast.get_docstring(old) != ast.get_docstring(new):
        raise Gone("the docstring was changed as well, and the lines are gone")
    text = now.splitlines(keepends=True)
    places: list[tuple[int, int, int, int, str]] = []
    for before, after in changed(old, new):
        wanted = ast.dump(after)
        at = [node for node in ast.walk(today) if ast.dump(node) == wanted]
        if len(at) != 1 or not isinstance(at[0], ast.expr):
            raise Gone("the corrected expression is not in the function once")
        node = at[0]
        assert node.end_lineno is not None
        assert node.end_col_offset is not None
        source = ast.unparse(before)
        if isinstance(before, ast.BinOp | ast.UnaryOp | ast.Compare | ast.BoolOp | ast.IfExp):
            source = f"({source})"
        places.append((node.lineno, node.col_offset, node.end_lineno, node.end_col_offset, source))
    for line, column, end, stop, source in sorted(places, reverse=True):
        first, last = text[line - 1].encode(), text[end - 1].encode()
        text[line - 1 : end] = [(first[:column] + source.encode() + last[stop:]).decode()]
    return "".join(text)


def port(repository: Path, blobs: Blobs, edit: Edit) -> Ported:
    """Put one mistake back, or raise :class:`Gone` with the reason."""
    old, new = blobs.tree(f"{edit.parent}:{edit.path}"), blobs.tree(f"{edit.commit}:{edit.path}")
    assert old is not None
    assert new is not None
    path = _home(repository, blobs, edit)
    now = blobs.tree(f"HEAD:{path}")
    if now is None:
        raise Gone("the newest file cannot be parsed")
    before, after = old[1][edit.function], new[1][edit.function]
    here = now[1][edit.function]
    a, b = _span(before)
    c, d = _span(after)
    e, f = _span(here)
    lines = now[0].splitlines(keepends=True)
    try:
        undone = _undone(
            old[0].splitlines(keepends=True)[a:b],
            new[0].splitlines(keepends=True)[c:d],
            lines[e:f],
        )
        wrong = "".join([*lines[:e], *undone, *lines[f:]])
        _same_mistake(edit, now[0], wrong)
    except Gone:
        wrong = _by_expression(edit, before, after, now[0])
        _same_mistake(edit, now[0], wrong)
        told = {line.strip() for line in new[0].splitlines()[c:d] if "#" in line}
        told -= {line.strip() for line in old[0].splitlines()[a:b]}
        if any(line.strip() in told for line in wrong.splitlines()):
            raise Gone("a comment of the correction would still tell of it") from None
    return Ported(path, now[0], wrong)


def _same_mistake(edit: Edit, now: str, wrong: str) -> None:
    """Whether the two files differ in this function, by the corrected expressions, alone."""
    try:
        there = functions(ast.parse(wrong))
    except (SyntaxError, ValueError) as error:
        raise Gone("the result cannot be parsed") from error
    here = functions(ast.parse(now))
    if here.keys() != there.keys():
        raise Gone("the result has other functions")
    for name, function in here.items():
        if name != edit.function and ast.dump(function) != ast.dump(there[name]):
            raise Gone("another function would change")
    pairs = changed(there[edit.function], here[edit.function])
    if sorted(ast.unparse(x) for x, _ in pairs) != sorted(edit.before) or sorted(
        ast.unparse(y) for _, y in pairs
    ) != sorted(edit.after):
        raise Gone("the function has changed too much since the correction")
