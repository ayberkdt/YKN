"""``ykn scan``: the zero-configuration survey (``ykn.catalog.survey``)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from ykn.catalog.survey import SCHEMA, render_text, survey
from ykn.cli import main

MATH = '''"""Numerics of the fixture package."""
import math


def norm(x, y):
    """Euclidean norm.

    Uses Eq. (3) of Smith et al. (2010), doi:10.1000/ABC.123.
    """
    return math.sqrt(x * x + y * y)


def area(r):
    """Circle area."""
    return math.pi * r * r * 1.0


def mean(values):
    total = 0.0
    count = 0
    for value in values:
        total += value
        count += 1
    if count == 0:
        raise ValueError("empty")
    result = total / count
    return result


def average(xs):
    s = 0.0
    n = 0
    for v in xs:
        s += v
        n += 1
    if n == 0:
        raise ValueError("empty")
    out = s / n
    return out


def label(name):
    return "a" + name + "b" + "c"


def _private(x):
    return x * x * x * x
'''

KEYED = '''"""Decorated code with citation keys."""
from ykn import source as _source


@_source("REF-KNOWN-2001", where=None)
def known(a, b):
    """Weighted sum.

    References:
        [REF-OTHER-2019, Chapter 4].
    """
    return a * b + a / b - b


def helper(v):
    return v + 1
'''

USERS = "\n".join(
    [
        '"""Callers of helper."""',
        "from pkg.keyed import helper",
        "",
        *(f"def user{i}(v):\n    return helper(v)\n" for i in range(6)),
    ]
)

TESTS = """from pkg.maths import norm


def test_norm():
    assert norm(3.0, 4.0) == 5.0


class TestGroup:
    def test_again(self):
        assert norm(0.0, 0.0) == 0.0
"""

BIB = """@article{smith2010,
  title = {A paper},
  doi = {10.1000/abc.123},
}
@comment{ignored}
"""

REFS = """# References

## REF-KNOWN-2001

