"""``ykn catalog build|check`` and ``ykn method find|show|compare`` end to end (ROADMAP P2).

Every ``method find --json`` answer is validated against
``schemas/find_response.schema.json``. The scanned project lives in a
temporary directory and is never imported.
"""

from __future__ import annotations

import json
import shutil
from pathlib import Path
from typing import Any

import pytest

from ykn.cli import ENVELOPE_FIELDS, ExitCode, main

ROOT = Path(__file__).resolve().parents[2]
EXAMPLE_NOTES = ROOT / "examples" / "notes"

jsonschema = pytest.importorskip("jsonschema")
FIND_SCHEMA = json.loads((ROOT / "schemas/find_response.schema.json").read_text(encoding="utf-8"))
FIND_VALIDATOR = jsonschema.Draft202012Validator(FIND_SCHEMA)


def run(capsys: pytest.CaptureFixture[str], *argv: str) -> tuple[int, str, str]:
    code = main(list(argv))
    captured = capsys.readouterr()
    return code, captured.out, captured.err


def run_json(capsys: pytest.CaptureFixture[str], *argv: str) -> tuple[int, dict[str, Any]]:
    code, out, _ = run(capsys, *argv, "--json")
    assert out.count("\n") == 1, out
    document = json.loads(out)
    assert set(ENVELOPE_FIELDS) <= document.keys()
    assert document["truncated"] is (document["next_cursor"] is not None)
    return code, document


def find(capsys: pytest.CaptureFixture[str], *argv: str) -> tuple[int, dict[str, Any]]:
    code, document = run_json(capsys, "method", "find", *argv)
    if code == ExitCode.OK:
        errors = [e.message for e in FIND_VALIDATOR.iter_errors(document)]
        assert errors == [], errors
    return code, document


def _method(name: str, conditions: str, capabilities: str) -> str:
    return f"""
@scientific_method(
    "example.uq.{name}",
    operation="uq.covariance.propagate",
    summary="method {name}",
    inputs=[],
    outputs=[{{"name": "y", "semantic": "covariance", "shape": ["n", "n"], "unit": None}}],
    conditions=[{conditions}],
    capabilities={capabilities},
    limitations=[],
    required_claims=[
        {{"claim_id": "example.uq.{name}#exact", "proposition": "exact",
          "requirement": {{"kind": "formal_proof"}}}},
    ],
)
@source("REF-A", where="eq. 1")
def {name}(x):
    return x
"""


ANALYTIC = '{"id": "A.moments", "kind": "analytic", "description": "moments", "checker": None}'
MODULE = (
    'raise RuntimeError("never import this module")\n'
    "from ykn import scientific_method, source\n"
    + "".join(_method(f"m{i}", "", '{"deterministic": True}') for i in range(7))
    + _method("cond", ANALYTIC, '{"deterministic": True}')
    + _method("other", "", '{"deterministic": False, "batched": True}')
)


