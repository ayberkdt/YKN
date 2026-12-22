"""What a recorded pytest run did with every marked test: the run manifest (ADR-0037).

A record says how one test went. It cannot say that another test of the same claim was left
out with ``-k``, was skipped, or stands in a file that no longer imports; a log made by such a
run looks complete. The pytest plugin therefore writes one manifest at the end of a run, as
``runs/RUN-<16 hex>.json`` beside the events, named by its content::

    {"schema": "ykn-run/1",
     "session": "<32 hex>",             the run; every artifact it wrote names it too
     "finished_at": "2026-12-23T10:00:00Z",
     "rootdir": ".",                    where the names below start, seen from the project
     "selection": {"targets": [], "keyword": "", "markers": "", "options": []},
     "collected": {"tests/test_a.py": "sha256:..."},     files it saw whole, as they were
     "not_collected": {"tests/test_b.py": null},         null: it failed; or why it was skipped
     "tests": [{"test": "tests/test_a.py::test_x", "claim_id": "pkg.f#c", "kind": "code_test",
                "subject_revision": "sha256:...", "outcome": "pass", "reason": null,
                "records": {"EV-...": "sha256:..."}}],     each record and its artifact
     "attestation": null}               or the HMAC block of ci_attested records

The outcome is that of the records (``pass``, ``fail``, ``inconclusive``, ``not_run``) or
``deselected``. A manifest supports nothing. It only speaks against a log: a failure it lists
whose record is gone together with its artifact (``SE4019``; with the artifact alone the
audit derives the record again), and a test that is marked for a claim and has no verdict on
the current code (``SE4024``).

Which marked tests there are is read from the runs, not from the test files: a mark can be
added while the tests are collected. A run that saw a file whole tells what is marked in it as
long as the file does not change. So a test of an earlier run is gone when its file is gone, or
when the newest run that saw the present content of the file does not list it. A file whose
present content no run has seen whole may hold a marked test that nothing in the log shows. For
such files the marks that stand in their text are read as well (:mod:`ykn.evidence.marks`).

Standard-library only.
"""

from __future__ import annotations

import json
import re
from collections.abc import Collection, Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Any, Final

from ykn._core.canonical import digest, loads_strict
from ykn.evidence.attestation import AttestationKey, sign, verify
from ykn.evidence.marks import MARKER, WrittenTest, test_files, written_tests
from ykn.evidence.store import MAX_EVENTS, EvidenceLog, artifact_problem, write_once
from ykn.evidence.subject import Digests, file_digests

__all__ = [
    "NO_SELECTION",
    "RUN_SCHEMA",
    "Run",
    "TestFiles",
    "UnseenFile",
    "left_out",
    "lost_failures",
    "read_runs",
    "run_notes",
    "write_run",
]

#: The selection of a run of the whole test suite.
NO_SELECTION: Final[Mapping[str, Any]] = {
    "targets": [],
    "keyword": "",
    "markers": "",
    "options": [],
}

RUN_SCHEMA: Final = "ykn-run/1"
#: What the authentication code of a manifest starts with: no record can pass for one.
RUN_DOMAIN: Final = b"ykn-run-attestation/1\n"
_MAX_BYTES: Final = 1024 * MAX_EVENTS
_FILE: Final = re.compile(r"RUN-[0-9a-f]{16}\.json")
_SESSION: Final = re.compile(r"[0-9a-f]{32}")
_DIGEST: Final = re.compile(r"sha256:[0-9a-f]{64}")
_FIELDS: Final = frozenset(
    {
        "schema",
        "session",
        "finished_at",
        "rootdir",
        "selection",
        "collected",
        "not_collected",
        "tests",
        "attestation",
    }
)
_ROW: Final = frozenset(
    {"test", "claim_id", "kind", "subject_revision", "outcome", "reason", "records"}
)
#: What became of a marked test.
OUTCOMES: Final = ("pass", "fail", "inconclusive", "not_run", "deselected")


