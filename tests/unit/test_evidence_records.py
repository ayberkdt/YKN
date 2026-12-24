"""Claim, Evidence and EvidenceEvent records and their validators (ROADMAP P3.1).

The central test runs the JSON schemas (with ``jsonschema``) and the
hand-written schema checks of :mod:`ykn.evidence.records` over the same
example set and the same mutations, and requires the same verdict on each.
The places where the hand-written validator is deliberately stricter, and the
cross-field rules the schemas cannot express, are tested separately.
"""

from __future__ import annotations

import copy
import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from ykn._core.canonical import loads_strict
from ykn._core.errors import EvidenceMismatch, SchemaError
from ykn.evidence.records import (
    Claim,
    Evidence,
    EvidenceEvent,
    claim_schema_problems,
    content_id,
    event_schema_problems,
    evidence_schema_problems,
    validate_claim,
    validate_event,
    validate_evidence,
)

ROOT = Path(__file__).resolve().parents[2]
EXAMPLES = ROOT / "schemas" / "examples"

jsonschema = pytest.importorskip("jsonschema")
referencing = pytest.importorskip("referencing")


def _load(name: str) -> Any:
    return loads_strict((EXAMPLES / name).read_text(encoding="utf-8"))


def _validator(name: str) -> Any:
    resources = []
    for path in sorted((ROOT / "schemas").glob("*.schema.json")):
        schema = json.loads(path.read_text(encoding="utf-8"))
        jsonschema.Draft202012Validator.check_schema(schema)
        resource = referencing.Resource.from_contents(schema)
        resources.append((path.name, resource))
        resources.append((schema["$id"], resource))
    registry = referencing.Registry().with_resources(resources)
    schema = json.loads((ROOT / "schemas" / name).read_text(encoding="utf-8"))
    return jsonschema.Draft202012Validator(schema, registry=registry)


SCHEMAS: dict[str, tuple[Any, Callable[[object], list[Any]]]] = {
    "evidence": (_validator("evidence.schema.json"), evidence_schema_problems),
    "claim": (_validator("claim.schema.json"), claim_schema_problems),
    "evidence_event": (_validator("evidence_event.schema.json"), event_schema_problems),
}


def _verdicts(kind: str, document: object) -> tuple[bool, bool]:
    validator, hand = SCHEMAS[kind]
    return not list(validator.iter_errors(document)), not hand(document)


# --- examples -------------------------------------------------------------------------

VALID = [
    ("evidence", "evidence.not_run.example.json"),
    ("evidence", "evidence.pass.example.json"),
    ("evidence", "evidence.ci_attested.example.json"),
    ("claim", "claim.example.json"),
    ("evidence_event", "evidence_event.created.example.json"),
    ("evidence_event", "evidence_event.revoked.example.json"),
]
INVALID = [
    ("evidence", "evidence.pass_without_artifact.invalid.json"),
    ("evidence", "evidence.invalid_unit.invalid.json"),
    ("evidence", "evidence.attestation_without_ci.invalid.json"),
    ("claim", "claim.empty_requirement.invalid.json"),
    ("evidence_event", "evidence_event.superseded_without_replacement.invalid.json"),
]


@pytest.mark.parametrize(("kind", "name"), VALID)
def test_valid_examples_pass_both_checks_and_the_cross_rules(kind: str, name: str) -> None:
    document = _load(name)
    assert _verdicts(kind, document) == (True, True)
    full = {
        "evidence": validate_evidence,
        "claim": validate_claim,
        "evidence_event": validate_event,
    }
    assert full[kind](document) == []


@pytest.mark.parametrize(("kind", "name"), INVALID)
def test_invalid_examples_fail_both_checks(kind: str, name: str) -> None:
    assert _verdicts(kind, _load(name)) == (False, False)


def test_every_example_is_covered() -> None:
    names = {p.name for p in EXAMPLES.glob("*.json")}
    ours = {n for n in names if n.startswith(("evidence", "claim"))}
    assert ours == {name for _, name in VALID + INVALID}


# --- mutations: the same verdict from both ---------------------------------------------

Mutation = Callable[[dict[str, Any]], None]


def _set(path: str, value: object) -> Mutation:
    def apply(doc: dict[str, Any]) -> None:
        *parents, last = path.split(".")
        target: Any = doc
        for part in parents:
            target = target[int(part)] if part.isdigit() else target[part]
        target[int(last) if last.isdigit() else last] = value

    return apply


