"""Structural checks of the PROV-O and RO-Crate mappings (ROADMAP P5.1).

No external validator is installed (gate G5), so the package labels both
mappings ``partial``. These tests pin the structural rules the package does
apply: each rule is shown to reject a document that breaks it.
"""

from __future__ import annotations

import copy
from pathlib import Path
from typing import Any

import pytest

from ykn.adapters.prov import PROV_CHECKS, check_prov, node_id
from ykn.adapters.rocrate import (
    CRATE_CONTEXT,
    METADATA_FILE,
    PROCESS_RUN_PROFILE,
    ROCRATE_CHECKS,
    check_rocrate,
)

CONTEXT = {
    "prov": "http://www.w3.org/ns/prov#",
    "xsd": "http://www.w3.org/2001/XMLSchema#",
    "rdfs": "http://www.w3.org/2000/01/rdf-schema#",
    "ykn": "https://example.invalid/ykn/ns#",
}


def _prov() -> dict[str, Any]:
    return {
        "@context": dict(CONTEXT),
        "@graph": [
            {
                "@id": "ykn:evidence/EV-1",
                "@type": ["prov:Entity"],
                "prov:wasGeneratedBy": {"@id": "ykn:check/EV-1"},
                "prov:wasInvalidatedBy": {"@id": "ykn:revocation/EV-1"},
            },
            {
                "@id": "ykn:evidence/EV-2",
                "@type": ["prov:Entity"],
                "prov:wasRevisionOf": {"@id": "ykn:evidence/EV-1"},
            },
            {
                "@id": "ykn:check/EV-1",
                "@type": ["prov:Activity"],
                "prov:endedAtTime": {"@type": "xsd:dateTime", "@value": "2026-12-11T10:00:00Z"},
                "prov:wasAssociatedWith": {"@id": "ykn:agent/ci"},
            },
            {
                "@id": "ykn:revocation/EV-1",
                "@type": ["prov:Activity"],
                "ykn:reason": "wrong oracle",
            },
            {"@id": "ykn:agent/ci", "@type": ["prov:SoftwareAgent"]},
        ],
    }


def test_valid_prov_document_passes() -> None:
    assert check_prov(_prov()) == []
    assert len(PROV_CHECKS) == 8


def test_node_ids_are_percent_encoded() -> None:
    assert node_id("claim", "pkg.m#exact") == "ykn:claim/pkg.m%23exact"


@pytest.mark.parametrize(
    ("change", "fragment"),
    [
        (lambda d: d.pop("@context"), "exactly @context and @graph"),
        (lambda d: d["@context"].update(prov="http://wrong/"), "W3C namespaces"),
        (lambda d: d["@graph"].append(copy.deepcopy(d["@graph"][4])), "not unique"),
        (lambda d: d["@graph"][4].update({"@type": ["prov:Thing"]}), "unknown class"),
        (lambda d: d["@graph"][3].update({"@type": ["ykn:Revocation"]}), "no PROV core class"),
        (lambda d: d["@graph"][0]["@type"].append("prov:Activity"), "disjoint"),
        (lambda d: d["@graph"][0].update({"prov:madeUp": "x"}), "not a PROV-O term"),
        (lambda d: d["@graph"][0].update({"dc:title": "x"}), "no allowed prefix"),
        (
            lambda d: d["@graph"][2].update({"prov:wasRevisionOf": {"@id": "ykn:evidence/EV-1"}}),
            "outside its domain",
        ),
        (
            lambda d: d["@graph"][1].update({"prov:wasRevisionOf": {"@id": "ykn:agent/ci"}}),
            "outside its range",
        ),
        (
            lambda d: d["@graph"][2].update(
                {"prov:endedAtTime": {"@type": "xsd:dateTime", "@value": "11/12/2026"}}
            ),
            "xsd:dateTime",
        ),
        (
            lambda d: d["@graph"][0].update(
                {"prov:endedAtTime": d["@graph"][2]["prov:endedAtTime"]}
            ),
            "outside its domain",
        ),
        (
            lambda d: d["@graph"][1].update({"prov:wasRevisionOf": {"@id": "ykn:evidence/EV-9"}}),
            "does not resolve",
        ),
        (lambda d: d["@graph"][1].update({"prov:wasRevisionOf": "EV-1"}), "node references"),
        (lambda d: d["@graph"][3].update({"ykn:about": {"@id": "ykn:x/1"}}), "does not resolve"),
    ],
)
def test_prov_rules_reject(change: Any, fragment: str) -> None:
    document = _prov()
    change(document)
    problems = check_prov(document)
    assert any(fragment in p for p in problems), problems


