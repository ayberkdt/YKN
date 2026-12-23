"""How often a ``gauss_richardson`` study is right (ADR-0040).

    python benchmarks/extrapolation_coverage.py [--trials 200] [--ratio 2.0] [--orders 1 2]
        [--confidence 0.95] [--bound 0.05] [--meshes 3 4 5 6 8] [--reported finest]

The values are drawn from 18 kinds of data. Sixteen of them have the limit 1, which the study
is not told; the last two have none. For each kind and number of meshes three shares of the
studies are printed: the interval misses the limit, the study is verified, and it is verified
wrongly, because the reported value is off by more than the bound or there is no limit. Where
there is no limit every interval misses. The draws depend on nothing but the arguments.

``gauss_richardson`` studies of an older YKN can be judged with the same data by putting its
``src`` first on ``PYTHONPATH``.
"""

from __future__ import annotations

import argparse
import math
import random
from collections.abc import Callable
from typing import Final

from ykn.evidence.order import check_study

Draw = Callable[[random.Random, list[float]], list[float]]


def _error(term: Callable[[random.Random], Callable[[float], float]], noise: float = 0.0) -> Draw:
    """Values ``1 + term(h)``; the coarsest mesh is between a tenth of a unit and one unit."""

    def draw(rng: random.Random, sizes: list[float]) -> list[float]:
        unit, error = rng.uniform(0.1, 1.0), term(rng)
        return [1.0 + error(unit * h) + rng.gauss(0.0, 1.0) * noise for h in sizes]

    return draw


def _smooth(rng: random.Random) -> Callable[[float], float]:
    order, (a, b, c) = rng.choice((1, 2)), (rng.gauss(0.0, 1.0) for _ in range(3))
    return lambda h: h**order * (a + b * h + c * h * h)


def _even(rng: random.Random) -> Callable[[float], float]:
    a, b = rng.gauss(0.0, 1.0), rng.gauss(0.0, 1.0)
    return lambda h: a * h**2 + b * h**4


def _hidden(rng: random.Random) -> Callable[[float], float]:
    a, b = 0.1 * rng.gauss(0.0, 1.0), rng.gauss(0.0, 1.0)
    return lambda h: a * h + b * h * h


def _power(low: float, high: float) -> Callable[[random.Random], Callable[[float], float]]:
    def term(rng: random.Random) -> Callable[[float], float]:
        a, order = rng.gauss(0.0, 1.0), rng.uniform(low, high)
        return lambda h: a * h**order

    return term


def _scaled(shape: Callable[[float], float]) -> Callable[[random.Random], Callable[[float], float]]:
    def term(rng: random.Random) -> Callable[[float], float]:
        a = rng.gauss(0.0, 1.0)
        return lambda h: a * shape(h)

    return term


def _alternating(rng: random.Random, sizes: list[float]) -> list[float]:
    a = rng.gauss(0.0, 1.0) * rng.uniform(0.1, 1.0)
    return [1.0 + a * h * (-1) ** k for k, h in enumerate(sizes)]


def _rounded(rng: random.Random, sizes: list[float]) -> list[float]:
    return [round(v, 6) for v in _error(_power(2.0, 2.0))(rng, sizes)]


def _logarithm(rng: random.Random, sizes: list[float]) -> list[float]:
    slope = 0.05 * rng.uniform(0.5, 1.5)
    return [1.0 - slope * math.log(h) + rng.gauss(0.0, 1e-3) for h in sizes]


def _growth(rng: random.Random, sizes: list[float]) -> list[float]:
    power = rng.uniform(0.2, 0.6)
    return [1.0 + 0.02 * h**-power for h in sizes]


KINDS: Final[dict[str, Draw]] = {
    "order 1 or 2 and two higher terms": _error(_smooth),
    "orders 2 and 4": _error(_even),
    "order 2 over a small order 1": _error(_hidden),
    "order 1.5": _error(_power(1.5, 1.5)),
    "order 3": _error(_power(3.0, 3.0)),
    "order 6": _error(_power(6.0, 6.0)),
    "an order between 1 and 2": _error(_power(1.0, 2.0)),
    "an order between 0.5 and 0.95": _error(_power(0.5, 0.95)),
    "exp(-1/h)": _error(_scaled(lambda h: math.exp(-1.0 / h))),
    "h^2 cos(6 h)": _error(_scaled(lambda h: h * h * math.cos(6.0 * h))),
    "order 1, alternating sign": _alternating,
    "order 2 and noise 1e-6": _error(_power(2.0, 2.0), 1e-6),
    "order 2 and noise 1e-4": _error(_power(2.0, 2.0), 1e-4),
    "order 2 to six decimals": _rounded,
    "order 1 to 2 and noise 1e-2": _error(_power(1.0, 2.0), 1e-2),
    "noise 0.1 alone": _error(lambda _: lambda _h: 0.0, 0.1),
    "ln(1/h), no limit": _logarithm,
    "h^-0.2 to h^-0.6, no limit": _growth,
}


def shares(kind: str, meshes: int, options: argparse.Namespace) -> tuple[float, float, float]:
    rng = random.Random(f"{kind} {meshes} {options.ratio}")
    sizes = [options.ratio**-k for k in range(meshes)]
    missed = verified = wrong = 0
    for _ in range(options.trials):
        values = KINDS[kind](rng, sizes)
        found = check_study(
            {
                "kind": "gauss_richardson",
                "levels": [{"h": h, "value": v} for h, v in zip(sizes, values, strict=True)],
                "orders": options.orders,
                "confidence": options.confidence,
                "error_bound": options.bound,
                "reported": options.reported,
            }
        )
        said = found["values"]
        endless = kind.endswith("no limit")
        interval = said.get("interval")
        if interval is not None:
            missed += endless or not interval[0] <= 1.0 <= interval[1]
        if found["verdict"] == "verified":
            value = values[-1] if options.reported == "finest" else said["limit"]
            verified += 1
            wrong += endless or abs(value - 1.0) > options.bound
    return missed / options.trials, verified / options.trials, wrong / options.trials


def main() -> None:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("--trials", type=int, default=200)
    parser.add_argument("--ratio", type=float, default=2.0)
    parser.add_argument("--orders", type=float, nargs="+", default=[1.0, 2.0])
    parser.add_argument("--confidence", type=float, default=0.95)
    parser.add_argument("--bound", type=float, default=0.05)
    parser.add_argument("--meshes", type=int, nargs="+", default=[3, 4, 5, 6, 8])
    parser.add_argument("--reported", choices=("finest", "limit"), default="finest")
    options = parser.parse_args()
    head = " | ".join(f"{n} meshes" for n in options.meshes)
    print(f"| missed / verified / wrongly verified | {head} |")
    print("|---" * (1 + len(options.meshes)) + "|")
    for kind in KINDS:
        cells = (shares(kind, n, options) for n in options.meshes)
        row = " | ".join(f"{m:.3f} / {v:.2f} / {w:.3f}" for m, v, w in cells)
        print(f"| {kind} | {row} |", flush=True)


if __name__ == "__main__":
    main()
