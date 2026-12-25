"""The published systems of AI-Noether, decided and taken apart by ``ykn.theory`` (ADR-0045, 0047).

    git clone https://github.com/IBM/AI-Noether      # MIT licence; the files stay outside
    python benchmarks/theory_noether.py AI-Noether [--systems kepler light] [--offers 40]

AI-Noether (K. Srivastava and others, arXiv:2509.23004) gives twelve systems of axioms from
physics with fourteen target equations. For each target this script asks whether it follows, which
axioms it needs, and whether the answer is complete. Then it takes out one needed axiom at a time
and looks for what is missing. An offer is counted as

- ``exact``       the axiom that was taken out is among the offers;
- ``equivalent``  one of the offers and the axiom give each other, together with the other axioms;
- ``other``       there are offers, each of which closes the gap, but none is as good as the axiom;
- ``none``        nothing was offered.

The files say nothing about signs. Here every quantity is positive but those in :data:`FREE`,
which physics does not make so. The counts depend on nothing but the arguments.
"""

from __future__ import annotations

import argparse
import re
import sys
import time
from collections import Counter
from dataclasses import replace
from pathlib import Path
from typing import Final

from ykn.theory.document import Theory, loads
from ykn.theory.laws import Gap, equation, missing
from ykn.theory.needs import Decider, frontier
from ykn.theory.search import derive

#: Quantities that can be negative or 0.
FREE: Final = {
    "escape_velocity": ("Eki", "Ekf", "Ugi", "Ugf"),
    "hagen": ("c0", "c2", "dp", "delP"),
    "compton": ("coss",),
}


def theory_of(folder: Path) -> Theory:
    """A system as a theory: ``a1``, ``a2``, ... are its axioms and ``q1``, ... its targets."""
    text = (folder / "system.txt").read_text(encoding="utf-8")
    found = re.fullmatch(
        r"Variables:\s*\[(?P<names>.*?)\]\s*Equations:(?P<axioms>.*?)Measured Variables:.*?"
        r"Target Polynomial:(?P<targets>.*)",
        text.strip(),
        re.S,
    )
    if found is None:
        raise SystemExit(f"{folder.name}: system.txt is not written as expected")
    lines = ['schema = "ykn-theory/1"', f'title = "{folder.name}"', "[quantities]"]
    for name in re.findall(r'"(\w+)"', found["names"]):
        sign = "any" if name in FREE.get(folder.name, ()) else "positive"
        lines.append(f'{name} = {{ sign = "{sign}" }}')
    for i, axiom in enumerate(filter(str.strip, found["axioms"].splitlines()), 1):
        lines += [f"[assumptions.a{i}]", f'says = "{axiom.strip()} = 0"', 'basis = "law"']
    for i, target in enumerate(filter(str.strip, found["targets"].splitlines()), 1):
        lines += [f"[results.q{i}]", f'says = "{target.strip()} = 0"']
    return loads("\n".join(lines), folder.name)


def without(theory: Theory, axiom: str) -> Theory:
    kept = {n: a for n, a in theory.assumptions.items() if n != axiom}
    return replace(theory, assumptions=kept)


def judged(theory: Theory, axiom: str, gaps: tuple[Gap, ...]) -> str:
    """How good the offers are for an axiom that was taken out."""
    lost = theory.assumptions[axiom].formula
    offers = [gap.says for gap in gaps if gap.kind == "equation"]
    if equation(lost.zero) in offers:
        return "exact"
    others = [n for n in theory.assumptions if n != axiom]
    for says in offers:
        wider = theory.plus("offer", says)
        gives = derive(wider, [*others, "offer"], lost, 400_000)
        if gives and derive(theory, theory.in_force(), wider.assumptions["offer"].formula, 400_000):
            return "equivalent"
    return "other" if gaps else "none"


def main() -> None:
    parser = argparse.ArgumentParser(description=(__doc__ or "").partition("\n")[0])
    parser.add_argument("clone", type=Path, help="a clone of AI-Noether")
    parser.add_argument("--systems", nargs="*", default=[], metavar="NAME")
    parser.add_argument("--offers", type=int, default=40, help="most equations that are offered")
    parser.add_argument("--only-needs", action="store_true", help="do not look for lost axioms")
    args = parser.parse_args()
    folders = sorted(p.parent for p in args.clone.glob("systems_and_phenomena/*/system.txt"))
    folders = [f for f in folders if not args.systems or f.name in args.systems]
    if not folders:
        raise SystemExit("no systems_and_phenomena/*/system.txt there")
    counts, start = Counter[str](), time.perf_counter()
    for folder in folders:
        theory = theory_of(folder)
        clash = derive(theory, theory.in_force(), None).verdict
        together = {"fails": "numbers satisfy them all", "derived": "they contradict each other"}
        says = together.get(clash, "whether they contradict each other is open")
        print(f"{folder.name}: {len(theory.assumptions)} axioms, {says}")
        for result in theory.results.values():
            began = time.perf_counter()
            found = frontier(Decider(theory, result), theory.in_force())
            took = time.perf_counter() - began
            idle = [n for n in found.among if found.role(n) == "not needed"]
            shown = [n for n, answer in found.without.items() if answer.verdict == "fails"]
            print(
                f"  {result.name}: {found.whole.verdict}, {len(found.ways)} way(s), "
                f"{'complete' if found.complete else 'NOT complete'}, needs "
                f"{len(found.without)} ({len(shown)} shown by numbers), not needed: "
                f"{', '.join(idle) or '-'}  [{took:.2f} s]"
            )
            for axiom in found.without if not args.only_needs else ():
                began = time.perf_counter()
                less = without(theory, axiom)
                gaps = missing(less, less.in_force(), result.formula, args.offers)
                verdict = judged(theory, axiom, gaps)
                counts[verdict] += 1
                took = time.perf_counter() - began
                print(f"    without {axiom}: {verdict} among {len(gaps)}  [{took:.1f} s]")
                sys.stdout.flush()
    if counts:
        said = ", ".join(f"{counts[k]} {k}" for k in ("exact", "equivalent", "other", "none"))
        print(f"{sum(counts.values())} axioms taken out one at a time: {said}")
    print(f"{time.perf_counter() - start:.0f} s")


if __name__ == "__main__":
    main()
