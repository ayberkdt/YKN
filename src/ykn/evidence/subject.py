"""The subject revision of a method: what evidence must have been recorded against.

``subject_revision`` (provenance/04_evidence.md, SSS-PRV-006) is compared with
the revision of the code asked about; a difference makes the evidence
``stale``. For a method in the static catalog the revision is the digest of

* the ``method_id``,
* the contract ``revision`` (an integer that grows when the meaning of the
  contract changes),
* the bytes of any explicit project-relative ``x_dependency_files`` (including
  helpers, verification sources and the registered test implementations), and
* every implementation's ``symbol``, ``backend`` and ``source_digest`` (the
  AST digest the scanner records, insensitive to layout and comments),

so both a version change (a new contract revision) and a digest change (edited
code) turn earlier evidence stale.

With ``static-dependencies = true`` in ``[tool.ykn]`` (default ``false``) the
body also holds, for every implementation symbol, its static call closure
(:class:`ykn.catalog.calls.CallIndex`): the AST digest of each project
function, method, class and module-level value it may reach, and whether the
closure was found and cut short. An edited private helper then turns the
evidence of every method that calls it stale, without a hand-written
``x_dependency_files`` list; the two are combined when both are present.
Unresolved calls (callbacks, dynamic lookups) do not enter the digest, so the
revision stays deterministic; :func:`closure_notes` reports them. The key is
off by default because turning it on changes every subject revision, which
makes all earlier evidence stale. The pytest plugin, the audit and the
revalidation graph build the index with :func:`static_index` from the same
inputs, so they compute the same revision. A method with an implementation whose
source digest is unknown (a sidecar-only declaration) has no subject revision:
its evidence can never be ``applicable``, only ``unknown``.

The test that produced a record is not part of the method's subject revision
(one method has many tests, and a record must not go stale when an unrelated
test changes). It is part of the record's own revision instead: the pytest
plugin writes the path and digest of the test module into the run artifact
(:func:`ykn.evidence.runs.run_test_file`), and the audit compares them with
the file as it is now, through :func:`file_digests`; a changed or missing test
file makes the record ``stale`` (``SE4002``).
"""

from __future__ import annotations

import hashlib
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from ykn._core.canonical import digest
from ykn._core.config import ConfigError, ProjectConfig, project_path
from ykn.catalog.build import Inputs
from ykn.catalog.calls import CallIndex

__all__ = [
    "Digests",
    "closure_notes",
    "code_of",
    "file_digests",
    "implementations",
    "static_index",
    "subject_revision",
]

#: Unresolved reasons listed per method by :func:`closure_notes`; the rest are counted.
MAX_NOTED_REASONS = 5
#: The digest and the size of files of one project root that one run has read already.
Digests = dict[str, tuple[str, int]]


def _file_digest(root: Path, name: str, most: int) -> tuple[str, int] | None:
    """The digest and size of one plain project file of at most ``most`` bytes, or ``None``."""
    try:
        path = project_path(root, name)
        if not path.is_file() or path.relative_to(root).as_posix() != name:
            return None
        for part in [path, *path.parents]:
            if part == root:
                break
            if part.is_symlink() or getattr(part.lstat(), "st_file_attributes", 0) & 0x400:
                return None
        with path.open("rb") as stream:
            data = stream.read(most + 1)
    except (ConfigError, OSError, RuntimeError, ValueError):
        return None
    if len(data) > most:
        return None
    return "sha256:" + hashlib.sha256(data).hexdigest(), len(data)


