"""Call one function of a source tree with given or random numbers and write down what it returns.

    python probe.py --root TREE --module pkg.part --function f --invent 1200 --seed 1 > out.json
    python probe.py --root TREE --module pkg.part --function f --inputs inputs.json \
        [--source OTHER_VERSION.py] > out.json

``--source`` runs the module from another file than the one in the tree. The inputs are plain
numbers, lists and tables of numbers, and the words with which the function itself compares an
argument. Half of the inputs repeat the kinds of arguments for which the function has returned
numbers before. The script knows nothing of formulas or of YKN; what it writes is what the function
returned.
"""

from __future__ import annotations

import argparse
import ast
import contextlib
import importlib
import importlib.machinery
import inspect
import io
import json
import math
import os
import random
import signal
import sys
import textwrap
import time
from pathlib import Path
from typing import Any, Final

from outcome import numbers

SECONDS: Final = 2.0
#: For all the calls with invented arguments together.
TOGETHER: Final = 60.0
LARGEST: Final = 400
SCALARS: Final = ("few", "share", "many", "whole", "signed")
KINDS: Final = (*SCALARS, "list", "rising", "vector", "table")


class Slow(BaseException):
    """A call took longer than :data:`SECONDS`."""


def _ring(*_: object) -> None:
    raise Slow


def load(root: Path, module: str, source: Path | None) -> Any:
    """Import a module of the tree, its text taken from ``source`` when that is given."""
    sys.dont_write_bytecode = True
    sys.path[:] = [str(root), *(p for p in sys.path if Path(p) != Path(__file__).parent)]
    if source is not None:
        text = source.read_text(encoding="utf-8")

        class Loader(importlib.machinery.SourceFileLoader):
            def get_code(self, fullname: str) -> Any:
                return compile(text, self.path, "exec", dont_inherit=True)

        class Finder(importlib.machinery.PathFinder):
            @classmethod
            def find_spec(cls, fullname: str, path: Any = None, target: Any = None) -> Any:
                if fullname != module:
                    return None
                spec = importlib.machinery.PathFinder.find_spec(fullname, path, target)
                if spec is not None and spec.origin is not None:
                    spec.loader = Loader(fullname, spec.origin)
                return spec

        sys.meta_path.insert(0, Finder)
    return importlib.import_module(module)


def compared(function: Any) -> tuple[dict[str, list[str]], dict[str, list[float]]]:
    """The strings and the numbers with which the code compares each argument."""
    texts: dict[str, list[str]] = {}
    borders: dict[str, list[float]] = {}
    with contextlib.suppress(OSError, SyntaxError, TypeError, IndentationError):
        tree = ast.parse(textwrap.dedent(inspect.getsource(inspect.unwrap(function))))
        for node in ast.walk(tree):
            if not isinstance(node, ast.Compare):
                continue
            parts = [part for side in [node.left, *node.comparators] for part in ast.walk(side)]
            found = [part.value for part in parts if isinstance(part, ast.Constant)]
            for name in {part.id for part in parts if isinstance(part, ast.Name)}:
                texts.setdefault(name, []).extend(v for v in found if isinstance(v, str))
                borders.setdefault(name, []).extend(
                    float(v) for v in found if type(v) in (int, float) and abs(v) < 1e12
                )
    return (
        {name: sorted(set(items)) for name, items in texts.items() if items},
        {name: sorted(set(items)) for name, items in borders.items() if items},
    )


def _between(borders: list[float], rng: random.Random) -> float:
    """A number between two borders of the code, or beyond the first or the last one."""
    width = (borders[-1] - borders[0]) or abs(borders[0]) or 1.0
    ends = [borders[0] - width / 2, *borders, borders[-1] + width / 2]
    at = rng.randrange(len(ends) - 1)
    return round(rng.uniform(ends[at], ends[at + 1]), 6)


def _number(kind: str, rng: random.Random) -> float | int:
    if kind == "share":
        return round(rng.uniform(0.02, 0.98), 6)
    if kind == "many":
        return round(10 ** rng.uniform(0, 4), 4)
    if kind == "whole":
        return rng.randint(1, 6)
    if kind == "signed":
        return round(rng.gauss(0, 3), 6)
    return round(10 ** rng.uniform(-1.3, 1.3), 6)


def _argument(kind: str, rng: random.Random) -> Any:
    if kind in {"list", "rising"}:
        items = [_number("few", rng) for _ in range(6)]
        return {"array": sorted(items) if kind == "rising" else items}
    if kind == "vector":
        return {"array": [_number("signed", rng) for _ in range(3)]}
    if kind == "table":
        return {"array": [[_number("signed", rng) for _ in range(3)] for _ in range(3)]}
    return _number(kind, rng)


