"""Runner steps of the blind study (research/05_blind_experiment_protocol.md).

The protocol fixes four things before and around the runs that this module makes mechanical:

* ``seal``: the SHA-256 of the question and key files, published before any run;
* ``schedule``: the order of runs from a seed written down before the study: per repeat a
  shuffled question order, per question a shuffled arm order;
* ``blind``: the grader's packet, answers under random item ids with no arm or repeat, and a
  separate mapping the grader never sees; answers that name YKN are counted, since they
  would show the arm;
* ``unblind``: the grader's notes joined back through the mapping into the rows
  ``blind_analysis.analyse`` reads. A missing, unknown or doubled item is an error.

It reads question identifiers, answers and grades; it never writes or reads a question's
text or a key's content (SSS-AGT-004: the runner does not see the keys).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import random
import re
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

Doc = dict[str, Any]
#: A word that shows the YKN arm to a grader who reads the answer.
_LEAK = re.compile(r"\bykn\b", re.IGNORECASE)


def seal(paths: Sequence[Path]) -> dict[str, str]:
    """``sha256:`` of each file's bytes, by path as given."""
    return {str(p): "sha256:" + hashlib.sha256(p.read_bytes()).hexdigest() for p in paths}


def schedule(
    questions: Sequence[str], arms: Sequence[str], *, repeats: int, seed: int
) -> list[Doc]:
    """Every (question, repeat, arm) once, in a seeded order; ``run`` numbers from 1."""
    if len(set(questions)) != len(questions):
        raise ValueError("question ids repeat")
    if len(set(arms)) != len(arms) or len(arms) < 2:
        raise ValueError("need two or more distinct arms")
    if repeats < 1:
        raise ValueError("need at least one repeat")
    rng = random.Random(seed)
    runs: list[Doc] = []
    for repeat in range(1, repeats + 1):
        order = list(questions)
        rng.shuffle(order)
        for question in order:
            pair = list(arms)
            rng.shuffle(pair)
            for arm in pair:
                runs.append(
                    {"run": len(runs) + 1, "question": question, "repeat": repeat, "arm": arm}
                )
    return runs


def blind(answers: Sequence[Mapping[str, Any]], *, seed: int) -> tuple[list[Doc], list[Doc], Doc]:
    """(packet for the grader, mapping kept from the grader, checks).

    ``answers`` holds ``question``, ``arm``, ``repeat`` and ``answer`` (text) per run.
    """
    seen: set[tuple[str, str, int]] = set()
    for row in answers:
        key = (str(row["question"]), str(row["arm"]), int(row["repeat"]))
        if key in seen:
            raise ValueError(f"answer repeats: {key}")
        seen.add(key)
    order = list(answers)
    random.Random(seed).shuffle(order)
    width = max(4, len(str(len(order))))
    packet: list[Doc] = []
    mapping: list[Doc] = []
    leaks: list[str] = []
    for number, row in enumerate(order, start=1):
        item = f"A-{number:0{width}d}"
        text = str(row["answer"])
        packet.append({"item": item, "question": str(row["question"]), "answer": text})
        mapping.append(
            {
                "item": item,
                "question": str(row["question"]),
                "arm": str(row["arm"]),
                "repeat": int(row["repeat"]),
            }
        )
        if _LEAK.search(text):
            leaks.append(item)
    checks = {"items": len(packet), "answers_naming_ykn": leaks}
    return packet, mapping, checks


def unblind(mapping: Sequence[Mapping[str, Any]], grades: Sequence[Mapping[str, Any]]) -> list[Doc]:
    """Rows for ``blind_analysis.analyse``: question, arm, repeat, correct, overclaim."""
    by_item = {str(m["item"]): m for m in mapping}
    graded: dict[str, Mapping[str, Any]] = {}
    for grade in grades:
        item = str(grade["item"])
        if item not in by_item:
            raise ValueError(f"graded item not in the mapping: {item}")
        if item in graded:
            raise ValueError(f"item graded twice: {item}")
        for field in ("correct", "overclaim"):
            if type(grade.get(field)) is not int or grade[field] not in (0, 1):
                raise ValueError(f"{field} of {item} is not 0 or 1")
        graded[item] = grade
    missing = sorted(set(by_item) - set(graded))
    if missing:
        raise ValueError(f"{len(missing)} item(s) not graded, first {missing[0]}")
    rows = []
    for item, entry in by_item.items():
        grade = graded[item]
        rows.append(
            {
                "question": entry["question"],
                "arm": entry["arm"],
                "repeat": entry["repeat"],
                "correct": grade["correct"],
                "overclaim": grade["overclaim"],
            }
        )
    return rows


def _load(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def _dump(path: Path, value: Any) -> None:
    path.write_text(json.dumps(value, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    actions = parser.add_subparsers(dest="action", required=True)
    sealing = actions.add_parser("seal", help="SHA-256 of question and key files")
    sealing.add_argument("files", nargs="+", type=Path)
    order = actions.add_parser("schedule", help="seeded run order from a list of question ids")
    order.add_argument("questions", type=Path, help="JSON list of question ids")
    order.add_argument("--arms", nargs=2, required=True)
    order.add_argument("--repeats", type=int, required=True)
    order.add_argument("--seed", type=int, required=True)
    hide = actions.add_parser("blind", help="grader packet and mapping from an answers file")
    hide.add_argument("answers", type=Path)
    hide.add_argument("--seed", type=int, required=True)
    hide.add_argument("--packet", type=Path, required=True)
    hide.add_argument("--mapping", type=Path, required=True)
    join = actions.add_parser("unblind", help="rows for blind_analysis.py analyse")
    join.add_argument("mapping", type=Path)
    join.add_argument("grades", type=Path)
    args = parser.parse_args()
    if args.action == "seal":
        print(json.dumps(seal(args.files), indent=2))
    elif args.action == "schedule":
        runs = schedule(_load(args.questions), args.arms, repeats=args.repeats, seed=args.seed)
        print(json.dumps(runs, indent=2))
    elif args.action == "blind":
        packet, mapping, checks = blind(_load(args.answers), seed=args.seed)
        _dump(args.packet, packet)
        _dump(args.mapping, mapping)
        print(json.dumps(checks, indent=2))
    else:
        print(json.dumps(unblind(_load(args.mapping), _load(args.grades)), indent=2))


if __name__ == "__main__":
    main()