A book.
"""


def _repo(root: Path) -> Path:
    pkg = root / "src" / "pkg"
    pkg.mkdir(parents=True)
    (pkg / "__init__.py").write_text("", encoding="utf-8")
    (pkg / "maths.py").write_text(MATH, encoding="utf-8")
    (pkg / "keyed.py").write_text(KEYED, encoding="utf-8")
    (pkg / "users.py").write_text(USERS, encoding="utf-8")
    (root / "tests").mkdir()
    (root / "tests" / "test_maths.py").write_text(TESTS, encoding="utf-8")
    (root / "refs.bib").write_text(BIB, encoding="utf-8")
    (root / "docs").mkdir()
    (root / "docs" / "references.md").write_text(REFS, encoding="utf-8")
    (root / ".venv" / "lib").mkdir(parents=True)
    (root / ".venv" / "lib" / "skipped.py").write_text("def x(): pass\n", encoding="utf-8")
    return root


@pytest.fixture
def report(tmp_path: Path) -> dict[str, object]:
    return survey(_repo(tmp_path))


def _fn(report: dict[str, object], symbol: str) -> dict[str, object]:
    functions = report["functions"]
    assert isinstance(functions, list)
    (found,) = [f for f in functions if f["symbol"] == symbol]
    return found


def test_report_is_unreviewed_and_names_its_roots(report: dict[str, object]) -> None:
    assert report["schema"] == SCHEMA
    assert report["review"] == "unreviewed"
    assert report["roots"] == {"source": ["src"], "tests": ["tests"]}
    symbols = {f["symbol"] for f in report["functions"]}  # type: ignore[attr-defined]
    assert "pkg.maths._private" not in symbols
    assert not any(s.startswith("lib.") or "skipped" in s for s in symbols)


def test_references_equations_and_decorator_keys(report: dict[str, object]) -> None:
    norm = _fn(report, "pkg.maths.norm")
    assert "doi:10.1000/abc.123" in norm["references"]  # type: ignore[operator]
    assert "Smith et al. (2010)" in norm["references"]  # type: ignore[operator]
    assert norm["equations"] == 1
    known = _fn(report, "pkg.keyed.known")
    assert known["ykn_decorated"] is True
    assert known["references"] == ["key:REF-KNOWN-2001", "key:REF-OTHER-2019"]


def test_numeric_flag_ignores_string_concatenation(report: dict[str, object]) -> None:
    assert _fn(report, "pkg.maths.area")["numeric"] is True
    assert _fn(report, "pkg.maths.label")["numeric"] is False


def test_test_reach_follows_static_calls(report: dict[str, object]) -> None:
    assert _fn(report, "pkg.maths.norm")["reached_by_tests"] is True
    assert _fn(report, "pkg.maths.area")["reached_by_tests"] is False
    assert report["summary"]["test_functions"] == 2  # type: ignore[index]


def test_findings_flag_basis_duplicates_and_wide_effect(report: dict[str, object]) -> None:
    findings = report["findings"]
    assert isinstance(findings, list)
    kinds = {(f["kind"], f.get("symbol")) for f in findings}
    assert ("no_stated_basis", "pkg.maths.area") in kinds
    assert ("no_stated_basis", "pkg.maths.norm") not in kinds
    assert ("no_test_reaches", "pkg.maths.area") in kinds
    assert ("wide_change_effect", "pkg.keyed.helper") in kinds
    dupes = [f["symbols"] for f in findings if f["kind"] == "possible_duplicate"]
    assert dupes == [["pkg.maths.average", "pkg.maths.mean"]]


def test_bibliography_counts_entries_and_matches_citations(report: dict[str, object]) -> None:
    bib = report["bibliography"]
    assert bib["files"] == ["docs/references.md", "refs.bib"]  # type: ignore[index]
    assert bib["dois"] == ["doi:10.1000/abc.123"]  # type: ignore[index]
    summary = report["summary"]
    assert summary["docstring_dois_in_bibliography"] == 1  # type: ignore[index]
    assert summary["cited_keys"] == 2  # type: ignore[index]
    assert report["unknown_keys"] == ["REF-OTHER-2019"]


def test_scan_imports_and_writes_nothing(tmp_path: Path) -> None:
    root = _repo(tmp_path)
    (root / "src" / "pkg" / "boom.py").write_text(
        "raise SystemExit('imported')\ndef f(x):\n    return x * x * x * x\n", encoding="utf-8"
    )
    before = sorted(p.relative_to(root).as_posix() for p in root.rglob("*"))
    report = survey(root)
    after = sorted(p.relative_to(root).as_posix() for p in root.rglob("*"))
    assert before == after
    assert any(f["symbol"] == "pkg.boom.f" for f in report["functions"])


def test_flat_layout_and_syntax_errors(tmp_path: Path) -> None:
    pkg = tmp_path / "flat"
    pkg.mkdir()
    (pkg / "__init__.py").write_text("", encoding="utf-8")
    (pkg / "ok.py").write_text("def f(a):\n    return a\n", encoding="utf-8")
    (pkg / "bad.py").write_text("def broken(:\n", encoding="utf-8")
    report = survey(tmp_path)
    assert report["roots"] == {"source": ["flat"], "tests": []}
    assert report["unparsed"] == ["flat/bad.py"]
    assert [f["symbol"] for f in report["functions"]] == ["flat.ok.f"]


def test_render_text_limits_items(report: dict[str, object]) -> None:
    lines = render_text(report, limit=1)
    assert lines[0].startswith("Scientific repository survey (unreviewed")
    assert any("1 of 2 cited keys have no bibliography entry" in line for line in lines)
    assert any(line.strip().startswith("... ") for line in lines)


def test_cli_scan_json_and_output_file(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    root = _repo(tmp_path / "repo")
    out = tmp_path / "scan.json"
    assert main(["scan", str(root), "--output", str(out), "--json"]) == 0
    reply = json.loads(capsys.readouterr().out)
    assert reply["command"] == "scan"
    assert reply["schema"] == SCHEMA
    assert json.loads(out.read_text(encoding="utf-8"))["summary"] == reply["summary"]
    assert main(["scan", str(tmp_path / "missing")]) == 2


def test_gaps_are_kept_apart_and_evidence_is_not_examined(report: dict[str, object]) -> None:
    findings = report["findings"]
    assert isinstance(findings, list)
    by_gap: dict[str, set[str]] = {}
    for item in findings:
        by_gap.setdefault(item["gap"], set()).add(item["kind"])
    assert by_gap["repository"] == {"no_test_reaches", "possible_duplicate", "wide_change_effect"}
    assert by_gap["literature"] == {"no_stated_basis", "cited_key_not_in_bibliography"}
    (missing,) = [f for f in findings if f["kind"] == "cited_key_not_in_bibliography"]
    assert missing["key"] == "REF-OTHER-2019"
    assert missing["symbols"] == ["pkg.keyed.known"]
    gaps = report["gaps"]
    assert gaps["evidence"]["status"] == "not_examined"  # type: ignore[index]
    lines = render_text(report)
    assert any(line.startswith("Repository gaps") for line in lines)
    assert any(line.startswith("Literature gaps") for line in lines)
    assert any(line.startswith("Evidence gaps: not examined") for line in lines)
    assert lines[-1].startswith("Next: ")
