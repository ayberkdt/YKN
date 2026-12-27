"""Which of the mistakes make a function return other numbers for plain numbers.

    python runnable.py WORK ENVIRONMENT [--jobs 2]

The function is run in both versions with the same random arguments, in processes without network.
A case is kept when the newest version returns the same finite numbers twice for at least ten of
the arguments, and the version with the mistake returns other finite numbers for at least five.
Thirty arguments are written down for the scoring; at most half of them tell the two apart.
"""

from __future__ import annotations

import argparse
import ast
import configparser
import contextlib
import json
import multiprocessing
import re
import shutil
import subprocess
import tempfile
import tomllib
from collections import Counter
from pathlib import Path
from typing import Any, Final

from outcome import KEPT, NEEDED, agree, numbers

TRIES: Final = 1200
SEED: Final = 20261227
SECONDS: Final = 240
VALID: Final = 10
#: Not installed: gigabytes, a GPU or a screen; a function that needs one of them is not run.
HEAVY: Final = re.compile(
    r"^(torch.*|tensorflow.*|jax.*|flax|keras.*|cupy.*|paddle.*|mujoco.*|isaac.*|pyqt.*|pyside.*"
    r"|vtk|pyvista.*|mayavi|open3d|gdal|homeassistant.*|ray|pyspark|transformers|triton.*"
    r"|nvidia.*|warp-lang|openmm.*|psi4|python)$",
    re.IGNORECASE,
)
_NAME = re.compile(r"^\s*([A-Za-z0-9][A-Za-z0-9._-]*)")


def module_of(tree: Path, path: str) -> tuple[Path, str]:
    """The directory to import from and the dotted name of a file."""
    file = tree / path
    parts = [] if file.stem == "__init__" else [file.stem]
    directory = file.parent
    while (directory / "__init__.py").exists() and directory != tree:
        parts.insert(0, directory.name)
        directory = directory.parent
    return directory, ".".join(parts)


def declared(tree: Path) -> list[str]:
    """The names of the packages that a project says it needs, without versions."""
    found: list[str] = []
    with contextlib.suppress(OSError, ValueError, KeyError, TypeError, AttributeError):
        data = tomllib.loads((tree / "pyproject.toml").read_text(encoding="utf-8"))
        found += data.get("project", {}).get("dependencies", [])
        found += list(data.get("tool", {}).get("poetry", {}).get("dependencies", {}))
    with contextlib.suppress(OSError, configparser.Error, UnicodeDecodeError):
        setup = configparser.ConfigParser()
        setup.read_string((tree / "setup.cfg").read_text(encoding="utf-8"))
        found += setup.get("options", "install_requires", fallback="").splitlines()
    with contextlib.suppress(OSError, SyntaxError, ValueError):
        for node in ast.walk(ast.parse((tree / "setup.py").read_text(encoding="utf-8"))):
            if isinstance(node, ast.keyword) and node.arg == "install_requires":
                found += [str(item) for item in ast.literal_eval(node.value)]
    with contextlib.suppress(OSError, UnicodeDecodeError):
        found += (tree / "requirements.txt").read_text(encoding="utf-8").splitlines()
    names = {m.group(1).lower().replace("_", "-") for m in map(_NAME.match, found) if m}
    return sorted(name for name in names if not HEAVY.match(name))


def install(environment: Path, names: list[str], fixed: Path) -> list[str]:
    """Add packages as wheels, without changing what is there; what could not be added."""
    command = [
        "uv", "pip", "install", "-q", "--python", str(environment / "bin/python"),
        "--only-binary", ":all:", "--constraint", str(fixed),
    ]  # fmt: skip
    if not names:
        return []
    with contextlib.suppress(subprocess.SubprocessError):
        subprocess.run([*command, *names], check=True, capture_output=True, timeout=300)
        return []
    left = []
    for name in names:
        try:
            subprocess.run([*command, name], check=True, capture_output=True, timeout=120)
        except subprocess.SubprocessError:
            left.append(name)
    return left


def run(environment: Path, root: Path, module: str, function: str, *more: str) -> dict[str, Any]:
    """One process of ``probe.py``, without network and without the variables of this one."""
    with tempfile.TemporaryDirectory() as home:
        command = [
            "unshare", "-rn", "env", "-i", f"HOME={home}", "PATH=/usr/bin:/bin", "LANG=C.UTF-8",
            "MPLBACKEND=Agg", "OMP_NUM_THREADS=1", "OPENBLAS_NUM_THREADS=1",
            str(environment / "bin/python"), "-W", "ignore",
            str(Path(__file__).with_name("probe.py")),
            "--root", str(root), "--module", module, "--function", function, *more,
        ]  # fmt: skip
        try:
            done = subprocess.run(
                command, capture_output=True, timeout=SECONDS, check=False, cwd=home
            )
            answer: dict[str, Any] = json.loads(done.stdout)
        except subprocess.TimeoutExpired:
            return {"failed": "too slow"}
        except ValueError:
            return {"failed": "no answer: " + done.stderr.decode("utf-8", "replace")[-200:]}
    return answer


