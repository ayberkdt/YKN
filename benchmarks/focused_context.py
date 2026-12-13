"""Route public operation and facet fields to the workspace research API."""

from __future__ import annotations

import json
import sys
from pathlib import Path

from ykn_workspace import Workspace


def main(snapshot: Path, store: Path, operation: str, facets: str, budget: int) -> None:
    db = Workspace.open(store, "uncertis")
    methods = json.loads((snapshot / "science/ykn/contracts.json").read_text(encoding="utf-8-sig"))
    lookup = db.lookup(sorted(methods))
    keys = [
        r["record"]["id"]
        for r in lookup["items"]
        if r["record"]["meta"]["contract"]["operation"] == operation
    ]
    registry = {}
    if "equations" in facets.split():
        registry = json.loads(
            (snapshot / ".science/uncertis-pilot/equations.json").read_text(encoding="utf-8-sig")
        )
    pack = db.research(
        keys,
        facets=facets.split(),
        registry=registry,
        as_of_seq=lookup["snapshot"],
        max_tokens=budget,
    )
    if pack["omitted"]:
        raise ValueError("incomplete comparison")
    if pack.get("degraded"):
        print("degraded fields: " + ", ".join(pack["degraded"]), file=sys.stderr)
    print(pack["prompt"])


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3], sys.argv[4], int(sys.argv[5]))
