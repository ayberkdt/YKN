"""The packages in which mistakes are looked for: the most starred ones of fixed GitHub topics.

    python frame.py --output frame.json

Nobody chooses a package. For each topic GitHub is asked for the Python repositories with the most
stars; the first of them are taken. Repositories that were used while YKN was made are left out, and
so are very large ones and ones that hardly anybody uses.
"""

from __future__ import annotations

import argparse
import json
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


def ask(topic: str) -> list[dict[str, Any]]:
    """The most starred Python repositories of a topic."""
    query = f"search/repositories?q=topic:{topic}+language:python&sort=stars&order=desc"
    for _ in range(5):
        done = subprocess.run(
            ["gh", "api", f"{query}&per_page={PER_TOPIC}"], capture_output=True, check=False
        )
        if done.returncode == 0:
            items: list[dict[str, Any]] = json.loads(done.stdout)["items"]
            return items
        time.sleep(30)
    raise RuntimeError(done.stderr.decode())


def main() -> None:
    """Ask GitHub and write the list."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    output = parser.parse_args().output
    found: dict[str, dict[str, Any]] = {}
    left: dict[str, str] = {}
    for topic in TOPICS:
        for item in ask(topic):
            name = item["full_name"]
            if name in found:
                found[name]["topics"].append(topic)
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
    output.write_text(
        json.dumps(
            {
                "asked": datetime.now(UTC).isoformat(timespec="seconds"),
                "topics": TOPICS,
                "repositories": sorted(found.values(), key=lambda r: str(r["repository"]).lower()),
                "left_out": dict(sorted(left.items())),
            },
            indent=1,
        )
        + "\n"
    )
    print(len(found), "repositories,", len(left), "left out")


if __name__ == "__main__":
    main()