def _drop(path: str) -> Mutation:
    def apply(doc: dict[str, Any]) -> None:
        *parents, last = path.split(".")
        target: Any = doc
        for part in parents:
            target = target[int(part)] if part.isdigit() else target[part]
        del target[int(last) if last.isdigit() else last]

    return apply


ATTESTATION = {"scheme": "hmac-sha256", "key_id": "ci", "mac": "sha256:" + "a" * 64}

EVIDENCE_MUTATIONS: list[tuple[str, Mutation]] = [
    ("extra field", _set("verified", True)),
    ("bad id", _set("evidence_id", "EV-XYZ")),
    ("bad claim id", _set("claim_id", "no_hash")),
    ("unknown kind", _set("kind", "vibes")),
    ("unknown outcome", _set("outcome", "passed")),
    ("unknown trust", _set("trust", "trusted")),
    ("pass without artifact", _set("artifact_uri", None)),
    ("pass without digest", _set("artifact_digest", None)),
    ("bad digest", _set("artifact_digest", "md5:00")),
    ("missing scope", _drop("scope")),
    ("missing oracle revision", _drop("oracle.revision")),
    ("unknown oracle kind", _set("oracle.kind", "intuition")),
    ("empty set", _set("scope.backend", {"set": []})),
    ("two kinds", _set("scope.backend", {"set": ["a"], "points": [1]})),
    ("any false", _set("scope.backend", {"any": False})),
    ("float interval", _set("scope.dimension", {"interval": [0.5, 2]})),
    ("float point", _set("scope.dimension", {"points": [0.5]})),
    ("decimal interval", _set("scope.dimension", {"interval": ["0.5", 2]})),
    ("decimal with an exponent", _set("scope.dimension", {"interval": ["-1.5e-7", "2e30"]})),
    ("digits only in an interval", _set("scope.dimension", {"interval": ["1", 2]})),
    ("a plus sign", _set("scope.dimension", {"interval": [0, "+0.5"]})),
    ("no digit before the point", _set("scope.dimension", {"interval": [0, ".5"]})),
    ("no digit after the point", _set("scope.dimension", {"interval": [0, "1."]})),
    ("a capital exponent", _set("scope.dimension", {"interval": [0, "1E5"]})),
    ("a leading zero", _set("scope.dimension", {"interval": [0, "01.5"]})),
    ("not a number", _set("scope.dimension", {"interval": [0, "nan"]})),
    ("decimal point", _set("scope.dimension", {"points": ["0.5", 3]})),
    ("decimal quantity", _set("scope.g", {"quantity": {"interval": ["9.8", 10], "unit": "m"}})),
    ("float quantity", _set("scope.g", {"quantity": {"interval": [9.8, 10], "unit": "m"}})),
    ("interval of three", _set("scope.dimension", {"interval": [1, 2, 3]})),
    ("bad version", _set("scope.numpy", {"version_range": ["1.2rc1", None]})),
    ("version range of one", _set("scope.numpy", {"version_range": ["1.2"]})),
    ("good quantity", _set("scope.g", {"quantity": {"interval": [9, 10], "unit": "m/s^2"}})),
    ("bad unit", _set("scope.g", {"quantity": {"interval": [9, 10], "unit": "m s"}})),
    ("quantity without unit", _set("scope.g", {"quantity": {"interval": [9, 10]}})),
    ("empty dimension name", _set("scope.", {"any": True})),
    ("limitations not strings", _set("limitations", [1])),
    (
        "not run is fine",
        lambda d: d.update(outcome="not_run", artifact_uri=None, artifact_digest=None),
    ),
    ("code test with points", lambda d: d.update(kind="code_test")),
    (
        "code test claiming an interval",
        lambda d: d.update(kind="code_test", scope={"x": {"interval": [1, 1_000_000_000]}}),
    ),
    (
        "benchmark claiming a quantity range",
        lambda d: d.update(
            kind="benchmark", scope={"g": {"quantity": {"interval": [9, 10], "unit": "m/s^2"}}}
        ),
    ),
    (
        "independent test may state an interval",
        _set("scope.dimension", {"interval": [1, 6]}),
    ),
    ("attestation", _set("attestation", dict(ATTESTATION))),
    ("attestation without key id", _set("attestation", {**ATTESTATION, "key_id": None})),
    ("attestation of another scheme", _set("attestation", {**ATTESTATION, "scheme": "rsa"})),
    ("attestation without code", _set("attestation", {"scheme": "hmac-sha256", "key_id": None})),
    ("attestation with a bad code", _set("attestation", {**ATTESTATION, "mac": "sha256:12"})),
    ("attestation extra field", _set("attestation", {**ATTESTATION, "signer": "ci"})),
    ("attestation not an object", _set("attestation", "signed")),
    (
        "attestation on a self-declared record",
        lambda d: d.update(trust="self_declared", attestation=dict(ATTESTATION)),
    ),
]


