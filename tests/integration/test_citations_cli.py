"""``ykn check --offline`` and ``ykn refs verify --online`` end to end (ROADMAP P1.4, P1.5).

``refs verify`` runs against an injected fake transport; no test reaches the
network. The offline check is also run in a subprocess whose audit hook
refuses every socket, process and write operation.
"""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
from datetime import date
from pathlib import Path
from typing import Any

import pytest

from ykn.citations.verify import CROSSREF_URL, HttpResponse, service_url
from ykn.cli import ENVELOPE_FIELDS, ExitCode, main

ROOT = Path(__file__).resolve().parents[2]
FIXTURE = ROOT / "tests" / "fixtures" / "citations"
NOTES = ROOT / "examples" / "notes"


@pytest.fixture
def project(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    target = tmp_path / "project"
    shutil.copytree(FIXTURE, target)
    monkeypatch.chdir(target)
    return target


def run_json(
    capsys: pytest.CaptureFixture[str], *argv: str, **kw: Any
) -> tuple[int, dict[str, Any]]:
    code = main([*argv, "--json"], **kw)
    out = capsys.readouterr().out
    assert out.count("\n") == 1, out
    document = json.loads(out)
    assert set(ENVELOPE_FIELDS) <= document.keys()
    return code, document


def edit_references(project: Path, change: Any) -> None:
    path = project / "bibliography" / "references.json"
    records = json.loads(path.read_text(encoding="utf-8"))
    path.write_text(json.dumps(change(records)), encoding="utf-8")


# --- check --offline ----------------------------------------------------------------------


def test_offline_check_passes_on_the_fixture(
    project: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    code, doc = run_json(capsys, "check", "--offline")
    assert code == ExitCode.OK
    assert doc["mode"] == "offline"
    assert doc["policy"] == "development"
    assert doc["notes"] is None
    citations = doc["citations"]
    assert citations["references"]["count"] == 2
    assert citations["sidecars"] == {
        "files": ["science/linear_covariance.method.json"],
        "methods": 1,
        "links": 2,
    }
    assert [d["code"] for d in citations["diagnostics"]] == ["SE2003"]
    assert citations["errors"] == 0


def test_release_policy_is_a_policy_violation(
    project: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    code, doc = run_json(capsys, "check", "--offline", "--policy", "release")
    assert code == ExitCode.POLICY_VIOLATION
    assert doc["citations"]["errors"] == 1


@pytest.mark.parametrize(
    ("change", "expected_code", "diagnostic"),
    [
        (lambda r: [*r, r[1]], ExitCode.POLICY_VIOLATION, "SE2005"),
        (lambda r: [*r, dict(r[1], year=2009)], ExitCode.POLICY_VIOLATION, "SE2006"),
        (lambda r: [*r, {"reference_id": "bad"}], ExitCode.USAGE_ERROR, "SE1001"),
    ],
)
def test_store_defects_have_distinct_codes_and_exit_codes(
    project: Path,
    capsys: pytest.CaptureFixture[str],
    change: Any,
    expected_code: ExitCode,
    diagnostic: str,
) -> None:
    edit_references(project, change)
    code, doc = run_json(capsys, "check", "--offline")
    assert code == expected_code
    assert diagnostic in {d["code"] for d in doc["citations"]["diagnostics"]}


def test_an_undefined_key_is_reported(project: Path, capsys: pytest.CaptureFixture[str]) -> None:
    edit_references(project, lambda r: r[:1])  # drop REF-JCGM-100-2008
    code, doc = run_json(capsys, "check", "--offline")
    assert code == ExitCode.POLICY_VIOLATION
    assert "SE2001" in {d["code"] for d in doc["citations"]["diagnostics"]}


def test_human_output_lists_diagnostics(project: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["check", "--offline"]) == 0
    out = capsys.readouterr().out
    assert "warning SE2003 [example.uq.linear_covariance]" in out
    assert "policy development: 0 error(s), 1 warning(s)" in out


def test_notes_join_the_offline_check_when_asked(
    project: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    code, doc = run_json(capsys, "check", "--offline", "--store", str(NOTES))
    assert code == ExitCode.OK
    assert doc["notes"]["ok"] is True
    assert doc["citations"] is not None


def test_notes_configured_in_tool_ykn(project: Path, capsys: pytest.CaptureFixture[str]) -> None:
    shutil.copytree(NOTES, project / "notes")
    pyproject = project / "pyproject.toml"
    pyproject.write_text(
        pyproject.read_text(encoding="utf-8") + 'notes = "notes"\n', encoding="utf-8"
    )
    code, doc = run_json(capsys, "check", "--offline")
    assert code == ExitCode.OK
    assert doc["notes"]["notes"] > 0


def test_worst_exit_code_wins_across_sections(
    project: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    broken = tmp_path / "broken"
    shutil.copytree(NOTES, broken)
    first = sorted(broken.rglob("*.md"))[0]
    first.write_text("not a note\n", encoding="utf-8")
    code, _ = run_json(capsys, "check", "--offline", "--policy", "release", "--store", str(broken))
    assert code == ExitCode.USAGE_ERROR  # a schema error outranks the policy violation


def test_nothing_configured_is_a_usage_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.chdir(tmp_path)
    code, doc = run_json(capsys, "check", "--offline")
    assert code == ExitCode.USAGE_ERROR
    assert doc["error"]["kind"] == "nothing_configured"


def test_bad_configuration_is_a_usage_error(
    project: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    (project / "pyproject.toml").write_text(
        '[tool.ykn]\nreferences = ["../x.json"]\n', encoding="utf-8"
    )
    code, doc = run_json(capsys, "check", "--offline")
    assert code == ExitCode.USAGE_ERROR
    assert doc["error"]["kind"] == "bad_config"


def test_plain_check_still_means_the_note_store(capsys: pytest.CaptureFixture[str]) -> None:
    code, doc = run_json(capsys, "check", "--store", str(NOTES))
    assert code == ExitCode.OK
    assert doc["command"] == "check"
    assert doc["ok"] is True
    assert "mode" not in doc
    assert main(["check", "--policy", "release"]) == ExitCode.USAGE_ERROR


GUARD = r"""
import io, os, sys
from contextlib import redirect_stdout
sys.path.insert(0, sys.argv[1])
os.chdir(sys.argv[2])
from ykn.cli import main

argv = ["check", "--offline", "--json"]
with redirect_stdout(io.StringIO()):  # warm up: lazy imports happen before the guard
    main(argv)

BLOCKED = ("socket.", "subprocess.", "os.exec", "os.spawn", "os.posix_spawn", "os.fork",
           "os.system", "urllib.", "http.", "ftplib.", "smtplib.", "import", "exec", "compile")
WRITE = os.O_WRONLY | os.O_RDWR | os.O_APPEND | os.O_CREAT | os.O_TRUNC
seen = []

def hook(event, args):
    bad = event.startswith(BLOCKED)
    if event == "open":
        mode, flags = (list(args) + [None, None, None])[1:3]
        bad = (isinstance(mode, str) and any(c in mode for c in "wax+")) or (
            isinstance(flags, int) and bool(flags & WRITE))
    if bad:
        seen.append(event)
        raise PermissionError(event)

sys.addaudithook(hook)
codes = []
for policy in ("development", "release"):
    with redirect_stdout(io.StringIO()):
        codes.append(main([*argv, "--policy", policy]))
print(codes, seen)
"""


def test_offline_check_passes_with_the_network_blocked() -> None:
    result = subprocess.run(
        [sys.executable, "-I", "-B", "-c", GUARD, str(ROOT / "src"), str(FIXTURE)],
        capture_output=True,
        text=True,
        check=False,
        timeout=120,
    )
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == "[0, 1] []"


# --- refs verify --online ---------------------------------------------------------------

SMITH = "10.7717/peerj-cs.86"


class Fake:
    def __init__(self, answers: dict[str, HttpResponse | Exception]) -> None:
        self.answers = answers
        self.requests: list[str] = []

    def __call__(self, url: str) -> HttpResponse:
        self.requests.append(url)
        answer = self.answers.get(url, HttpResponse(404, b""))
        if isinstance(answer, Exception):
            raise answer
        return answer


def smith_answer(**changes: Any) -> HttpResponse:
    # Hand-written in Crossref's shape from the fields of the fixture record itself.
    message: dict[str, Any] = {
        "DOI": SMITH,
        "title": ["Software citation principles"],
        "author": [
            {"given": "Arfon M.", "family": "Smith"},
            {"given": "Daniel S.", "family": "Katz"},
            {"given": "Kyle E.", "family": "Niemeyer"},
            {"name": "FORCE11 Software Citation Working Group"},
        ],
        "issued": {"date-parts": [[2016]]},
    }
    message.update(changes)
    return HttpResponse(200, json.dumps({"message": message}).encode())


URL = service_url(CROSSREF_URL, SMITH)
TODAY = date(2026, 12, 11)


def verify(
    capsys: pytest.CaptureFixture[str], fake: Fake, *extra: str
) -> tuple[int, dict[str, Any]]:
    return run_json(
        capsys,
        "refs",
        "verify",
        "--online",
        "--cache",
        ".cache",
        *extra,
        transport=fake,
        today=TODAY,
    )


def test_verify_confirms_and_skips_records_without_doi(
    project: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    fake = Fake({URL: smith_answer()})
    code, doc = verify(capsys, fake)
    assert code == ExitCode.OK
    assert doc["summary"] == {"confirmed": 1, "skipped": 1}
    rows = {r["reference_id"]: r for r in doc["results"]}
    assert (
        rows["REF-SMITH-2016-SOFTWARE-CITATION"]["bibliographic_check"]["checked_at"]
        == "2026-12-11"
    )
    assert rows["REF-JCGM-100-2008"]["status"] == "skipped"
    assert fake.requests == [URL]
    assert list((project / ".cache").iterdir())
    # The store files are never rewritten.
    assert (project / "bibliography" / "references.json").read_bytes() == (
        FIXTURE / "bibliography" / "references.json"
    ).read_bytes()
    # A second run answers from the dated cache.
    again = Fake({})
    code, doc = verify(capsys, again)
    assert code == ExitCode.OK
    assert again.requests == []
    assert rows["REF-SMITH-2016-SOFTWARE-CITATION"]["cached"] is False
    assert doc["results"][1]["cached"] is True


def test_verify_reports_a_conflict_as_se2004(
    project: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    code, doc = verify(capsys, Fake({URL: smith_answer(issued={"date-parts": [[2017]]})}))
    assert code == ExitCode.POLICY_VIOLATION
    assert [d["code"] for d in doc["diagnostics"]] == ["SE2004"]


def test_verify_unresolved_and_unavailable(
    project: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    code, doc = verify(capsys, Fake({}))
    assert code == ExitCode.POLICY_VIOLATION
    assert doc["summary"]["unresolved"] == 1
    shutil.rmtree(project / ".cache")
    code, doc = verify(capsys, Fake({URL: HttpResponse(503, b"")}))
    assert code == ExitCode.INCOMPLETE
    assert doc["summary"]["unavailable"] == 1


def test_verify_requires_the_online_flag(project: Path, capsys: pytest.CaptureFixture[str]) -> None:
    fake = Fake({})
    code = main(["refs", "verify", "--cache", ".cache", "--json"], transport=fake, today=TODAY)
    doc = json.loads(capsys.readouterr().out)
    assert code == ExitCode.USAGE_ERROR
    assert doc["error"]["kind"] == "online_required"
    assert fake.requests == []


def test_verify_refuses_a_store_with_defects_without_any_request(
    project: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    edit_references(project, lambda r: [*r, r[0]])
    fake = Fake({})
    code, doc = verify(capsys, fake)
    assert code == ExitCode.USAGE_ERROR
    assert doc["error"]["kind"] == "store_has_defects"
    assert [d["code"] for d in doc["diagnostics"]] == ["SE2005"]
    assert fake.requests == []


def test_verify_options_are_bounded(project: Path) -> None:
    assert main(["refs", "verify", "--online", "--cache", "c", "--max-age", "9999"]) == 2
    assert main(["refs", "verify", "--online", "--cache", "c", "--timeout", "0"]) == 2
    assert main(["refs", "verify", "--online"]) == 2
    assert main(["refs"]) == 2