@dataclass(frozen=True)
class Run:
    """One manifest whose name matches its content."""

    run_id: str
    path: str
    digest: str
    document: Mapping[str, Any]

    @property
    def session(self) -> str:
        return str(self.document["session"])

    @property
    def finished_at(self) -> str:
        return str(self.document["finished_at"])

    @property
    def tests(self) -> Sequence[Mapping[str, Any]]:
        rows: Sequence[Mapping[str, Any]] = self.document["tests"]
        return rows

    def restriction(self) -> str:
        """What the run was restricted to, or ``""`` for a run of the whole test suite."""
        asked = self.document["selection"]
        said = [*asked["targets"]]
        said += [f"-k {asked['keyword']}"] if asked["keyword"] else []
        said += [f"-m {asked['markers']}"] if asked["markers"] else []
        return " ".join([*said, *asked["options"]])

    def place(self, name: str) -> str | None:
        """A file, a directory or a test of this run as it is called from the project."""
        base = self.document["rootdir"]
        file, mark, rest = name.partition("::")
        return None if base is None else (PurePosixPath(base) / file).as_posix() + mark + rest

    def saw_whole(self, place: str, held: str) -> bool:
        """Whether it collected this file of the project whole while it had this content."""
        base = self.document["rootdir"]
        if base is None or not (base == "." or place.startswith(f"{base}/")):
            return False
        return bool(self.document["collected"].get(place.removeprefix(f"{base}/")) == held)

    def unattested(self, key: AttestationKey | None) -> str | None:
        """Why the manifest is not shown to be that of a CI run, or ``None``."""
        return verify(self.document, key, domain=RUN_DOMAIN)


def _folder(log: EvidenceLog) -> Path:
    return log.directory / "runs"


def _texts(value: object) -> bool:
    return isinstance(value, list) and all(isinstance(v, str) for v in value)


def _inside(value: object) -> bool:
    """Whether this is a directory of the project, or not known (``None``)."""
    if not isinstance(value, str):
        return value is None
    path = PurePosixPath(value)
    return not path.is_absolute() and ".." not in path.parts


def _problem(document: object) -> str | None:
    """Why ``document`` is not a run manifest, or ``None``."""
    if (
        not isinstance(document, dict)
        or document.get("schema") != RUN_SCHEMA
        or set(document) != _FIELDS
    ):
        return f"not a {RUN_SCHEMA} document"
    selection = document["selection"]
    if not isinstance(document["session"], str) or not _SESSION.fullmatch(document["session"]):
        return "session is not 32 hexadecimal digits"
    if (
        not isinstance(selection, dict)
        or set(selection) != set(NO_SELECTION)
        or not _texts(selection["targets"])
        or not _texts(selection["options"])
        or not _texts([selection["keyword"], selection["markers"]])
    ):
        return "selection does not say what was asked for"
    if not isinstance(document["finished_at"], str) or not _inside(document["rootdir"]):
        return "finished_at is no text, or rootdir no directory of the project"
    seen, unseen = document["collected"], document["not_collected"]
    if (
        not isinstance(seen, dict)
        or not isinstance(unseen, dict)
        or not all(_DIGEST.fullmatch(str(v)) for v in seen.values())
        or not all(isinstance(v, str | None) for v in unseen.values())
    ):
        return "collected or not_collected does not name files as it should"
    if not isinstance(document["tests"], list):
        return "tests is not a list"
    for index, row in enumerate(document["tests"]):
        if (
            not isinstance(row, dict)
            or set(row) != _ROW
            or not _texts([row["test"], row["claim_id"], row["kind"]])
            or row["outcome"] not in OUTCOMES
            or not isinstance(row["records"], dict)
            or not all(_DIGEST.fullmatch(str(v)) for v in row["records"].values())
            or not all(isinstance(row[k], str | None) for k in ("subject_revision", "reason"))
        ):
            return f"tests[{index}] is not a row of a test"
    return None


def write_run(log: EvidenceLog, document: Mapping[str, Any], key: AttestationKey | None) -> str:
    """Write a manifest, attested with ``key`` when there is one, and return its id."""
    body = {"schema": RUN_SCHEMA, **document, "attestation": None}
    if key is not None:
        body["attestation"] = sign(body, key, domain=RUN_DOMAIN)
    problem = _problem(body)
    if problem is not None:
        raise ValueError(f"run manifest: {problem}")
    run_id = f"RUN-{digest(body).removeprefix('sha256:')[:16]}"
    text = json.dumps(body, sort_keys=True, ensure_ascii=False, indent=1) + "\n"
    write_once(_folder(log) / f"{run_id}.json", text.encode("utf-8"))
    return run_id


def read_runs(log: EvidenceLog) -> tuple[list[Run], list[tuple[str, str]]]:
    """``(manifests, (path, why it cannot be used) of the others)``, in the order of ids."""
    runs: list[Run] = []
    problems: list[tuple[str, str]] = []
    folder = _folder(log)
    for path in sorted(folder.iterdir()) if folder.is_dir() else ():
        if _FILE.fullmatch(path.name) is None:
            continue
        shown = log._relative(path)
        try:
            if path.is_symlink() or path.stat().st_size > _MAX_BYTES:
                raise ValueError("a symbolic link or too large")
            document = loads_strict(path.read_text(encoding="utf-8"))
            problem = _problem(document)
            if problem is not None:
                raise ValueError(problem)
            own = digest(document)
            if path.stem != f"RUN-{own.removeprefix('sha256:')[:16]}":
                raise ValueError("its name does not match its content")
        except (OSError, ValueError) as exc:
            problems.append((shown, f"the run manifest cannot be used: {exc}"))
            continue
        runs.append(Run(path.stem, shown, own, document))
    return runs, problems


