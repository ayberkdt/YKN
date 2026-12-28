"""The packages in which mistakes are looked for: the most starred ones of fixed GitHub topics.

    python frame.py --output frame.json
    python frame.py --page 2 --without frame.json --draw 200 --seed 1 --output second.json

Nobody chooses a package. For each topic GitHub is asked for the Python repositories with the most
stars; the first of them are taken, or with ``--page 2`` those that come after them. Repositories
that were used while YKN was made are left out, and so are very large ones and ones that hardly
anybody uses. ``--without`` leaves out everything that an earlier list names, and ``--draw`` keeps
a random part of the rest.
"""

from __future__ import annotations

import argparse
import json
import random
import subprocess
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Final

TOPICS: Final = (
    "physics", "astronomy", "astrophysics", "astrodynamics", "orbital-mechanics", "aerospace",
    "aerodynamics", "geodesy", "geophysics", "geoscience", "seismology", "meteorology",
    "atmospheric-science", "climate", "hydrology", "oceanography", "thermodynamics",
    "fluid-dynamics", "fluid-mechanics", "heat-transfer", "chemistry", "chemical-engineering",
    "materials-science", "mechanical-engineering", "civil-engineering", "structural-engineering",
    "electrical-engineering", "power-systems", "photovoltaic", "solar-energy", "wind-energy",
    "renewable-energy", "acoustics", "optics", "photonics", "plasma-physics", "nuclear",
    "quantum-mechanics", "statistics", "epidemiology", "pharmacology", "ecology", "agriculture",
    "quantitative-finance", "signal-processing", "control-systems", "robotics", "navigation",
    "batteries", "spectroscopy",
)  # fmt: skip
PER_TOPIC: Final = 15
STARS: Final = 50
KILOBYTES: Final = 300_000
#: What YKN was tried on or compared with while it was made, and forks or parents of it.
USED: Final = frozenset(
    name.lower()
    for name in (
        "CalebBell/fluids", "CalebBell/ht", "CalebBell/chemicals", "CalebBell/thermo",
        "poliastro/poliastro", "pleiszenburg/hapsira", "skyfielders/python-skyfield",
        "rlabbe/filterpy", "rlabbe/Kalman-and-Bayesian-Filters-in-Python", "numpy/numpy",
        "scipy/scipy", "sympy/sympy", "mpmath/mpmath", "lebigot/uncertainties",
        "ayberkdt/uncertis", "ayberkdt/YKN",
    )
)  # fmt: skip


def ask(topic: str, page: int = 1) -> list[dict[str, Any]]:
    """The most starred Python repositories of a topic, or those on a later page."""
    query = f"search/repositories?q=topic:{topic}+language:python&sort=stars&order=desc"
    for _ in range(5):
        done = subprocess.run(
            ["gh", "api", f"{query}&per_page={PER_TOPIC}&page={page}"],
            capture_output=True, check=False,
        )  # fmt: skip
        if done.returncode == 0:
            items: list[dict[str, Any]] = json.loads(done.stdout)["items"]
            return items
        time.sleep(30)
    raise RuntimeError(done.stderr.decode())


def named(file: Path) -> list[str]:
    """Every repository that a list names, those included that it left out."""
    earlier = json.loads(file.read_text())
    return [r["repository"] for r in earlier["repositories"]] + list(earlier["left_out"])


def main() -> None:
    """Ask GitHub and write the list."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--page", type=int, default=1)
    parser.add_argument("--without", type=Path, action="append", default=[])
    parser.add_argument("--draw", type=int)
    parser.add_argument("--seed", type=int, default=0)
    given = parser.parse_args()
    earlier = {name.lower() for file in given.without for name in named(file)}
    found: dict[str, dict[str, Any]] = {}
    left: dict[str, str] = {}
    for topic in TOPICS:
        for item in ask(topic, given.page):
            name = item["full_name"]
            if name in found:
                found[name]["topics"].append(topic)
            elif name.lower() in earlier:
                left[name] = "in an earlier list"
            elif name.lower() in USED:
                left[name] = "used while YKN was made"
            elif item["size"] > KILOBYTES:
                left[name] = "larger than 300 MB"
            elif item["stargazers_count"] < STARS:
                left[name] = "fewer than 50 stars"
            else:
                found[name] = {
                    "repository": name,
                    "stars": item["stargazers_count"],
                    "kilobytes": item["size"],
                    "branch": item["default_branch"],
                    "topics": [topic],
                }
        time.sleep(2.2)  # thirty questions a minute are allowed
    some = sorted(found.values(), key=lambda r: str(r["repository"]).lower())
    if given.draw is not None and given.draw < len(some):
        kept = random.Random(given.seed).sample(some, given.draw)
        left |= {r["repository"]: "not drawn" for r in some if r not in kept}
        some = [r for r in some if r in kept]
    given.output.write_text(
        json.dumps(
            {
                "asked": datetime.now(UTC).isoformat(timespec="seconds"),
                "topics": TOPICS,
                "repositories": some,
                "left_out": dict(sorted(left.items())),
            },
            indent=1,
        )
        + "\n"
    )
    print(len(found), "repositories,", len(some), "taken,", len(left), "left out")


if __name__ == "__main__":
    main()