def file_digests(
    root: Path, files: list[str], known: Digests | None = None
) -> dict[str, str] | None:
    """``{path: "sha256:..."}`` for project-relative POSIX ``files``, or ``None``.

    ``None`` when a name is not a plain project-relative path, the file is
    missing, a symbolic link or junction is on the way, or the files together
    exceed 32 MiB. A run that asks about the same files many times passes its own ``known``,
    so that each is read once and the whole run judges one state of it.
    """
    # Bound the total work requested by a single, possibly untrusted sidecar.
    remaining = 32 * 1024 * 1024
    result: dict[str, str] = {}
    for name in files:
        if not isinstance(name, str) or ":" in name or "\\" in name or name in result:
            return None
        found = known.get(name) if known is not None else None
        if found is None:
            found = _file_digest(root, name, remaining)
        if found is None or found[1] > remaining:
            return None
        if known is not None:
            known[name] = found
        remaining -= found[1]
        result[name] = found[0]
    return result


def static_index(config: ProjectConfig, inputs: Inputs) -> CallIndex | None:
    """The call index of the project when ``static-dependencies`` is on, else ``None``.

    ``inputs`` are those of :func:`ykn.catalog.build.collect_inputs` for ``config``.
    """
    if not config.static_dependencies:
        return None
    return CallIndex(inputs.sources, decorator_modules=inputs.settings["decorator_modules"])


def implementations(entry: Mapping[str, Any]) -> list[str]:
    """The import names of the functions and classes that a method is."""
    spec = entry.get("spec")
    items = spec.get("implementations") if isinstance(spec, Mapping) else None
    if not isinstance(items, list):
        return []
    found = {i.get("symbol") for i in items if isinstance(i, Mapping)}
    return sorted(s for s in found if isinstance(s, str))


def code_of(entry: Mapping[str, Any], calls: CallIndex | None = None) -> tuple[str, ...]:
    """The import names of the code that the revision of a method covers."""
    symbols = implementations(entry)
    reached = [m.symbol for s in symbols for m in calls.closure(s).members] if calls else []
    return tuple(dict.fromkeys([*symbols, *reached]))


def closure_notes(entry: Mapping[str, Any], calls: CallIndex) -> list[str]:
    """One line per implementation whose static closure is incomplete (none when complete)."""
    out = []
    for symbol in implementations(entry):
        closure = calls.closure(symbol)
        if closure.complete:
            continue
        reasons = closure.reasons()
        shown = "; ".join(reasons[:MAX_NOTED_REASONS])
        more = len(reasons) - MAX_NOTED_REASONS
        tail = f"; and {more} more" if more > 0 else ""
        out.append(
            f"static dependencies of {entry.get('method_id')} ({symbol}) are incomplete, "
            f"{len(closure.members)} member(s): {shown}{tail}"
        )
    return out


def subject_revision(
    entry: Mapping[str, Any],
    *,
    root: Path | None = None,
    calls: CallIndex | None = None,
    known: Digests | None = None,
) -> str | None:
    """The subject revision of the catalog ``entry`` of a method, or ``None`` (module notes).

    With ``calls`` (see :func:`static_index`) the static call closure of every
    implementation symbol is part of the revision. ``known``: see :func:`file_digests`.
    """
    spec = entry.get("spec")
    if not isinstance(spec, Mapping):
        return None
    implementations = spec.get("implementations")
    if not isinstance(implementations, list) or not implementations:
        return None
    parts: list[list[str]] = []
    for item in implementations:
        if not isinstance(item, Mapping):
            return None
        fields = [item.get("symbol"), item.get("backend"), item.get("source_digest")]
        if not all(isinstance(f, str) for f in fields):
            return None
        parts.append([str(f) for f in fields])
    revision = spec.get("revision")
    if not isinstance(revision, int) or isinstance(revision, bool):
        return None
    body = {
        "method_id": entry.get("method_id"),
        "revision": revision,
        "implementations": sorted(parts),
    }
    files = spec.get("x_dependency_files", [])
    if not isinstance(files, list) or len(files) > 256:
        return None
    if files:
        if root is None or (dependencies := file_digests(root, files, known)) is None:
            return None
        body["dependencies"] = dependencies
    if calls is not None:
        symbols = sorted({p[0] for p in parts})
        body["static_dependencies"] = {s: calls.closure(s).revision_body() for s in symbols}
    return digest(body)