def again(
    environment: Path, root: Path, module: str, function: str, inputs: list[Any], *more: str
) -> dict[str, Any]:
    """The function with inputs that were written down."""
    with tempfile.NamedTemporaryFile("w", suffix=".json") as file:
        json.dump(inputs, file)
        file.flush()
        return run(environment, root, module, function, "--inputs", file.name, *more)


def steady(environment: Path, root: Path, module: str, function: str) -> dict[str, Any]:
    """What the newest version returns: inputs, outputs and which of them count.

    A function that returns something else in a second run, with other dice, is left out.
    """
    first = run(environment, root, module, function, "--invent", str(TRIES), "--seed", str(SEED))
    if "failed" in first:
        return first
    second = again(environment, root, module, function, first["inputs"], "--dice", "1")
    if "failed" in second:
        return second
    pairs = list(zip(first["outputs"], second["outputs"], strict=True))
    if any(numbers(a) and not agree(a, b) for a, b in pairs):
        return {"failed": "does not return the same twice"}
    first["valid"] = [i for i, (a, _) in enumerate(pairs) if numbers(a)]
    return first


def compare(environment: Path, case: dict[str, Any], here: Path) -> dict[str, Any]:
    """Whether a mistake changes the numbers, with the inputs to keep."""
    root, module = module_of(here / "tree", case["today"])
    now = steady(environment, root, module, case["function"])
    if "failed" in now:
        return {"why": now["failed"]}
    if len(now["valid"]) < VALID:
        return {"why": "no numbers for plain numbers"}
    source = str(here / f"{case['number']}.wrong.py")
    wrong = again(
        environment, root, module, case["function"], now["inputs"], "--source", source
    )  # fmt: skip
    if "failed" in wrong:
        return {"why": "with the mistake: " + wrong["failed"]}
    apart = [
        i
        for i in now["valid"]
        if numbers(wrong["outputs"][i]) and not agree(now["outputs"][i], wrong["outputs"][i])
    ]
    if len(apart) < NEEDED:
        return {"why": "the numbers do not change"}
    told = set(apart)
    others = [i for i in now["valid"] if i not in told]
    kept = apart[:KEPT] + others[:KEPT]
    return {
        "module": module,
        "inputs": [now["inputs"][i] for i in kept],
        "outputs": [now["outputs"][i] for i in kept],
        "wrong": [wrong["outputs"][i] for i in kept],
        "apart": min(len(apart), KEPT),
    }


def repository(task: tuple[Path, Path, list[str]]) -> tuple[str, list[dict[str, Any]]]:
    """All cases of one repository."""
    here, environment, missing = task
    data = json.loads((here / "cases.json").read_text())
    out = []
    for case in data["cases"]:
        answer = compare(environment, case, here)
        out.append({"number": case["number"], "function": case["function"], **answer})
    (here / "runnable.json").write_text(json.dumps({"missing": missing, "cases": out}) + "\n")
    return data["repository"], out


def main() -> None:
    """Go through every repository that has a case."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("work", type=Path)
    parser.add_argument("environment", type=Path)
    parser.add_argument("--jobs", type=int, default=2)
    given = parser.parse_args()
    assert shutil.which("unshare"), "needs unshare, to run without network"
    fixed = given.work / "fixed.txt"
    if not fixed.exists():
        frozen = subprocess.run(
            ["uv", "pip", "freeze", "--python", str(given.environment / "bin/python")],
            capture_output=True, check=True,
        )  # fmt: skip
        fixed.write_bytes(frozen.stdout)
    tasks = []
    for file in sorted(given.work.glob("*/cases.json")):
        data = json.loads(file.read_text())
        if data["cases"] and not (file.parent / "runnable.json").exists():
            missing = install(given.environment, declared(file.parent / "tree"), fixed)
            tasks.append((file.parent, given.environment, missing))
            print("installed for", data["repository"], "without", missing, flush=True)
    why: Counter[str] = Counter()
    with multiprocessing.Pool(given.jobs) as pool:
        for name, out in pool.imap_unordered(repository, tasks):
            kept = [case for case in out if "inputs" in case]
            for case in out:
                why["kept" if "inputs" in case else case["why"].split(":")[0]] += 1
            print(name, len(out), "->", len(kept), [c["function"] for c in kept], flush=True)
    print(dict(why))


if __name__ == "__main__":
    main()