@pytest.mark.parametrize(
    ("label", "mutate"), EVIDENCE_MUTATIONS, ids=[m[0] for m in EVIDENCE_MUTATIONS]
)
def test_evidence_schema_and_hand_check_agree(label: str, mutate: Mutation) -> None:
    document = copy.deepcopy(_load("evidence.pass.example.json"))
    mutate(document)
    schema_ok, hand_ok = _verdicts("evidence", document)
    assert schema_ok == hand_ok, label


CLAIM_MUTATIONS: list[tuple[str, Mutation]] = [
    ("extra field", _set("supported", True)),
    ("subject kind", _set("subject.kind", "paper")),
    ("missing proposition", _drop("proposition")),
    ("empty proposition", _set("proposition", "")),
    ("missing requirement", _drop("requirement")),
    ("two-form requirement", _set("requirement", {"kind": "code_test", "any_of": []})),
    ("unknown leaf", _set("requirement", {"kind": "vibes"})),
    ("bad condition", _set("conditions", ["shape_compatible"])),
    ("null oracle", _set("oracle", None)),
    ("oracle missing revision", _set("oracle", {"kind": "hand_derivation"})),
    ("bad scope", _set("scope.backend", {"set": "numpy"})),
    ("float interval", _set("scope.x", {"interval": [0.5, 2]})),
    ("decimal interval", _set("scope.x", {"interval": ["0.5", 2]})),
    ("both spellings", _set("scope.x", {"interval": [0.5, "1.5"]})),
    ("interval of text", _set("scope.x", {"interval": ["low", 2]})),
    ("interval of truth", _set("scope.x", {"interval": [False, True]})),
    ("float points", _set("scope.x", {"points": [0.5, 1.0, 3]})),
    ("float set", _set("scope.x", {"set": [0.5, "a"]})),
    ("null point", _set("scope.x", {"points": [None]})),
    ("float quantity", _set("scope.x", {"quantity": {"interval": [0.5, 2], "unit": "m"}})),
    ("quantity with more", _set("scope.x", {"quantity": {"interval": [0, 2], "u": "m"}})),
    ("two kinds", _set("scope.x", {"set": ["a"], "points": [1]})),
    ("no kind", _set("scope.x", {})),
    ("unknown kind", _set("scope.x", {"range": [0, 1]})),
    ("any false", _set("scope.x", {"any": False})),
    ("any", _set("scope.x", {"any": True})),
    ("versions", _set("scope.x", {"version_range": ["2.0", None]})),
    ("bad versions", _set("scope.x", {"version_range": ["2.0rc1", None]})),
    ("257 in a set", _set("scope.x", {"set": list(range(257))})),
    ("33 dimensions", _set("scope", {f"d{i}": {"any": True} for i in range(33)})),
    ("no intended use", _drop("intended_use")),
]


@pytest.mark.parametrize(("label", "mutate"), CLAIM_MUTATIONS, ids=[m[0] for m in CLAIM_MUTATIONS])
def test_claim_schema_and_hand_check_agree(label: str, mutate: Mutation) -> None:
    document = copy.deepcopy(_load("claim.example.json"))
    mutate(document)
    schema_ok, hand_ok = _verdicts("claim", document)
    assert schema_ok == hand_ok, label


EVENT_MUTATIONS: list[tuple[str, Mutation]] = [
    ("unknown action", _set("action", "deleted")),
    ("created without record", _set("evidence", None)),
    ("created with replacement", _set("replaced_by", "EV-0000000000000000")),
    ("empty reason", _set("reason", "")),
    ("bad event id", _set("event_id", "EE-1")),
    ("bad nested record", _set("evidence.outcome", "maybe")),
    ("missing source", _drop("source")),
    ("revoked with record", _set("action", "revoked")),
]


