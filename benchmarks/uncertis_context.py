"""Read a frozen public Uncertis question route using one installed YKN wheel.

The parent sets PYTHONPATH to exactly one version. No grading inputs are used.
"""

from __future__ import annotations

import ast
import json
import re
import sys
from pathlib import Path
from typing import Any

from ykn_workspace import Workspace


def context(root: Path, db: Workspace, operation: str, facets: str) -> list[dict[str, Any]]:
    methods = json.loads((root / "science/ykn/contracts.json").read_text(encoding="utf-8-sig"))
    records = db.lookup(sorted(methods))["items"]
    equations = json.loads(
        (root / ".science/uncertis-pilot/equations.json").read_text(encoding="utf-8-sig")
    )
    result = []
    for row in records:
        record = row["record"]
        spec = record["meta"]["contract"]
        if spec["operation"] != operation:
            continue
        key = record["id"]
        path = (root / record["locator"].rsplit(":", 1)[0]).resolve()
        if not path.is_relative_to(root.resolve()):
            raise ValueError("source outside snapshot")
        tree = ast.parse(path.read_text(encoding="utf-8-sig"))
        symbol = spec["implementations"][0]["symbol"].split(".")[-1]
        function = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == symbol)
        docs = ast.get_docstring(function) or ""
        item: dict[str, Any] = dict(
            method=key,
            exports=record["meta"]["exports"],
            source=record["locator"],
            signature=ast.unparse(function.args),
            docstring=docs,
            summary=spec["summary"],
            limitations=spec["limitations"],
        )
        if "conditions" in facets:
            for field in ("conditions", "x_controls", "capabilities", "inputs", "outputs"):
                item[field] = spec.get(field)
        if "equations" in facets:
            declarations = [ast.unparse(dec) for dec in function.decorator_list]
            item["decorators"] = declarations
            ids = set(re.findall(r"\bEQ-[A-Z0-9-]+", docs + " " + " ".join(declarations)))
            item["registry"] = {k: equations.get(k) for k in sorted(ids)}
        if "notes" in facets:
            notes: dict[str, Any] = {}
            pending = list(spec.get("x_notes", []))
            while pending:
                pin = pending.pop()
                if pin in notes:
                    continue
                note = db.lookup(["note:" + pin])["items"][0]["record"]
                notes[pin] = note["meta"]
                pending.extend(
                    edge["target"][5:]
                    for edge in note["links"]
                    if edge["target"].startswith("note:")
                )
            item["notes"] = notes
        if "evidence" in facets:
            item["claims"] = []
            item["research"] = spec.get("x_research")
            for claim in spec["required_claims"]:
                report = db.explain(claim["claim_id"], policy="development")
                evidence = []
                for ev in report["evidence"]:
                    meta = db.lookup([ev["id"]])["items"][0]["record"]["meta"]
                    evidence.append(
                        {
                            **ev,
                            **{k: meta.get(k) for k in ("scope", "oracle", "trust", "limitations")},
                        }
                    )
                item["claims"].append(
                    dict(
                        claim=claim,
                        scope=report["record"]["meta"]["scope"],
                        development=report["decision"],
                        evidence=evidence,
                    )
                )
        if hasattr(db, "discover"):
            candidates = db.discover(key)
            if candidates["items"]:
                item["unreviewed_relationships"] = candidates["items"]
        result.append(item)
    if not result:
        raise ValueError("unresolved route")
    return result


if __name__ == "__main__":
    snapshot, store, op, fields = sys.argv[1:]
    data = context(Path(snapshot), Workspace.open(store, "uncertis"), op, fields)
    print(json.dumps(data, ensure_ascii=True, sort_keys=True, separators=(",", ":")))