def lost_failures(
    log: EvidenceLog, runs: Iterable[Run], recorded: Collection[str]
) -> list[tuple[str, str]]:
    """``(manifest path, message)`` for every failure that nothing in the log shows any more."""
    out = []
    for run in runs:
        for row in run.tests:
            if row["outcome"] != "fail" or row["subject_revision"] is None:
                continue
            gone = [
                record
                for record, artifact in row["records"].items()
                if record not in recorded
                and artifact_problem(log.root, log.artifact_uri(artifact), artifact) is not None
            ]
            if gone or not row["records"]:
                what = f"its record {gone[0]} is gone" if gone else "it was never recorded"
                out.append((run.path, f"{row['test']} failed for {row['claim_id']} and {what}"))
    return out


@dataclass(frozen=True)
class UnseenFile:
    """A test file whose present content no run saw whole."""

    file: str
    path: str  # what says so: the newest manifest that knows the file, or the file itself
    what: str
    #: The claims that some run found a test of this file marked for.
    claims: frozenset[str]
    #: Whether it may well hold a marked test: it had one, it failed, or its text names the marker.
    marked: bool


class TestFiles:
    """The test files that the ``runs`` know or that name the marker, as they are now.

    Tests and files are called as they are from the project, whatever directory a run started in.
    """

    __test__ = False  # its name is no reason for pytest to collect it

    def __init__(self, runs: Iterable[Run], root: Path, known: Digests | None = None) -> None:
        self._runs = sorted(runs, key=lambda run: run.finished_at)
        self._root = root
        self._known: Digests = {} if known is None else known
        self._now: dict[str, str | None] = {}
        self._witnesses: dict[str, Run | None] = {}
        self._written, self._computed = written_tests(root)
        self._rows = {
            run.run_id: [
                {**row, "test": place, "file": place.partition("::")[0]}
                for row in run.tests
                if (place := run.place(str(row["test"]))) is not None
            ]
            for run in self._runs
        }

    def _digest(self, file: str) -> str | None:
        """What the file holds now; ``""`` when it is gone, ``None`` when that cannot be told."""
        if file not in self._now:
            found = file_digests(self._root, [file], self._known)
            gone = "" if not (self._root / file).exists() else None
            self._now[file] = gone if found is None else found[file]
        return self._now[file]

    def _witness(self, file: str) -> Run | None:
        """The newest run that saw the present content of a file whole."""
        if file not in self._witnesses:
            now = self._digest(file)
            seen = (run for run in reversed(self._runs) if now and run.saw_whole(file, now))
            self._witnesses[file] = next(seen, None)
        return self._witnesses[file]

    def named(self, tests: Iterable[str]) -> set[str]:
        """The tests of records, which a run calls as they are from where it started."""
        starts = {run.document["rootdir"]: run for run in self._runs}
        return {*tests, *(p for run in starts.values() for t in tests if (p := run.place(t)))}

    def marked_tests(self) -> dict[str, list[Mapping[str, Any]]]:
        """The rows of every claim, the oldest run first, without the tests that are gone."""
        names = {
            run_id: {(row["test"], row["claim_id"]) for row in rows}
            for run_id, rows in self._rows.items()
        }
        out: dict[str, list[Mapping[str, Any]]] = {}
        for run in self._runs:
            for row in self._rows[run.run_id]:
                if self._digest(row["file"]) == "":
                    continue
                witness = self._witness(row["file"])
                if witness is None or (row["test"], row["claim_id"]) in names[witness.run_id]:
                    out.setdefault(str(row["claim_id"]), []).append(row)
        return out

    def never_recorded(self) -> dict[str, list[WrittenTest]]:
        """The tests of every claim that only their text marks for it: no run has had them."""
        had = {
            (str(row["test"]).partition("[")[0], row["claim_id"])
            for rows in self._rows.values()
            for row in rows
        }
        out: dict[str, list[WrittenTest]] = {}
        for test in self._written:
            if (test.test, test.claim_id) not in had and self._witness(test.file) is None:
                out.setdefault(test.claim_id, []).append(test)
        return out

    def unseen(self) -> list[UnseenFile]:
        """The files that may hold a marked test which nothing in the log names."""
        newest: dict[str, tuple[Run, bool, str | None]] = {}  # with whether the run lacked it
        claims: dict[str, set[str]] = {}
        for run in self._runs:
            for row in self._rows[run.run_id]:
                newest[row["file"]] = (run, False, None)
                claims.setdefault(row["file"], set()).add(str(row["claim_id"]))
            for name, reason in run.document["not_collected"].items():
                if (place := run.place(name)) is not None:
                    newest[place] = (run, True, reason)
        out = []
        for place, (run, lacked, reason) in newest.items():
            files = [file for file in self._files(place) if self._open(file)]
            if not files:
                continue
            named = frozenset(claim for file in files for claim in claims.get(file, ()))
            shown = "the test session" if place == "." else place
            what, marked = f"no run has collected {shown} whole as it is now", True
            if lacked and reason is None:
                what = f"{shown} could not be collected"
            elif lacked:
                what = f"{shown} was skipped as a whole ({reason})"
                texts = ((self._root / file).read_text("utf-8", "replace") for file in files)
                marked = bool(named) or any(MARKER in text for text in texts)
            out.append(UnseenFile(shown, run.path, what, named, marked))
        for file in self._computed:
            if file not in newest and self._open(file):
                what = f"no run has collected {file}"
                out.append(UnseenFile(file, file, what, frozenset(), True))
        return sorted(out, key=lambda unseen: (unseen.file, unseen.path))

    def _files(self, place: str) -> list[str]:
        """The file itself, or the test files of a directory whose conftest failed or skipped."""
        path = self._root / place
        if not path.is_dir():
            return [place]
        return [file.relative_to(self._root).as_posix() for file in test_files(path)]

    def _open(self, file: str) -> bool:
        """Whether the file is there, can be read, and no run saw its present content whole."""
        return bool(self._digest(file)) and self._witness(file) is None