@pytest.mark.parametrize(("label", "mutate"), EVENT_MUTATIONS, ids=[m[0] for m in EVENT_MUTATIONS])
def test_event_schema_and_hand_check_agree(label: str, mutate: Mutation) -> None:
    document = copy.deepcopy(_load("evidence_event.created.example.json"))
    mutate(document)
    schema_ok, hand_ok = _verdicts("evidence_event", document)
    assert schema_ok == hand_ok, label


def test_mutations_include_both_verdicts() -> None:
    verdicts = set()
    for _, mutate in EVIDENCE_MUTATIONS:
        document = copy.deepcopy(_load("evidence.pass.example.json"))
        mutate(document)
        verdicts.add(_verdicts("evidence", document)[0])
    assert verdicts == {True, False}


# --- stricter than the schema, and cross-field rules ------------------------------------


def test_the_hand_check_rejects_integral_floats_and_invalid_calendar_dates() -> None:
    document = _load("evidence.pass.example.json")
    floats = copy.deepcopy(document)
    floats["scope"]["dimension"] = {"points": [2.0]}
    assert list(SCHEMAS["evidence"][0].iter_errors(floats)) == []  # JSON Schema: 2.0 is an integer
    assert evidence_schema_problems(floats)
    february = copy.deepcopy(document)
    february["executed_at"] = "2026-02-30T00:00:00Z"
    assert evidence_schema_problems(february)
    # The schema states format date-time, which jsonschema checks only with optional packages.
    loose = copy.deepcopy(document)
    loose["executed_at"] = "yesterday"
    assert evidence_schema_problems(loose)


def test_a_pass_record_without_an_artifact_file_is_rejected() -> None:
    document = _load("evidence.pass_without_artifact.invalid.json")
    assert validate_evidence(document)
    with pytest.raises(SchemaError):
        Evidence.from_dict(document)
    for outcome in ("pass", "fail", "inconclusive"):
        body = copy.deepcopy(_load("evidence.pass.example.json"))
        body.update(outcome=outcome, artifact_uri=None, artifact_digest=None)
        body["evidence_id"] = content_id("EV-", body, "evidence_id")
        assert any("artifact" in p.path for p in validate_evidence(body)), outcome


def test_ids_are_derived_from_content() -> None:
    document = _load("evidence.pass.example.json")
    assert document["evidence_id"] == content_id("EV-", document, "evidence_id")
    changed = copy.deepcopy(document)
    changed["outcome"] = "fail"
    assert any(p.path == "$.evidence_id" for p in validate_evidence(changed))
    event = _load("evidence_event.created.example.json")
    assert event["event_id"] == content_id("EE-", event, "event_id")


@pytest.mark.parametrize(
    "uri", ["/etc/passwd", "../outside.json", "a/../../b.json", "C:\\x.json", "a\\b.json"]
)
def test_artifact_paths_stay_relative_and_inside(uri: str) -> None:
    body = copy.deepcopy(_load("evidence.pass.example.json"))
    body["artifact_uri"] = uri
    body["evidence_id"] = content_id("EV-", body, "evidence_id")
    assert any(p.path == "$.artifact_uri" for p in validate_evidence(body))


def test_ordered_bounds_and_nonempty_version_ranges() -> None:
    body = copy.deepcopy(_load("evidence.pass.example.json"))
    body["scope"]["dimension"] = {"interval": [5, 1]}
    body["scope"]["numpy"] = {"version_range": ["2", "1.9"]}
    body["evidence_id"] = content_id("EV-", body, "evidence_id")
    paths = [p.path for p in validate_evidence(body)]
    assert any(p.startswith("$.scope.dimension") for p in paths)
    assert any(p.startswith("$.scope.numpy") for p in paths)


@pytest.mark.parametrize(
    ("constraint", "problem"),
    [
        ({"interval": [1, 1]}, None),  # one value is a range as well
        ({"interval": ["0.5", "5e-1"]}, None),
        ({"interval": ["0.51", "0.5"]}, "not ordered"),
        ({"quantity": {"interval": ["9.8", 10], "unit": "m"}}, None),
        ({"quantity": {"interval": [10, "9.8"], "unit": "m"}}, "not ordered"),
        ({"version_range": ["2.0", "2.1"]}, None),
        ({"version_range": ["2.0", "2"]}, "empty"),
    ],
)
def test_the_order_of_the_ends(constraint: dict[str, Any], problem: str | None) -> None:
    body = copy.deepcopy(_load("evidence.pass.example.json"))
    body["scope"] = {"x": constraint, "y": {"points": [2, 1]}}
    body["evidence_id"] = content_id("EV-", body, "evidence_id")
    found = [p.message for p in validate_evidence(body)]
    assert found == [] if problem is None else problem in " ".join(found)
    claim = _load("claim.example.json")
    claim["scope"] = body["scope"]
    assert ([] if problem is None else [True]) == [
        problem in m.message for m in validate_claim(claim)
    ]


