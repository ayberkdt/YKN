"""Places where code contradicts itself, as questions: ``ykn slips`` (ADR-0057)."""

from __future__ import annotations

import argparse
import ast
import os
import re
import warnings
from collections import Counter
from collections.abc import Iterable, Sequence
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass, replace
from pathlib import Path, PurePosixPath
from typing import TYPE_CHECKING, Any, Final

from ykn._core.config import ConfigError, load_config
from ykn.catalog.build import (
    SourceFile,
    collect_inputs,
    guess_roots,
    is_test_file,
    module_of,
    posix_path,
)
from ykn.commands.shell import CommandError, ExitCode, Reply, plain, some_count
from ykn.reading.project import Sources
from ykn.slips.calls import Calls
from ykn.slips.rules import RULES, Slip, slips_in, symbols_in

if TYPE_CHECKING:
    from ykn.commands.shell import Commands

#: How many files are worth the start of another process.
_WORTH: Final = 40
#: What answers a question where it is asked.
_MEANT: Final = re.compile(rb"#\s*ykn:\s*meant\b")
_OF_TESTS: Final = frozenset({"tests", "test", "testing"})


@dataclass(frozen=True, slots=True)
class _Looked:
    """What was found in one file, or why it is not read."""

    path: str
    slips: tuple[Slip, ...] = ()
    meant: tuple[Slip, ...] = ()
    problem: str = ""


def _cmd_slips(args: argparse.Namespace) -> Reply:
    try:
        project = _Project.of(args.project)
    except ConfigError as exc:
        raise CommandError(str(exc), kind="bad_config") from None
    files, wanted = _asked(project, args.names)
    rules = args.only or RULES
    looked = _look_at(args.project, project, files, args.jobs)
    found, meant = (
        [slip for own in each for slip in own if slip.rule in rules and _is_wanted(slip, wanted)]
        for each in ([one.slips for one in looked], [one.meant for one in looked])
    )
    counts = Counter(slip.rule for slip in found)
    problems = [one for one in looked if one.problem]
    read = len(files) - len(problems)
    payload: dict[str, Any] = {
        "command": "slips",
        "files": read,
        "counts": {rule: counts[rule] for rule in RULES},
        "slips": [
            {
                "rule": slip.rule,
                "path": slip.path,
                "line": slip.line,
                "symbol": slip.symbol,
                "text": slip.text,
                "why": slip.why,
            }
            for slip in found
        ],
        "meant": len(meant),
        "not_read": [{"path": one.path, "why": one.problem} for one in problems],
    }
    code = ExitCode.POLICY_VIOLATION if found else ExitCode.OK
    where = f"{read} file{'' if read == 1 else 's'}"
    if not all((project.root / name).exists() for name in wanted):
        # the rest of the file was not asked about, and nothing is said of it
        where = (" and " if found else " or ").join(wanted) if len(wanted) < 4 else "what is named"
    return Reply(code, payload, _in_words(found, where, len(meant), problems))


def _in_words(
    found: Sequence[Slip], where: str, meant: int, problems: Sequence[_Looked]
) -> list[str]:
    lines: list[str] = []
    for slip in found:
        lines += [f"{slip.path}:{slip.line}  {slip.symbol}", f"  {slip.text}"]
        lines += [f"  {slip.why} ({slip.rule})", ""]
    if found:
        many = "1 question" if len(found) == 1 else f"{len(found)} questions"
        lines.append(f"{many} about {where}; which name is right only the author knows")
        lines.append("where it is meant so, end the line with the comment  # ykn: meant")
    else:
        lines.append(f"no place in {where} contradicts itself in a way that is looked for")
        lines.append("that says nothing about whether the numbers are right")
    if meant:
        lines.append(f"{meant} {'is' if meant == 1 else 'are'} answered in the source")
    lines += [f"not read: {one.path}: {one.problem}" for one in problems]
    return lines


# --- the files -----------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class _Project:
    """The files of a project by their paths, and what its functions take."""

    root: Path
    files: dict[str, SourceFile]
    sources: Sources
    calls: Calls

    @classmethod
    def of(cls, project: str) -> _Project:
        config = load_config(cwd=Path(project))
        config = config if config.roots else replace(config, roots=(*guess_roots(config.root),))
        inputs = collect_inputs(config)
        sources = Sources.of(config, inputs)
        files = {posix_path(own.path): own for own in inputs.sources}
        calls = Calls(sources.index, sources.functions)
        return cls(Path(config.root), files, sources, calls)

    def holding(self, name: str) -> list[str]:
        """The files in which a module, a class or a function is."""
        modules = {path: module_of(own)[0] or "" for path, own in self.files.items()}
        below = [path for path, module in modules.items() if _begins(module, name)]
        if below:
            return below
        for path, module in sorted(modules.items(), key=lambda pair: -len(pair[1])):
            if _begins(name, module):
                tree = _parsed(self.files[path].data or b"")
                return [path] if tree is not None and name in symbols_in(tree, module) else []
        return []

    def look_at(self, path: str) -> _Looked:
        """One file, which need not be one that others import."""
        own = self.files.get(path)
        data = own.data if own is not None else (self.root / path).read_bytes()
        if data is None:
            return _Looked(path, problem="it is too large")
        module = (module_of(own)[0] if own is not None else None) or PurePosixPath(path).stem
        tree = _parsed(data)
        if tree is None:
            return _Looked(path, problem="it is no Python of this version")
        lines = data.splitlines()
        found = slips_in(tree, path, module, self.calls)
        meant = tuple(slip for slip in found if _MEANT.search(lines[slip.line - 1]))
        return _Looked(path, tuple(slip for slip in found if slip not in meant), meant)