def _crate() -> dict[str, Any]:
    return {
        "@context": CRATE_CONTEXT,
        "@graph": [
            {
                "@id": METADATA_FILE,
                "@type": "CreativeWork",
                "about": {"@id": "./"},
                "conformsTo": {"@id": "https://w3id.org/ro/crate/1.1"},
            },
            {
                "@id": "./",
                "@type": "Dataset",
                "name": "n",
                "description": "d",
                "datePublished": "2026-12-11T00:00:00Z",
                "license": {"@id": "https://spdx.org/licenses/MIT"},
                "conformsTo": [{"@id": PROCESS_RUN_PROFILE}],
                "hasPart": [{"@id": "audit.md"}],
                "mentions": [{"@id": "#op-1"}],
            },
            {"@id": "audit.md", "@type": "File", "encodingFormat": "text/markdown"},
            {"@id": "#op-1", "@type": "CreateAction", "instrument": {"@id": "#method-m"}},
            {"@id": "#method-m", "@type": "SoftwareApplication", "name": "m"},
            {"@id": PROCESS_RUN_PROFILE, "@type": "CreativeWork", "name": "Process Run Crate"},
        ],
    }


def test_valid_crate_passes(tmp_path: Path) -> None:
    assert check_rocrate(_crate()) == []
    (tmp_path / "audit.md").write_text("x")
    assert check_rocrate(_crate(), tmp_path) == []
    assert len(ROCRATE_CHECKS) == 9


def test_listed_file_must_exist(tmp_path: Path) -> None:
    assert any("does not exist" in p for p in check_rocrate(_crate(), tmp_path))


@pytest.mark.parametrize(
    ("change", "fragment"),
    [
        (lambda d: d.update({"@context": "https://w3id.org/ro/crate/1.0/context"}), "@context"),
        (lambda d: d["@graph"].append({"@id": "audit.md", "@type": "File"}), "not unique"),
        (lambda d: d["@graph"][4].pop("@type"), "@type is missing"),
        (lambda d: d["@graph"].pop(0), "descriptor"),
        (lambda d: d["@graph"][0].update({"about": {"@id": "other"}}), "about ./"),
        (lambda d: d["@graph"][1].pop("license"), "no license"),
        (lambda d: d["@graph"][1].update({"@type": "File"}), "is a Dataset"),
        (lambda d: d["@graph"][1].update({"datePublished": "yesterday"}), "ISO 8601"),
        (
            lambda d: (
                d["@graph"].append({"@id": "../etc/passwd", "@type": "File"})
                or d["@graph"][1]["hasPart"].append({"@id": "../etc/passwd"})
            ),
            "relative path",
        ),
        (lambda d: d["@graph"][1]["hasPart"].append({"@id": "gone.json"}), "not an entity"),
        (lambda d: d["@graph"][2].update({"author": {"@id": "#p", "name": "x"}}), "flat"),
        (lambda d: d["@graph"][3].update({"object": {"@id": "#missing"}}), "does not resolve"),
        (lambda d: d["@graph"][3].pop("instrument"), "instrument"),
        (lambda d: d["@graph"][1].update({"conformsTo": []}), "wfrun/process"),
        (lambda d: d["@graph"][1].update({"mentions": []}), "mention"),
        (
            lambda d: d.update(
                {"@graph": [e for e in d["@graph"] if e["@id"] != PROCESS_RUN_PROFILE]}
            ),
            "CreativeWork entity",
        ),
    ],
)
def test_crate_rules_reject(change: Any, fragment: str) -> None:
    document = _crate()
    change(document)
    problems = check_rocrate(document)
    assert any(fragment in p for p in problems), problems