def _given(
    function: Any,
    kinds: dict[str, str],
    code: tuple[dict[str, list[str]], dict[str, list[float]]],
    rng: random.Random,
) -> dict[str, Any]:
    """Arguments of these kinds; what has a default is left out half of the time."""
    given: dict[str, Any] = {}
    texts, borders = code
    empty = inspect.Parameter.empty
    for name, parameter in inspect.signature(function).parameters.items():
        default = parameter.default
        if name not in kinds or (default is not empty and rng.random() < 0.5):
            continue
        if texts.get(name):
            given[name] = {"text": rng.choice(texts[name])}
        elif isinstance(default, bool):
            given[name] = not default
        elif borders.get(name) and kinds[name] in SCALARS and rng.random() < 0.5:
            given[name] = _between(borders[name], rng)
        elif isinstance(default, int):
            given[name] = max(0, default + rng.randint(-2, 3))
        elif isinstance(default, float):
            given[name] = default * rng.uniform(0.5, 2) if default else _number("share", rng)
        elif default is None or default is empty:
            given[name] = _argument(kinds[name], rng)
    return given


def invent(function: Any, tries: int, seed: int) -> tuple[list[dict[str, Any]], list[Any]]:
    """Random arguments and what the function returned for them."""
    rng = random.Random(seed)
    code = compared(function)
    names = [
        name
        for name, parameter in inspect.signature(function).parameters.items()
        if parameter.kind not in {parameter.VAR_POSITIONAL, parameter.VAR_KEYWORD}
    ]
    good: list[dict[str, str]] = []
    inputs, outputs = [], []
    end = time.monotonic() + TOGETHER
    for number in range(tries):
        if time.monotonic() > end:
            break
        if good and rng.random() < 0.5:
            kinds = rng.choice(good)
        elif number % 2:
            kinds = {name: rng.choice(KINDS) for name in names}
        else:
            kinds = dict.fromkeys(names, KINDS[number // 2 % len(KINDS)])
        given = _given(function, kinds, code, rng)
        inputs.append(given)
        outputs.append(call(function, given))
        if numbers(outputs[-1]):
            good.append(kinds)
    return inputs, outputs


def _made(value: Any) -> Any:
    import numpy as np

    if isinstance(value, dict):
        return value["text"] if "text" in value else np.array(value["array"], dtype=float)
    return value


def plain(value: Any, depth: int = 0) -> Any:
    """What was returned as numbers, lists and names, or a TypeError."""
    import numpy as np

    if value is None or isinstance(value, bool | str):
        return value
    if isinstance(value, int):
        return value if abs(value) < 10**300 else "large"
    if isinstance(value, float):
        return value if math.isfinite(value) else repr(value)
    if isinstance(value, complex):
        return {"re": plain(value.real), "im": plain(value.imag)}
    if isinstance(value, np.generic):
        return plain(value.item(), depth)
    if hasattr(value, "to_numpy") and callable(value.to_numpy):
        value = value.to_numpy()
    if isinstance(value, np.ndarray):
        if value.size > LARGEST or value.dtype == object:
            raise TypeError("large or not numbers")
        return [plain(v, depth + 1) for v in value.tolist()] if value.ndim else plain(value.item())
    if isinstance(value, dict) and depth < 4:
        return {str(k): plain(v, depth + 1) for k, v in value.items()}
    if isinstance(value, list | tuple) and depth < 4 and len(value) <= LARGEST:
        return [plain(v, depth + 1) for v in value]
    raise TypeError(type(value).__name__)


def call(function: Any, given: dict[str, Any], dice: int = 0) -> Any:
    """What the function returns for the arguments, or ``{"raised": NAME}``."""
    import numpy as np

    random.seed(dice)
    np.random.seed(dice)
    signal.setitimer(signal.ITIMER_REAL, SECONDS)
    try:
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            return plain(function(**{name: _made(value) for name, value in given.items()}))
    except Slow:
        return {"raised": "Slow"}
    except (Exception, SystemExit) as error:
        return {"raised": type(error).__name__}
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)


def main() -> None:
    """Load the function, call it, write inputs and outputs."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--module", required=True)
    parser.add_argument("--function", required=True)
    parser.add_argument("--source", type=Path)
    parser.add_argument("--inputs", type=Path)
    parser.add_argument("--invent", type=int, default=0)
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--dice", type=int, default=0, help="seed of the function's own chance")
    given = parser.parse_args()
    os.environ["NUMBA_DISABLE_JIT"] = "1"
    signal.signal(signal.SIGALRM, _ring)
    out: dict[str, Any]
    real = sys.stdout
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            import numpy as np

            np.seterr(all="ignore")
            function = getattr(load(given.root, given.module, given.source), given.function)
        if given.inputs:
            inputs = json.loads(given.inputs.read_text())
            outputs = [call(function, one, given.dice) for one in inputs]
            out = {"inputs": inputs, "outputs": outputs}
        else:
            made = invent(function, given.invent, given.seed)
            out = {"inputs": made[0], "outputs": made[1]}
    except (Exception, SystemExit) as error:
        out = {"failed": f"{type(error).__name__}: {error}"[:300]}
    json.dump(out, real)
    real.write("\n")
    real.flush()
    os._exit(0)


if __name__ == "__main__":
    main()