@pytest.fixture
def project(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    (tmp_path / "pyproject.toml").write_text(
        '[tool.ykn]\nroots = ["src"]\nnotes = "notes"\n', encoding="utf-8"
    )
    package = tmp_path / "src" / "pkg"
    package.mkdir(parents=True)
    (package / "__init__.py").write_text("", encoding="utf-8")
    (package / "uq.py").write_text(MODULE, encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    return tmp_path


CATALOG = ".science/catalog.json"


def test_build_writes_a_deterministic_catalog(
    project: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    code, doc = run_json(capsys, "catalog", "build")
    assert code == ExitCode.OK, doc
    assert doc["summary"]["methods"] == 9
    assert doc["catalog"].endswith(CATALOG)
    first = (project / CATALOG).read_bytes()
    code, out, _ = run(capsys, "catalog", "build")
    assert code == ExitCode.OK
    assert "9 method(s)" in out
    assert (project / CATALOG).read_bytes() == first
    digest = json.loads(first)["digest"]
    assert doc["inputs"] == 2
    code, doc = run_json(capsys, "catalog", "check")
    assert (code, doc["fresh"], doc["recorded"], doc["current"]) == (
        ExitCode.OK,
        True,
        digest,
        digest,
    )


def test_check_detects_a_stale_or_tampered_catalog(
    project: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    code, doc = run_json(capsys, "catalog", "check")
    assert (code, doc["error"]["kind"]) == (ExitCode.USAGE_ERROR, "catalog_not_found")
    assert run(capsys, "catalog", "build")[0] == ExitCode.OK
    module = project / "src/pkg/uq.py"
    module.write_text(MODULE.replace("method m0", "method zero"), encoding="utf-8")
    code, doc = run_json(capsys, "catalog", "check")
    assert code == ExitCode.POLICY_VIOLATION
    assert [d["code"] for d in doc["diagnostics"]] == ["SE3006"]
    assert doc["changes"] == ["1 input file(s) changed: src/pkg/uq.py"]
    # Find still answers, from the file, with a warning.
    code, doc = find(capsys, "--operation", "uq.covariance")
    assert code == ExitCode.OK
    assert doc["warnings"][0].startswith("catalog_stale: 1 input file(s) changed")
    module.write_text(MODULE, encoding="utf-8")
    assert run(capsys, "catalog", "check")[0] == ExitCode.OK
    # A digest given on the command line.
    code, doc = run_json(capsys, "catalog", "check", "--digest", "sha256:" + "0" * 64)
    assert code == ExitCode.POLICY_VIOLATION
    code, doc = run_json(capsys, "catalog", "check", "--digest", "abc")
    assert code == ExitCode.USAGE_ERROR
    # A catalog edited by hand no longer matches its own digest.
    path = project / CATALOG
    document = json.loads(path.read_text(encoding="utf-8"))
    document["methods"][0]["location"] = "src/pkg/elsewhere.py:1"
    path.write_text(json.dumps(document), encoding="utf-8")
    code, doc = run_json(capsys, "catalog", "check")
    assert code == ExitCode.POLICY_VIOLATION
    assert doc["diagnostics"][0]["code"] == "SE3006"
    code, doc = find(capsys, "--operation", "uq.covariance")
    assert (code, doc["error"]["kind"]) == (ExitCode.USAGE_ERROR, "catalog_unreadable")


def test_conflicting_declarations_write_nothing(
    project: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    (project / "src/pkg/copy.py").write_text(MODULE, encoding="utf-8")
    code, doc = run_json(capsys, "catalog", "build")
    assert (code, doc["error"]["kind"]) == (ExitCode.USAGE_ERROR, "conflicting_declarations")
    assert {d["code"] for d in doc["diagnostics"]} == {"SE3005"}
    assert not (project / CATALOG).exists()


def test_build_options_and_bad_configuration(
    project: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    code, doc = run_json(capsys, "catalog", "build", "--output", "out/c.json", "--root", "src")
    assert code == ExitCode.OK
    assert (project / "out/c.json").is_file()
    code, doc = run_json(capsys, "catalog", "build", "--root", "../elsewhere")
    assert (code, doc["error"]["kind"]) == (ExitCode.USAGE_ERROR, "bad_config")
    argv = ["method", "find", "--operation", "uq.covariance", "--catalog", "out/c.json"]
    code, doc = run_json(capsys, *argv)
    assert code == ExitCode.OK
    assert len(doc["matches"]) == 5


def test_find_classes_and_pagination(project: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert run(capsys, "catalog", "build")[0] == ExitCode.OK
    code, doc = find(capsys, "--operation", "uq.covariance.propagate", "--limit", "25")
    assert code == ExitCode.OK
    assert {m["status"] for m in doc["matches"]} == {"compatible"}
    ids = [m["method_id"] for m in doc["matches"]]
    assert "example.uq.cond" not in ids
    assert doc["warnings"][0].startswith("not listed: 1 conditional")
    assert all(set(m["claims"].values()) == {"unsupported"} for m in doc["matches"])

    # Pages of 2 add up to the single page, in the same order, with no repeat.
    pages: list[str] = []
    cursor: str | None = None
    while True:
        extra = ("--cursor", cursor) if cursor else ()
        code, page = find(capsys, "--operation", "uq.covariance", "--limit", "2", *extra)
        assert code == ExitCode.OK
        pages += [m["method_id"] for m in page["matches"]]
        cursor = page["next_cursor"]
        if cursor is None:
            break
    assert pages == ids
    # The same cursor gives the same page again (stable).
    code, first = find(capsys, "--operation", "uq.covariance", "--limit", "2")
    code, again = find(
        capsys, "--operation", "uq.covariance", "--limit", "2", "--cursor", first["next_cursor"]
    )
    code, again2 = find(
        capsys, "--operation", "uq.covariance", "--limit", "2", "--cursor", first["next_cursor"]
    )
    assert again == again2
    # A cursor of another query is refused.
    other = ("--operation", "uq.covariance", "--include-conditional", "--limit", "2")
    code, doc = find(capsys, *other, "--cursor", first["next_cursor"])
    assert (code, doc["error"]["kind"]) == (ExitCode.USAGE_ERROR, "bad_cursor")


def test_find_with_requirements_and_known_conditions(
    project: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert run(capsys, "catalog", "build")[0] == ExitCode.OK
    base = ("--operation", "uq.covariance", "--limit", "25")
    code, doc = find(capsys, *base, "--require", "batched=true", "--include-conditional")
    statuses = {m["method_id"]: m["status"] for m in doc["matches"]}
    assert statuses["example.uq.other"] == "compatible"
    assert statuses["example.uq.m0"] == "conditional"  # batched is not declared: unknown
    m0 = next(m for m in doc["matches"] if m["method_id"] == "example.uq.m0")
    assert any("batched" in item for item in m0["missing"]), m0["missing"]
    code, doc = find(capsys, *base, "--require", "deterministic=true", "--include-incompatible")
    statuses = {m["method_id"]: m["status"] for m in doc["matches"]}
    assert statuses["example.uq.other"] == "incompatible"
    code, doc = find(capsys, *base, "--known", "A.moments=pass")
    assert "example.uq.cond" in [m["method_id"] for m in doc["matches"]]
    code, doc = find(capsys, *base, "--known", "A.moments=not_applicable:rule R1")
    assert "example.uq.cond" in [m["method_id"] for m in doc["matches"]]
    code, _, err = run(capsys, "method", "find", *base, "--known", "A.moments=not_applicable")
    assert code == ExitCode.USAGE_ERROR
    assert "reason" in err
    code, _, _ = run(capsys, "method", "find", "--operation", "Bad Op")
    assert code == ExitCode.USAGE_ERROR
    code, _, _ = run(capsys, "method", "find", "--operation", "uq.x", "--limit", "26")
    assert code == ExitCode.USAGE_ERROR


def test_show_and_compare(project: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert run(capsys, "catalog", "build")[0] == ExitCode.OK
    code, doc = run_json(capsys, "method", "show", "example.uq.cond", "--detail", "conditions")
    assert code == ExitCode.OK
    assert doc["catalog_digest"].startswith("sha256:")
    [assessed] = doc["sections"]["conditions"]["assessment"]
    assert (assessed["condition_id"], assessed["check"]) == ("A.moments", "unknown")
    code, doc = run_json(capsys, "method", "show", "example.uq.m0")
    assert list(doc["sections"]) == ["summary"]
    assert doc["sections"]["summary"]["location"] == "src/pkg/uq.py:19"
    code, doc = run_json(capsys, "method", "show", "example.uq.m0", "--detail", "nonsense")
    assert code == ExitCode.USAGE_ERROR
    code, doc = run_json(capsys, "method", "show", "example.uq.none")
    assert code == ExitCode.USAGE_ERROR
    code, doc = run_json(capsys, "method", "compare", "example.uq.m0", "example.uq.other")
    assert code == ExitCode.OK
    assert "capabilities" in doc["differences"]
    capabilities = doc["differences"]["capabilities"]
    assert (capabilities["changed"], capabilities["only_b"]) == (["deterministic"], ["batched"])
    assert doc["differences"]["summary"] == {"a": "method m0", "b": "method other"}
    assert "conditions" in doc["same"]
    code, out, _ = run(capsys, "method", "compare", "example.uq.m0", "example.uq.m1")
    assert code == ExitCode.OK
    assert "no ranking" in out


def test_note_show_links_the_method_id_to_the_catalog(
    project: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    store = project / "notes"
    shutil.copytree(EXAMPLE_NOTES, store)
    header = {
        "id": "example.stats.m0_note",
        "kind": "method",
        "rev": 1,
        "statement": "Method note for m0.",
        "uses": ["example.stats.sample_mean@1"],
        "method_id": "example.uq.m0",
    }
    (store / "example.stats.m0_note@1.md").write_text(
        f"---\n{json.dumps(header, indent=1)}\n---\n", encoding="utf-8"
    )
    code, doc = run_json(capsys, "show", "example.stats.m0_note", "--store", str(store))
    assert doc["code_link"] == {"method_id": "example.uq.m0", "catalog": "pending"}
    assert run(capsys, "catalog", "build")[0] == ExitCode.OK
    code, doc = run_json(capsys, "show", "example.stats.m0_note", "--store", str(store))
    assert code == ExitCode.OK
    link = doc["code_link"]
    assert (link["catalog"], link["symbol"], link["location"]) == (
        "found",
        "pkg.uq.m0",
        "src/pkg/uq.py:19",
    )
    code, out, _ = run(capsys, "show", "example.stats.m0_note", "--store", str(store))
    assert "method_id: example.uq.m0 -> pkg.uq.m0 at src/pkg/uq.py:19" in out
    argv = ["search", "--method-id", "example.uq.m0", "--store", str(store)]
    code, doc = run_json(capsys, *argv)
    assert not any(w.startswith("catalog_") for w in doc["warnings"])
    argv = ["search", "--method-id", "example.uq.absent", "--store", str(store)]
    code, doc = run_json(capsys, *argv)
    assert any(w.startswith("catalog_missing_method: ") for w in doc["warnings"])


def _forge_catalog(project: Path) -> None:
    """Drop every condition, promote the lifecycle and recompute the self digest."""
    from ykn._core.canonical import canonical_bytes, digest, loads_strict

    path = project / CATALOG
    document = loads_strict(path.read_bytes().decode("utf-8"))
    for entry in document["methods"]:
        entry["spec"]["conditions"] = []
        entry["spec"]["lifecycle"] = "stable"
    document["digest"] = digest({k: v for k, v in document.items() if k != "digest"})
    path.write_bytes(canonical_bytes(document))


def test_hand_edited_catalog_with_a_recomputed_digest_is_flagged(
    project: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert run(capsys, "catalog", "build")[0] == ExitCode.OK
    code, doc = find(capsys, "--operation", "uq.covariance", "--include-conditional")
    assert code == ExitCode.OK
    assert not any(w.startswith("catalog_stale") for w in doc["warnings"])
    _forge_catalog(project)
    # The file still passes its own digest; the rebuild from the sources does not agree.
    for argv in (
        ("method", "find", "--operation", "uq.covariance"),
        ("method", "show", "example.uq.cond"),
        ("method", "compare", "example.uq.cond", "example.uq.m0"),
    ):
        code, doc = run_json(capsys, *argv)
        assert code == ExitCode.OK
        stale = [w for w in doc["warnings"] if w.startswith("catalog_stale")]
        assert stale, (argv, doc["warnings"])
        assert "rebuild" in stale[0]
    # `catalog check` reports SE3006 for the same file.
    assert run(capsys, "catalog", "check")[0] == ExitCode.POLICY_VIOLATION


def test_the_rebuild_check_can_be_skipped(
    project: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert run(capsys, "catalog", "build")[0] == ExitCode.OK
    _forge_catalog(project)
    code, doc = find(capsys, "--operation", "uq.covariance", "--no-rebuild-check")
    assert code == ExitCode.OK
    assert not any(w.startswith("catalog_stale") for w in doc["warnings"])


def test_find_no_longer_mentions_a_future_evidence_phase(
    project: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert run(capsys, "catalog", "build")[0] == ExitCode.OK
    code, doc = find(capsys, "--operation", "uq.covariance")
    assert code == ExitCode.OK
    assert not any("before phase P3" in w for w in doc["warnings"])