@pytest.mark.parametrize("kind", ["code_test", "benchmark"])
@pytest.mark.parametrize(
    "constraint",
    [{"interval": [1, 1_000_000_000]}, {"quantity": {"interval": [9, 10], "unit": "m/s^2"}}],
)
def test_point_evidence_cannot_claim_a_range(kind: str, constraint: dict[str, Any]) -> None:
    """Tested points never cover an interval (SSS-PRV-006), so the record cannot say so."""
    body = copy.deepcopy(_load("evidence.pass.example.json"))
    body["kind"] = kind
    body["scope"]["x"] = constraint
    body["evidence_id"] = content_id("EV-", body, "evidence_id")
    problems = validate_evidence(body)
    assert [p.path for p in problems] == ["$.scope.x"]
    assert "not a range" in problems[0].message
    assert list(SCHEMAS["evidence"][0].iter_errors(body))  # the schema agrees
    with pytest.raises(SchemaError, match="not a range"):
        Evidence.from_dict(body)
    body["scope"]["x"] = {"points": [1, 2, 3]}
    body["evidence_id"] = content_id("EV-", body, "evidence_id")
    assert validate_evidence(body) == []


def test_an_invalid_unit_raises_se4008() -> None:
    with pytest.raises(EvidenceMismatch) as caught:
        Evidence.from_dict(_load("evidence.invalid_unit.invalid.json"))
    assert caught.value.code == "SE4008"


def test_records_round_trip_and_create_derives_the_id() -> None:
    document = _load("evidence.pass.example.json")
    evidence = Evidence.from_dict(document)
    assert evidence.to_dict() == document
    fields = {k: v for k, v in document.items() if k not in {"evidence_id", "schema_version"}}
    assert Evidence.create(**fields).evidence_id == document["evidence_id"]
    claim = _load("claim.example.json")
    assert Claim.from_dict(claim).to_dict() == claim
    assert Claim.from_dict(claim).method_id == "example.uq.linear_covariance"
    event = _load("evidence_event.created.example.json")
    parsed = EvidenceEvent.from_dict(event)
    assert parsed.to_dict() == event
    assert parsed.evidence is not None


def test_a_method_claim_names_its_method() -> None:
    claim = copy.deepcopy(_load("claim.example.json"))
    claim["subject"]["id"] = "example.other.method"
    assert any(p.path == "$.subject.id" for p in validate_claim(claim))
    claim = copy.deepcopy(_load("claim.example.json"))
    claim["conditions"] = ["C.shape_compatible", "C.shape_compatible"]
    assert validate_claim(claim)


def test_event_rules_the_schema_cannot_express() -> None:
    event = copy.deepcopy(_load("evidence_event.created.example.json"))
    event["evidence_id"] = "EV-0000000000000000"
    event["event_id"] = content_id("EE-", event, "event_id")
    assert any(p.path == "$.evidence_id" for p in validate_event(event))
    with pytest.raises(SchemaError):
        EvidenceEvent.create(
            "superseded",
            "EV-0123456789abcdef",
            reason="r",
            source="s",
            replaced_by="EV-0123456789abcdef",
        )
    revoked = EvidenceEvent.create("revoked", "EV-0123456789abcdef", reason="r", source="s")
    assert revoked.event_id.startswith("EE-")
    assert EvidenceEvent.from_dict(revoked.to_dict()) == revoked


def test_the_attestation_is_part_of_the_content_derived_id() -> None:
    """``evidence_id`` covers every other field, the attestation block included."""
    document = _load("evidence.ci_attested.example.json")
    assert document["evidence_id"] == content_id("EV-", document, "evidence_id")
    record = Evidence.from_dict(document)
    assert record.to_dict() == document
    bare = {k: v for k, v in document.items() if k != "attestation"}
    assert content_id("EV-", bare, "evidence_id") != document["evidence_id"]
    assert any(p.path == "$.evidence_id" for p in validate_evidence(bare))