def _parsed(data: bytes) -> ast.Module | None:
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            return ast.parse(data.removeprefix(b"\xef\xbb\xbf"))
    except (SyntaxError, ValueError, RecursionError):
        return None


def _asked(project: _Project, names: Sequence[str]) -> tuple[list[str], tuple[str, ...]]:
    """The files to look at, and the functions, classes and modules that are meant in them.

    Tests are looked at only where somebody names them or a directory with them: in a test it can
    be meant that something is compared with itself.
    """
    if not names:
        return [path for path in project.files if not _is_a_test(path)], ()
    files: dict[str, None] = {}
    wanted: list[str] = []
    for name in names:
        path = PurePosixPath(Path(name).as_posix()).as_posix()
        if (project.root / path).exists():
            files |= dict.fromkeys(_files_in(project.root, path))
            wanted.append(path)
            continue
        if holding := project.holding(name):
            files |= dict.fromkeys(holding)
            wanted.append(name)
            continue
        try:
            symbol = project.sources.find(name)  # the short name of a function
        except LookupError as exc:
            raise CommandError(str(exc.args[0]), kind="unknown_name") from None
        files |= dict.fromkeys(f.path for f in project.sources.functions if f.symbol == symbol)
        wanted.append(symbol)
    return list(files), tuple(wanted)


def _begins(name: str, start: str) -> bool:
    return bool(start) and (name == start or name.startswith(f"{start}."))


def _is_wanted(slip: Slip, wanted: Iterable[str]) -> bool:
    names = tuple(wanted)
    return not names or any(
        name == "."
        or slip.path == name
        or slip.path.startswith(f"{name}/")
        or _begins(slip.symbol, name)
        for name in names
    )


def _files_in(root: Path, path: str) -> list[str]:
    """A file, or the Python files of a directory without those that are hidden."""
    if (root / path).is_file():
        return [path]
    found = (own.relative_to(root) for own in sorted((root / path).rglob("*.py")))
    return [own.as_posix() for own in found if not any(part[0] == "." for part in own.parts)]


def _is_a_test(path: str) -> bool:
    return is_test_file(path) or bool(_OF_TESTS & {*PurePosixPath(path).parts[:-1]})


_HERE: dict[str, _Project] = {}


def _begin(project: str) -> None:
    _HERE[project] = _Project.of(project)


def _one(project: str, path: str) -> _Looked:
    return _HERE[project].look_at(path)


def _look_at(name: str, project: _Project, files: Sequence[str], jobs: int | None) -> list[_Looked]:
    """What is found in each file, for many from several processes."""
    cores = jobs or min(os.cpu_count() or 1, len(files) // _WORTH)
    if cores <= 1:
        return [project.look_at(path) for path in files]
    with ProcessPoolExecutor(cores, initializer=_begin, initargs=(name,)) as pool:
        return list(pool.map(_one, [name] * len(files), files, chunksize=8))


def _some_rule(text: str) -> str:
    if text not in RULES:
        raise argparse.ArgumentTypeError(f"one of {', '.join(RULES)}")
    return text


def add_slips(commands: Commands) -> None:
    text = "ask about places where the code contradicts itself, such as a name that was not changed"
    sub = commands.add_parser("slips", help=text, description=text)
    sub.add_argument(
        "names",
        nargs="*",
        metavar="NAME",
        help="a file, a directory, a module, a class or a function; "
        "without one, the whole project but for its tests",
    )
    sub.add_argument("--project", default=".", metavar="DIR", help="project directory")
    sub.add_argument(
        "--only",
        action="append",
        type=_some_rule,
        metavar="RULE",
        help=f"one of the rules, can be repeated: {', '.join(RULES)}",
    )
    sub.add_argument(
        "--jobs",
        type=some_count,
        metavar="N",
        help="processes (default: as many as the machine has cores, for a project with many files)",
    )
    plain(sub, "slips", _cmd_slips)
