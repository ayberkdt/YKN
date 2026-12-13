"""Run a project's tests against mutants of one file, in a copy (ADR-0016).

The mutants come from :mod:`ykn.evidence.mutation` (pure: it only parses).
This adapter is the part that runs code: it copies the project into a
temporary directory, puts the copy's import roots first on ``PYTHONPATH``
(so an editable install of the original does not shadow it), and runs the
user's test command (no shell) once on the unchanged copy, once on the canary
and once per mutant. The project itself is never written.

Statuses: ``baseline_failed`` (the tests fail on the unchanged code),
``not_exercised`` (they pass even when the function raises),
``canary_inconclusive`` (the canary run timed out: whether the tests reach the
function is not known), ``complete`` or ``partial`` (fewer mutants run than
found). Only the last two run mutants.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
import time
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any, Final, Protocol

__all__ = ["MAX_RUNS", "MutantLike", "analyse"]

#: Most mutants one analysis runs (each is a full run of the test command).
MAX_RUNS: Final = 200
_IGNORED_DIRS: Final = (".git", ".venv", "venv", "__pycache__", ".mypy_cache", ".ruff_cache")


class MutantLike(Protocol):
    """A mutant: the whole mutated file and its description.

    It may also carry ``step`` (the relative change of a float constant) and ``escalations``
    (mutants of the same constant with larger steps), read with ``getattr``.
    """

    @property
    def source(self) -> str: ...

    def to_dict(self) -> dict[str, Any]: ...


def _copy_project(root: Path, into: Path) -> None:
    shutil.copytree(root, into, ignore=shutil.ignore_patterns(*_IGNORED_DIRS))


def _run(
    command: Sequence[str], cwd: Path, env: dict[str, str], timeout: float
) -> tuple[str, float, list[str]]:
    """``(status, seconds, last output lines)``; status ``pass``, ``fail`` or ``timeout``."""
    begin = time.perf_counter()
    try:
        done = subprocess.run(  # the user's own test command, in a copy
            list(command),
            cwd=cwd,
            env=env,
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )
    except subprocess.TimeoutExpired:
        return "timeout", round(time.perf_counter() - begin, 3), []
    tail = [line[:200] for line in ((done.stdout or "") + (done.stderr or "")).splitlines()]
    tail = [line for line in tail if line.strip()][-20:]
    status = "pass" if done.returncode == 0 else "fail"
    return status, round(time.perf_counter() - begin, 3), tail


def _last(lines: list[str]) -> str:
    """The line that says what happened: the last error or test summary, else the last line.

    A usage error prints its message and then context lines (pytest's ``rootdir:``); the last
    line alone would hide why the run failed.
    """
    for line in reversed(lines):
        low = line.lower()
        if "error" in low or " failed" in low or " passed" in low:
            return line.strip()
    return lines[-1] if lines else ""


def analyse(
    root: Path,
    path: str,
    qualname: str,
    command: Sequence[str],
    canary: MutantLike,
    all_mutants: Sequence[MutantLike],
    *,
    roots: Sequence[str] = ("src",),
    operators: Sequence[str] = (),
    max_mutants: int = 50,
    timeout: float = 300.0,
    progress: Callable[[str], None] | None = None,
    sensitivity: bool = False,
) -> dict[str, Any]:
    """Run the canary and up to ``max_mutants`` of ``all_mutants`` (sources of ``path``).

    ``command`` is run as given (no shell) in a temporary copy of ``root`` with
    the copy's ``roots`` first on ``PYTHONPATH``. The project itself is never
    written.

    With ``sensitivity``, a surviving mutant that carries ``escalations`` (the same float
    constant changed by larger relative steps) has them run in order until one is killed;
    its row gets ``sensitivity``. The counts stay those of the mutants themselves.
    """
    if not command:
        raise ValueError("a test command is required")
    if not 1 <= max_mutants <= MAX_RUNS:
        raise ValueError(f"max_mutants must be between 1 and {MAX_RUNS}")
    source = (root / path).read_text(encoding="utf-8")
    chosen = list(all_mutants)[:max_mutants]
    result: dict[str, Any] = {
        "path": path,
        "function": qualname,
        "command": list(command),
        "operators": list(operators),
        "mutants_found": len(all_mutants),
        "mutants_run": 0,
        "status": None,
        "baseline": None,
        "canary": None,
        "mutants": [],
        "counts": {"killed": 0, "survived": 0, "timeout": 0},
    }
    if sensitivity:
        result["sensitivity_runs"] = 0
    with tempfile.TemporaryDirectory(prefix="ykn-mutation-") as tmp:
        work = Path(tmp) / "project"
        _copy_project(root, work)
        env = dict(os.environ)
        paths = [str(work / r) for r in roots]
        # entries already set stay, made absolute: the run's working directory is the copy
        paths += [str(Path(p).resolve()) for p in env.get("PYTHONPATH", "").split(os.pathsep) if p]
        env["PYTHONPATH"] = os.pathsep.join(paths)
        env["PYTHONDONTWRITEBYTECODE"] = "1"
        target = work / path

        def attempt(text: str) -> tuple[str, float, list[str]]:
            target.write_text(text, encoding="utf-8")
            try:
                return _run(command, work, env, timeout)
            finally:
                target.write_text(source, encoding="utf-8")

        say = progress or (lambda _line: None)
        say("baseline: running the tests on the unchanged copy")
        status, seconds, tail = _run(command, work, env, timeout)
        result["baseline"] = {"status": status, "seconds": seconds, "last_line": _last(tail)}
        if status != "pass":
            result["baseline"]["output_tail"] = tail
            result["status"] = "baseline_failed"
            return result
        say(f"baseline {status} ({seconds:.1f}s); canary: the function raises")
        status, seconds, tail = attempt(canary.source)
        result["canary"] = {"status": status, "seconds": seconds, "last_line": _last(tail)}
        if status == "pass":
            result["status"] = "not_exercised"
            return result
        if status != "fail":
            # a timeout is not a failure the canary caused: the tests may never reach it
            result["canary"]["output_tail"] = tail
            result["status"] = "canary_inconclusive"
            return result
        for number, mutant in enumerate(chosen, start=1):
            status, seconds, tail = attempt(mutant.source)
            verdict = {"fail": "killed", "pass": "survived", "timeout": "timeout"}[status]
            row = mutant.to_dict()
            say(f"mutant {number}/{len(chosen)} {row.get('mutant_id')}: {verdict} ({seconds:.1f}s)")
            result["counts"][verdict] += 1
            entry: dict[str, Any] = {
                **row,
                "result": verdict,
                "seconds": seconds,
                "last_line": _last(tail),
            }
            larger = tuple(getattr(mutant, "escalations", ()))
            if sensitivity and verdict == "survived" and larger:
                tried: list[dict[str, Any]] = []
                noticed = None
                for bigger in larger:
                    status, seconds, tail = attempt(bigger.source)
                    result["sensitivity_runs"] += 1
                    outcome = {"fail": "killed", "pass": "survived", "timeout": "timeout"}[status]
                    say(f"  {bigger.to_dict().get('mutant_id')}: {outcome} ({seconds:.1f}s)")
                    tried.append({**bigger.to_dict(), "step": bigger.step, "result": outcome})
                    if outcome == "killed":
                        noticed = bigger.to_dict().get("description")
                        break
                entry["sensitivity"] = {
                    "step": getattr(mutant, "step", None),
                    "tried": tried,
                    "noticed_at": noticed,
                }
            result["mutants"].append(entry)
        result["mutants_run"] = len(chosen)
    result["status"] = "complete" if len(chosen) == len(all_mutants) else "partial"
    return result