def left_out(
    rows: Iterable[Mapping[str, Any]],
    current: str | None,
    judged: Collection[str],
    written: Iterable[WrittenTest] = (),
) -> list[dict[str, Any]]:
    """The tests of a claim that have no verdict on the current code.

    ``rows`` are those of the runs, ``written`` the tests that no run has had, and ``judged``
    names the tests that have a verdict. A test that one run left out and another ran is not
    left out: a suite may be split over several runs.
    """
    if current is None:
        return []
    here: list[Mapping[str, Any]] = []
    elsewhere: list[Mapping[str, Any]] = []
    for row in rows:
        (here if row["subject_revision"] == current else elsewhere).append(row)
    named = {row["test"] for row in here}
    old = [(row["test"], row["kind"]) for row in elsewhere if row["test"] not in named]
    found: dict[str, dict[str, Any]] = {
        str(test): {"test": test, "kind": kind, "outcome": "not_run", "reason": reason}
        for tests, reason in (
            ([(t.test, t.kind) for t in written], "no recorded run had it"),
            (old, "its last recorded run was on other code"),
        )
        for test, kind in tests
    }
    found |= {
        str(row["test"]): {k: row[k] for k in ("test", "kind", "outcome", "reason")}
        for row in here
        # a verdict without its record is no matter of this list: the log reports a lost failure
        if row["outcome"] not in ("pass", "fail")
    }
    return [found[test] for test in sorted(found.keys() - set(judged))]


def run_notes(
    runs: Sequence[Run],
    sessions: Mapping[str | None, int],
    key: AttestationKey | None,
    skipped: Iterable[UnseenFile] = (),
) -> Iterator[str]:
    """What the manifests of a log leave unknown.

    ``sessions`` counts the records of each run; ``skipped`` are test files that were skipped as
    a whole and do not look as if they held a marked test.
    """
    known = {run.session for run in runs}
    silent = sum(count for session, count in sessions.items() if session not in known)
    if silent:
        yield (
            f"{silent} record(s) come from a run that left no manifest (it was stopped, an older "
            "plugin made it, or the manifest was deleted): which marked tests it left out is not "
            "known"
        )
    asked = sorted({run.restriction() for run in runs})
    if asked and "" not in asked:
        yield (
            "no recorded run was one of the whole test suite "
            f"({'; '.join(asked[:3])}{'; ...' if len(asked) > 3 else ''}): marked tests "
            "elsewhere are not known"
        )
    away = [unseen.what for unseen in skipped]
    if away:
        yield (
            f"{'; '.join(away[:3])}{f' and {len(away) - 3} more' if len(away) > 3 else ''}: a test "
            "that a conftest marks for a claim there has no verdict"
        )
    unsigned = sum(run.unattested(key) is not None for run in runs)
    if unsigned:
        yield f"{unsigned} run manifest(s) are not attested, so a test could be missing in them"
