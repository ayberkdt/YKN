"""What a recorded pytest run did with every marked test: the run manifest (ADR-0037).

A record says how one test went. It cannot say that another test of the same claim was left
out with ``-k``, was skipped, or stands in a file that no longer imports; a log made by such a
run looks complete. The pytest plugin therefore writes one manifest at the end of a run, as
``runs/RUN-<16 hex>.json`` beside the events, named by its content::

    {"schema": "ykn-run/1",
     "session": "<32 hex>",             the run; every artifact it wrote names it too
     "finished_at": "2026-12-23T10:00:00Z",
     "selection": {"targets": [], "keyword": "", "markers": ""},   what was asked for
     "not_collected": ["tests/test_b.py"],     files whose tests could not be collected
     "tests": [{"test": "tests/test_a.py::test_x", "claim_id": "pkg.f#c", "kind": "code_test",
                "subject_revision": "sha256:...", "outcome": "pass", "reason": null,
                "records": {"EV-...": "sha256:..."}}],     each record and its artifact
     "attestation": null}               or the HMAC block of ci_attested records

The outcome is that of the records (``pass``, ``fail``, ``inconclusive``, ``not_run``) or
``deselected``. A manifest supports nothing. It only speaks against a log: a failure it lists
whose record is gone together with its artifact (``SE4019``; with the artifact alone the
audit derives the record again), and a test that is marked for a claim and has no verdict on
the current code (``SE4024``).

Standard-library only.
"""

from __future__ import annotations

import json
import re
from collections.abc import Collection, Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Final

from ykn._core.canonical import digest, loads_strict
from ykn.evidence.attestation import AttestationKey, sign, verify
from ykn.evidence.store import MAX_EVENTS, EvidenceLog, artifact_problem, write_once

__all__ = [
    "RUN_SCHEMA",
    "Run",
    "left_out",
    "lost_failures",
    "marked_tests",
    "not_collected",
    "read_runs",
    "run_notes",
    "write_run",
]

RUN_SCHEMA: Final = "ykn-run/1"
#: What the authentication code of a manifest starts with: no record can pass for one.
RUN_DOMAIN: Final = b"ykn-run-attestation/1\n"
_MAX_BYTES: Final = 1024 * MAX_EVENTS
_FILE: Final = re.compile(r"RUN-[0-9a-f]{16}\.json")
_SESSION: Final = re.compile(r"[0-9a-f]{32}")
_DIGEST: Final = re.compile(r"sha256:[0-9a-f]{64}")
_FIELDS: Final = frozenset(
    {"schema", "session", "finished_at", "selection", "not_collected", "tests", "attestation"}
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
        return " ".join(said)

    def unattested(self, key: AttestationKey | None) -> str | None:
        """Why the manifest is not shown to be that of a CI run, or ``None``."""
        return verify(self.document, key, domain=RUN_DOMAIN)


def _folder(log: EvidenceLog) -> Path:
    return log.directory / "runs"


def _texts(value: object) -> bool:
    return isinstance(value, list) and all(isinstance(v, str) for v in value)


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
        or set(selection) != {"targets", "keyword", "markers"}
        or not _texts(selection["targets"])
        or not _texts([selection["keyword"], selection["markers"]])
    ):
        return "selection does not say what was asked for"
    if not _texts(document["not_collected"]) or not isinstance(document["finished_at"], str):
        return "not_collected is no list of files, or finished_at no text"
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


def _last_whole(runs: Iterable[Run]) -> Run | None:
    """The newest run of the whole test suite in which every file could be collected."""
    whole = [r for r in runs if not r.restriction() and not r.document["not_collected"]]
    return max(whole, key=lambda run: run.finished_at, default=None)


def marked_tests(runs: Sequence[Run]) -> dict[str, list[Mapping[str, Any]]]:
    """The rows of every claim, the oldest run first, without the tests that are gone.

    A later run of the whole suite that does not list a test shows that it no longer exists.
    """
    last = _last_whole(runs)
    there = {(row["test"], row["claim_id"]) for row in last.tests} if last is not None else set()
    out: dict[str, list[Mapping[str, Any]]] = {}
    for run in sorted(runs, key=lambda run: run.finished_at):
        old = last is not None and run.finished_at < last.finished_at
        for row in run.tests:
            if not old or (row["test"], row["claim_id"]) in there:
                out.setdefault(str(row["claim_id"]), []).append(row)
    return out


def left_out(
    rows: Iterable[Mapping[str, Any]], current: str | None, judged: Collection[str]
) -> list[dict[str, Any]]:
    """The tests among the ``rows`` of a claim that have no verdict on the current code.

    ``judged`` are the tests that have one. A test that one run left out and another ran is
    not left out: a suite may be split over several runs.
    """
    if current is None:
        return []
    found = {
        str(row["test"]): {k: row[k] for k in ("test", "kind", "outcome", "reason")}
        for row in rows
        # a verdict without its record is no matter of this list: the log reports a lost failure
        if row["subject_revision"] == current and row["outcome"] not in ("pass", "fail")
    }
    return [found[test] for test in sorted(found.keys() - set(judged))]


def not_collected(runs: Sequence[Run]) -> list[tuple[str, str]]:
    """``(manifest path, file)`` of the files whose marked tests no run has shown since."""
    broken: dict[str, Run] = {}
    shown: dict[str, str] = {}  # when a run last collected the file
    for run in sorted(runs, key=lambda run: run.finished_at):
        broken |= dict.fromkeys(run.document["not_collected"], run)
        for row in run.tests:
            shown[str(row["test"]).partition("::")[0]] = run.finished_at
    last = _last_whole(runs)
    return sorted(
        (run.path, file)
        for file, run in broken.items()
        if max(shown.get(file, ""), last.finished_at if last else "") < run.finished_at
    )


def run_notes(
    runs: Sequence[Run], sessions: Mapping[str | None, int], key: AttestationKey | None
) -> Iterator[str]:
    """What the manifests of a log leave unknown; ``sessions`` counts the records of each run."""
    known = {run.session for run in runs}
    silent = sum(count for session, count in sessions.items() if session not in known)
    if silent:
        yield (
            f"{silent} record(s) come from a run that left no manifest (it was stopped, an older "
            "plugin made it, or the manifest was deleted): which marked tests it left out is not "
            "known"
        )
    last = _last_whole(runs)
    if runs and last is None:
        asked = sorted({run.restriction() for run in runs} - {""})
        if asked:
            yield (
                "no recorded run was one of the whole test suite "
                f"({'; '.join(asked[:3])}{'; ...' if len(asked) > 3 else ''}): marked tests "
                "elsewhere are not known"
            )
    unsigned = sum(run.unattested(key) is not None for run in runs)
    if unsigned:
        yield f"{unsigned} run manifest(s) are not attested, so a test could be missing in them"
