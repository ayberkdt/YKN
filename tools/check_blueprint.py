"""Self-consistency gate of the blueprint. Stdlib only.

    python tools/check_blueprint.py

Checks: relative links resolve; every Markdown file is listed in README;
rule IDs in the index and in the standards match one-to-one; fenced JSON
blocks parse; enum values agree between the data model, the schemas and the
package. Exit code 0 means no defect was found by these checks only. Note files under ``examples/`` are data, not blueprint documents.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LINK = re.compile(r"\[[^\]]*\]\(([^)\s]+)\)")
RULE = re.compile(r"SSS-[A-Z]{3}-[0-9]{3}")
FENCE = re.compile(r"^```(\w*)\n(.*?)^```", re.DOTALL | re.MULTILINE)


def markdown_files() -> list[Path]:
    """Blueprint documents; dot-directories (.git, .github, tool caches) and examples/ are not."""
    return sorted(
        p
        for p in ROOT.rglob("*.md")
        if not any(part.startswith(".") for part in p.relative_to(ROOT).parts)
        and p.relative_to(ROOT).parts[0] != "examples"
    )


def check_links(defects: list[str]) -> None:
    for path in markdown_files():
        text = FENCE.sub("", path.read_text(encoding="utf-8"))
        for target in LINK.findall(text):
            if re.match(r"^[a-z][a-z0-9+.-]*:", target) or target.startswith("#"):
                continue
            resolved = (path.parent / target.split("#")[0]).resolve()
            if not resolved.exists():
                defects.append(f"{path.relative_to(ROOT)}: broken link {target}")


def check_readme_index(defects: list[str]) -> None:
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    for path in markdown_files():
        rel = path.relative_to(ROOT).as_posix()
        if rel != "README.md" and f"({rel})" not in readme:
            defects.append(f"README.md: {rel} is not listed")


def check_rules(defects: list[str]) -> None:
    index = (ROOT / "standards" / "00_rule_index.md").read_text(encoding="utf-8")
    listed = re.findall(r"^\| `(SSS-[A-Z]{3}-[0-9]{3})` \|", index, re.MULTILINE)
    for rule in sorted({r for r in listed if listed.count(r) > 1}):
        defects.append(f"rule index: {rule} listed more than once")
    defined: dict[str, str] = {}
    for path in markdown_files():
        for rule in re.findall(
            r"^#{2,3} (SSS-[A-Z]{3}-[0-9]{3})\b", path.read_text(encoding="utf-8"), re.MULTILINE
        ):
            rel = path.relative_to(ROOT).as_posix()
            if rule in defined:
                defects.append(f"{rule} defined in both {defined[rule]} and {rel}")
            defined[rule] = rel
    for rule in sorted(set(listed) - set(defined)):
        defects.append(f"{rule} is indexed but never defined")
    for rule in sorted(set(defined) - set(listed)):
        defects.append(f"{rule} is defined in {defined[rule]} but not indexed")
    for path in markdown_files():
        for rule in set(RULE.findall(path.read_text(encoding="utf-8"))) - set(listed):
            defects.append(f"{path.relative_to(ROOT)}: unknown rule {rule}")


def check_json_blocks(defects: list[str]) -> None:
    for path in markdown_files():
        for lang, body in FENCE.findall(path.read_text(encoding="utf-8")):
            if lang == "json":
                try:
                    json.loads(body)
                except json.JSONDecodeError as exc:
                    defects.append(f"{path.relative_to(ROOT)}: JSON block does not parse ({exc})")
    for path in sorted(ROOT.glob("schemas/**/*.json")):
        try:
            json.loads(path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, UnicodeDecodeError) as exc:
            defects.append(f"{path.relative_to(ROOT)}: {exc}")


def _schema_enums() -> dict[str, list[str]]:
    def load(name: str) -> dict:  # type: ignore[type-arg]
        return json.loads((ROOT / "schemas" / name).read_text(encoding="utf-8"))

    method, evidence = load("method.schema.json"), load("evidence.schema.json")
    reference, find = load("reference.schema.json"), load("find_response.schema.json")
    citation = method["properties"]["citations"]["items"]["properties"]
    match = find["properties"]["matches"]["items"]["properties"]
    return {
        "review": citation["review"]["enum"],
        "reviewer_independence": citation["reviewer_independence"]["enum"],
        "relation": citation["relation"]["enum"],
        "condition_kind": method["properties"]["conditions"]["items"]["properties"]["kind"]["enum"],
        "lifecycle": method["properties"]["lifecycle"]["enum"],
        "evidence_kind": evidence["$defs"]["evidence_kind"]["enum"],
        "outcome": evidence["properties"]["outcome"]["enum"],
        "trust": evidence["properties"]["trust"]["enum"],
        "bibliographic_check": reference["properties"]["bibliographic_check"]["properties"][
            "status"
        ]["enum"],
        "match": match["status"]["enum"],
        "support": match["claims"]["additionalProperties"]["enum"],
        "note_kind": load("note.schema.json")["properties"]["kind"]["enum"],
        "basis": load("note.schema.json")["properties"]["basis"]["enum"],
        "bundle_scope": load("bundle.schema.json")["$defs"]["bundle"]["properties"]["scope"][
            "enum"
        ],
        "bundle_role": load("bundle.schema.json")["$defs"]["role"]["enum"],
        "lineage_scope": load("lineage_report.schema.json")["properties"]["lineage_scope"]["enum"],
        "assessment": load("questions_response.schema.json")["properties"]["questions"]["items"][
            "properties"
        ]["assessment"]["enum"],
        "workflow_step": load("workflow_template.schema.json")["$defs"]["step"]["properties"][
            "kind"
        ]["enum"],
        "privacy_profile": load("export_manifest.schema.json")["properties"]["profile"]["enum"],
        "conformance": load("export_manifest.schema.json")["$defs"]["conformance"]["properties"][
            "status"
        ]["enum"],
        "certificate_status": load("certificate_report.schema.json")["properties"]["status"][
            "enum"
        ],
        "impact": load("impact_report.schema.json")["$defs"]["result"]["properties"]["status"][
            "enum"
        ],
        "change_kind": load("change_events.schema.json")["$defs"]["event"]["properties"]["kind"][
            "enum"
        ],
        "dependency_node": load("revalidation_graph.schema.json")["$defs"]["node"]["properties"][
            "kind"
        ]["enum"],
        "plan_strategy": load("revalidation_plan.schema.json")["properties"]["strategy"]["enum"],
        "revalidation_verdict": load("revalidation_plan.schema.json")["$defs"]["assessment"][
            "properties"
        ]["verdict"]["enum"],
    }


def check_enums(defects: list[str]) -> None:
    model = (ROOT / "architecture" / "03_data_model.md").read_text(encoding="utf-8")
    blocks = [json.loads(b) for lang, b in FENCE.findall(model) if lang == "json"]
    if len(blocks) != 1:
        defects.append("data model: expected exactly one JSON enum block")
        return
    declared = blocks[0]
    for name, values in _schema_enums().items():
        if declared.get(name) != values:
            defects.append(f"enum {name}: data model {declared.get(name)} != schema {values}")
    sys.path.insert(0, str(ROOT / "src"))
    from ykn.citations import scimeta
    from ykn.contracts import logic
    from ykn.memory import notes

    if set(declared["note_kind"]) != set(notes.NOTE_KINDS) or set(declared["basis"]) != set(
        notes.BASES
    ):
        defects.append("enum note_kind or basis: data model != src/ykn/memory/notes.py")
    if declared["standing"] != list(notes.STANDINGS):
        defects.append("enum standing: data model != src/ykn/memory/notes.py")
    if set(declared["review"]) != set(scimeta.REVIEW_STATUSES):
        defects.append("enum review: data model != src/ykn/citations/scimeta.py")
    if set(declared["relation"]) != set(scimeta.RELATIONS):
        defects.append("enum relation: data model != src/ykn/citations/scimeta.py")
    if declared["check"] != [c.value for c in logic.Check]:
        defects.append("enum check: data model != src/ykn/contracts/logic.py")
    if declared.get("match") != [m.value for m in logic.Match]:
        defects.append("enum match: data model != src/ykn/contracts/logic.py")
    for name, values in declared.items():
        if len(values) != len(set(values)):
            defects.append(f"enum {name}: duplicate value")


def check_decision_facts(defects: list[str]) -> None:
    """Numbers an ADR states about a file must match the file itself."""
    adr = ROOT / "decisions" / "ADR-0002-integration-modes.md"
    shim = ROOT / "src" / "ykn" / "citations" / "scimeta.py"
    if not adr.is_file() or not shim.is_file():
        return
    stated = re.search(r"boş satırlar dışında (\d+) satırdır", adr.read_text(encoding="utf-8"))  # noqa: RUF001 (Turkish ADR text)
    actual = sum(1 for line in shim.read_text(encoding="utf-8").splitlines() if line.strip())
    if stated is None:
        defects.append(f"{adr.relative_to(ROOT)}: shim line count sentence not found")
    elif int(stated.group(1)) != actual:
        defects.append(
            f"{adr.relative_to(ROOT)}: states {stated.group(1)} non-blank shim lines, "
            f"{shim.relative_to(ROOT)} has {actual}"
        )


def main() -> int:
    defects: list[str] = []
    for check in (
        check_links,
        check_readme_index,
        check_rules,
        check_json_blocks,
        check_enums,
        check_decision_facts,
    ):
        check(defects)
    for line in defects:
        print(line)
    print(f"{len(markdown_files())} markdown files, {len(defects)} defect(s)")
    return 1 if defects else 0


if __name__ == "__main__":
    raise SystemExit(main())
