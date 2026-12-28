"""What an editor shows of a project: remarks at functions and at the lines of a theory (ADR-0053).

:class:`Looker` looks at the saved files of a project and keeps what does not change between two
looks, because a proof takes longer than an editor waits. What it finds is a :class:`View`: for
each file the lines that have something to say. :mod:`ykn.servers.lsp` brings that to the editor.

Nothing is run and nothing is written. Everything that is said here is said by a command too:
``ykn test --no-run``, ``ykn theory check``, ``ykn theory code`` and ``ykn read``.
"""

from __future__ import annotations

import hashlib
import re
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any, Final

from ykn._core.config import ConfigError, ProjectConfig
from ykn._core.errors import SchemaError
from ykn._core.text import in_words
from ykn.catalog.build import collect_inputs, guess_roots
from ykn.chain.code import Computed, Links
from ykn.evidence.audit import AuditIncomplete, run_audit
from ykn.evidence.subject import implementations
from ykn.reading.docs import Documented, of_function
from ykn.reading.function import LENGTHS, Reading, read
from ykn.reading.project import Sources
from ykn.reading.together import Together
from ykn.reading.values import Unreadable
from ykn.reporting.progress import Row, rows
from ykn.reporting.summary import plain_text
from ykn.reporting.theory import check_theory
from ykn.theory.document import Theory, loads, theory_files
from ykn.theory.polynomials import TooLarge
from ykn.theory.study import Study

__all__ = ["Looker", "Remark", "View", "about_function", "about_theory", "mistakes"]

ERROR: Final = "error"
WARNING: Final = "warning"
INFORMATION: Final = "information"

_SIGNS: Final = {"shown": "✓", "hole": "○", "fails": "✗", "asks": "?"}
_MOST_TEXT: Final = 140
_MOST_CLAIMS: Final = 3
_MOST_LINES: Final = 12
#: At how many inputs a docstring is held against the code while somebody waits.
_QUICK: Final = 2000
_IN_DETAIL: Final = {
    "same": "",
    "near": ", but for the digits of a constant",
    "units": " in other units",
}
_WHERE: Final = re.compile(
    r"^(?:SE\d+: )?.*?: (?P<table>quantities|assumptions|results|code)"
    r"(?:\.(?P<name>[^.:\s]+))?(?:\.(?P<key>\w+))?:? (?P<text>.*)$",
    re.S,
)
_AT_LINE: Final = re.compile(r" \(at line (\d+), column (\d+)\)$")
_HEADER: Final = re.compile(r"^\s*\[\s*(\w+)(?:\s*\.\s*[\"']?([\w-]+)[\"']?)?\s*\]")


@dataclass(frozen=True, slots=True)
class Remark:
    """Something to say at a line; without a severity it stands above the line as a note."""

    line: int  # the first is 1
    text: str
    severity: str = ""


@dataclass(frozen=True)
class View:
    """What there is to say about the saved files, by their paths from the root of the project."""

    root: Path
    sources: Sources
    notes: Mapping[str, tuple[Remark, ...]]
    findings: Mapping[str, tuple[Remark, ...]]
    #: By the import name of a function: the claims about it, and what theories say of it.
    claims: Mapping[str, tuple[Row, ...]]
    computed: Mapping[str, tuple[Computed, ...]]
    #: By the path of a theory: the answer of ``ykn theory check``.
    checked: Mapping[str, Mapping[str, Any]]


@dataclass
class _Seen:
    """What was read from the files for one look."""

    root: Path
    sources: Sources
    claims: Mapping[str, Sequence[Row]]
    #: By its path: a theory with its text, or the mistake that stops it from being read.
    theories: dict[str, tuple[str, Theory]] = field(default_factory=dict)
    unread: dict[str, Remark] = field(default_factory=dict)


@dataclass
class Looker:
    """Looks at a project again and again, and keeps what was derived from the same text."""

    config: ProjectConfig
    #: By the path and the text of a theory: what was found, or why it is too large.
    _checked: dict[str, dict[str, Any] | str] = field(default_factory=dict)
    #: By that and the state of the code: what its functions compute.
    _linked: dict[tuple[str, str], list[Computed]] = field(default_factory=dict)

    def look(self) -> View:
        """What the saved files say now."""
        *_, last = self.looks()
        return last

    def looks(self) -> Iterator[View]:
        """What can be said at once, then all there is: to check a theory takes some seconds."""
        config = self.config
        config = config if config.roots else replace(config, roots=(*guess_roots(config.root),))
        inputs = collect_inputs(config)
        sources = Sources.of(config, inputs)
        catalog = inputs.build().catalog
        methods = {} if catalog is None else {m["method_id"]: m for m in catalog["methods"]}
        state = hashlib.sha256()
        for source in inputs.sources:
            state.update(f"{source.path}\0{source.size}\0".encode("utf-8", "replace"))
            state.update(source.data or b"")
        seen = _Seen(config.root.resolve(), sources, self._claims(config, methods))
        for path in self._theories(config):
            where = path.relative_to(seen.root).as_posix()
            try:
                text = path.read_text(encoding="utf-8")
                seen.theories[where] = text, loads(text, where)
            except (OSError, UnicodeDecodeError):
                continue
            except (SchemaError, TooLarge) as error:
                seen.unread[where] = _placed(text, str(error))
        keys = {where: f"{where}\0{text}" for where, (text, _) in seen.theories.items()}
        links = {w: (keys[w], state.hexdigest()) for w, (_, t) in seen.theories.items() if t.code}
        if not (
            self._checked.keys() >= {*keys.values()} and self._linked.keys() >= {*links.values()}
        ):
            yield self._view(seen, keys, links)
        for where, (_, theory) in seen.theories.items():
            if (key := keys[where]) not in self._checked:
                try:
                    self._checked[key] = check_theory(Study(theory))[0]
                except TooLarge as error:
                    self._checked[key] = str(error)
            if where in links and links[where] not in self._linked:
                self._linked[links[where]] = Links(sources, theory).every()
        self._checked = {key: self._checked[key] for key in keys.values()}
        self._linked = {key: self._linked[key] for key in links.values()}
        yield self._view(seen, keys, links)

    def _view(
        self, seen: _Seen, keys: Mapping[str, str], links: Mapping[str, tuple[str, str]]
    ) -> View:
        """What is known by now, at its lines."""
        findings = {where: [remark] for where, remark in seen.unread.items()}
        checked: dict[str, Mapping[str, Any]] = {}
        computed: dict[str, list[Computed]] = {}
        for where, (text, _) in seen.theories.items():
            found = self._checked.get(keys[where])
            linked = self._linked.get(links[where], ()) if where in links else ()
            if isinstance(found, str):
                findings[where] = [Remark(1, found, WARNING)]
            elif found is not None:
                checked[where] = found
                findings[where] = _of_theory(text, found)
            findings.setdefault(where, []).extend(_of_links(text, linked))
            for one in linked:
                computed.setdefault(one.symbol, []).append(one)
        notes: dict[str, list[Remark]] = {}
        for function in seen.sources.functions:
            about = seen.claims.get(function.symbol, ()), computed.get(function.symbol, ())
            said = [Remark(function.line, text) for text in _over(*about)]
            notes.setdefault(function.path, []).extend(said)
            against = [Remark(function.line, text, ERROR) for text in _against(*about)]
            findings.setdefault(function.path, []).extend(against)
        return View(
            seen.root,
            seen.sources,
            {path: tuple(own) for path, own in notes.items() if own},
            {path: tuple(own) for path, own in findings.items() if own},
            {symbol: tuple(own) for symbol, own in seen.claims.items()},
            {symbol: tuple(own) for symbol, own in computed.items()},
            checked,
        )

    @staticmethod
    def _theories(config: ProjectConfig) -> list[Path]:
        try:
            paths = [path.resolve() for path in theory_files(config)]
        except ConfigError:
            return []
        return [path for path in paths if path.is_relative_to(config.root.resolve())]

    @staticmethod
    def _claims(
        config: ProjectConfig, methods: Mapping[str, Mapping[str, Any]]
    ) -> dict[str, list[Row]]:
        """The claims about each function; none when the project keeps none, or in a bad state."""
        if config.source is None or not config.declared:
            return {}
        try:
            report = run_audit(config)
        except (AuditIncomplete, ConfigError):
            return {}
        out: dict[str, list[Row]] = {}
        for row in rows(report.claims):
            entry = methods.get(row.claim_id.partition("#")[0])
            for symbol in () if entry is None else implementations(entry):
                out.setdefault(symbol, []).append(row)
        return out


# --- at functions --------------------------------------------------------------------------------


def _short(text: str) -> str:
    text = plain_text(text)
    return text if len(text) <= _MOST_TEXT else f"{text[: _MOST_TEXT - 3]}..."


def _over(claims: Sequence[Row], computed: Sequence[Computed]) -> list[str]:
    """The notes above a function."""
    said = [f"{_gives(one)}: {_state(one)}" for one in computed]
    if len(claims) <= _MOST_CLAIMS:
        said += [f"{_SIGNS[r.mark]} {r.claim['proposition']}: {_lower(r.sentence)}" for r in claims]
    else:
        shown = sum(row.mark == "shown" for row in claims)
        said.append(f"{len(claims)} claims, {shown} of them shown")
    return [_short(text) for text in said]


def _against(claims: Sequence[Row], computed: Sequence[Computed]) -> list[str]:
    said = [
        f"{row.claim['proposition']}: {row.then or row.sentence}"
        for row in claims
        if row.mark == "fails"
    ]
    return said + [
        f"{_gives(one)}: {_state(one)}. {_example(one)}"
        for one in computed
        if one.verdict == "differs"
    ]


def _lower(sentence: str) -> str:
    return sentence[:1].lower() + sentence[1:].rstrip(".")


def _gives(one: Computed) -> str:
    return f"gives {', '.join(one.link.typed)} of {one.theory.where.rpartition('/')[2]}"


def _state(one: Computed) -> str:
    if one.verdict == "follows":
        way = one.ways[0] if one.ways else ()
        relies = f", as long as {', '.join(one.relies)} does" if one.relies else ""
        return f"follows from {', '.join(way) or 'the definitions'}{relies}"
    return {
        "differs": "it computes something else",
        "agrees": "agrees at every point that was tried, not derived",
        "open": "not decided",
        "unread": f"not read: {one.reason}",
        "missing": "there is no such function",
    }[one.verdict]


def _example(one: Computed) -> str:
    """Numbers for which the function gives something else than the theory says."""
    for statement in one.statements:
        if (found := statement.example) is not None:
            at = ", ".join(f"{name} = {value}" for name, value in found.values)
            return f"At {at} it gives {found.code}, and the theory says {found.theory}."
    return one.reason


# --- at the lines of a theory --------------------------------------------------------------------


def _line_of(text: str, table: str, name: str | None = None, key: str | None = None) -> int:
    """The line of a table, of an entry in it or of a key of that entry; 1 when there is none."""
    at, inside, own = 0, False, False
    for number, line in enumerate(text.splitlines(), start=1):
        if (header := _HEADER.match(line)) is not None:
            inside = header[1] == table
            own = inside and header[2] == name and name is not None
            if inside and (name is None or own):
                at = at or number
            continue
        head = line.partition("=")[0].strip().strip("\"'")
        if inside and not own and name is not None and head == name:
            return number
        if own and key is not None and head == key:
            return number
    return at or 1


def _placed(text: str, message: str) -> Remark:
    """A mistake that stops a theory from being read, at the line that it speaks of."""
    if (at := _AT_LINE.search(message)) is not None:
        said = message[: at.start()].rpartition(".toml: ")[2]
        return Remark(int(at[1]), said, ERROR)
    if (found := _WHERE.match(message)) is not None:
        line = _line_of(text, found["table"], found["name"], found["key"])
        return Remark(line, found["text"], ERROR)
    return Remark(1, message.rpartition(".toml: ")[2], ERROR)


def mistakes(text: str) -> list[Remark]:
    """What stops a theory from being read, while it is written; nothing is derived for it."""
    try:
        loads(text, "x.theory.toml")
    except (SchemaError, TooLarge) as error:
        return [_placed(text, str(error))]
    return []


def _of_theory(text: str, checked: Mapping[str, Any]) -> list[Remark]:
    out = []
    for way in checked["together"]["contradictions"]:
        said = f"these assumptions cannot all hold: {', '.join(way) or 'the definitions'}"
        out.append(Remark(_line_of(text, "assumptions", way[0] if way else None), said, ERROR))
    for unit in checked["units"]:
        entry, _, said = unit.partition(": ")
        table, _, name = entry.partition(".")  # such as results.energy
        line = _line_of(text, table, name, "says")
        out.append(Remark(line, f"units do not fit: {said}", ERROR))
    for row in checked["results"]:
        line = _line_of(text, "results", row["result"], "says")
        if row["verdict"] == "fails":
            model = ", ".join(f"{n} = {v}" for n, v in (row["model"] or {}).items())
            said = "it does not follow from the assumptions" + (f": {model}" if model else "")
            out.append(Remark(line, said, ERROR))
        elif row["verdict"] == "not derivable":
            out.append(Remark(line, "it is not shown: no derivation was found", WARNING))
        elif row["verdict"] == "unknown":
            out.append(Remark(line, "it is open: the search ended first", INFORMATION))
    rows = checked["results"]
    if rows and all(row["verdict"] == "derived" for row in rows):
        for name in checked["idle"]:
            line = _line_of(text, "assumptions", name)
            out.append(Remark(line, f"no result needs {name}", INFORMATION))
    return out


def _of_links(text: str, linked: Sequence[Computed]) -> list[Remark]:
    kinds = {"differs": ERROR, "missing": ERROR, "agrees": INFORMATION, "open": INFORMATION}
    kinds["unread"] = INFORMATION
    out = []
    for one in linked:
        if one.verdict in kinds:
            said = f"{one.link.function}: {_state(one)}"
            said += f". {_example(one)}" if one.verdict == "differs" else ""
            line = _line_of(text, "code", one.link.name)
            out.append(Remark(line, said, kinds[one.verdict]))
    return out


# --- under the pointer ---------------------------------------------------------------------------


def about_function(view: View, path: str, line: int, word: str) -> str | None:
    """What a function computes and what is known of it, in Markdown.

    ``word`` is the name under the pointer, with the dots before it; the function that is defined
    at this line comes first.
    """
    here = [f for f in view.sources.functions if f.path == path and f.line == line]
    if here and word == here[0].name.rpartition(".")[2]:
        symbol = here[0].symbol
    else:
        try:
            symbol = view.sources.find(word)
        except LookupError:
            return None
    lines = [f"**{symbol}**", ""]
    try:
        reading = read(view.sources.index, symbol, lengths=LENGTHS)
    except Unreadable as error:
        lines.append(f"YKN reads no formula here: {plain_text(error.reason)}.")
        lines += _of_docstring(of_function(view.sources.index, symbol, work=_QUICK))
    else:
        if reading.lengthened:
            lines += [
                f"Read for {reading.for_lengths}, which the source leaves open:",
                "",
            ]
        lines += ["```", *_formulas(reading), "```"]
        lines += _of_docstring(of_function(view.sources.index, symbol, work=_QUICK))
    said = [f"{_gives(one)}: {_state(one)}" for one in view.computed.get(symbol, ())]
    for row in view.claims.get(symbol, ()):
        said.append(f"{_SIGNS[row.mark]} {row.claim['proposition']}. {row.sentence}")
        said += [f"next: {row.then}"] if row.then else []
    lines += ["", *(f"- {_literal(text)}" for text in said)] if said else []
    return "\n".join(lines)


def _of_docstring(found: Documented | None) -> list[str]:
    """Whether the formula in the docstring is what the code computes, where that is known."""
    if found is None:
        return []
    if found.verdict in ("same", "near", "units"):
        verb = "is" if len(found.rests) == 1 else "are"
        less = f", and not what {in_words(found.rests)} {verb}" if found.rests else ""
        less += ", whatever the parts are that are not read" if found.partly else ""
        said = f"The formula in its docstring says the same{_IN_DETAIL[found.verdict]}{less}."
        return ["", _literal(said)]
    wrong = [equation for equation in found.equations if equation.verdict == "differs"]
    if found.verdict != "differs" or not wrong or wrong[0].values is None:
        return []
    code, formula = wrong[0].values
    at = ", ".join(f"{name} = {value}" for name, value in wrong[0].at)
    said = f"Line {wrong[0].line} of its docstring says something else: {wrong[0].text}"
    if wrong[0].given:
        there = f"{wrong[0].given} is {code} and the right side {formula}"
    elif wrong[0].inner:
        there = f"{wrong[0].inner} is {code} in the code and {formula} by the formula"
    else:
        there = f"the code gives {code} and that {formula}"
    return ["", _literal(f"{said}. At {at} {there}.")]


def _literal(text: str) -> str:
    return re.sub(r"([\\`*_\[\]<>])", r"\\\1", plain_text(text))


def _formulas(reading: Reading) -> list[str]:
    """The formulas of a function, one way after the other."""
    out: list[str] = []
    for way in reading.ways:
        inside = "  " if len(reading.ways) > 1 else ""
        whole = Together(reading, way)
        out += [f"when {whole.when}:" if way.conditions else "always:"] if inside else []
        if way.raises:
            out.append(f"{inside}raises {way.raises}")
            continue
        out += [f"{inside}{line.name} = {line.formula}" for line in whole.lines()]
    if len(out) > _MOST_LINES:
        out = [*out[: _MOST_LINES - 1], f"... {len(out) - _MOST_LINES + 1} lines more: ykn read"]
    return [line.replace("```", "'''") for line in out]


def about_theory(view: View, path: str, text: str, line: str, word: str) -> str | None:
    """What a name in a theory means, what it follows from and what needs it, in Markdown.

    On the line that begins an entry that is the entry, elsewhere a quantity comes first.
    """
    try:
        theory = loads(text, path)
    except (SchemaError, TooLarge):
        return None
    if (header := _HEADER.match(line)) is not None and header[2] is not None:
        word = header[2]
    elif word in theory.quantities or word in theory.vectors:
        return _about_quantity(theory, word)
    checked = view.checked.get(path, {})
    found = {row["result"]: row for row in checked.get("results", ())}
    if word in theory.results:
        result = theory.results[word]
        lines = [f"**{word}**: `{result.formula.text}`"]
        row = found.get(word)
        if row is not None and row["says"] == result.formula.text:
            lines += ["", _verdict(row)]
        return "\n".join(lines)
    if word in theory.assumptions:
        assumption = theory.assumptions[word]
        lines = [f"**{word}** ({assumption.basis}): `{assumption.formula.text}`"]
        lines += ["", _literal(assumption.means)] if assumption.means else []
        needed = [n for n, row in found.items() if any(word in way for way in row["ways"])]
        lines += ["", f"Results that use it: {', '.join(needed)}"] if needed else []
        return "\n".join(lines)
    return _about_quantity(theory, word)


def _verdict(row: Mapping[str, Any]) -> str:
    if row["verdict"] == "derived":
        ways = [", ".join(way) or "the definitions" for way in row["ways"]]
        return f"Follows from {'; or from '.join(ways)}."
    return {
        "fails": "Does not follow from the assumptions.",
        "not derivable": "Not shown: no derivation was found.",
        "unknown": "Open: the search ended first.",
    }[row["verdict"]]


def _about_quantity(theory: Theory, word: str) -> str | None:
    quantity = theory.declared(word)
    if quantity is None:
        return None
    said = [f"in {quantity.unit}"] if quantity.unit else []
    said += [f"a vector with {quantity.vector} components"] if quantity.vector else []
    said += ["depends on the place"] if quantity.field else []
    said += [quantity.sign] if quantity.sign != "any" else []
    kinds = {"time": quantity.time, "a place": quantity.place, "varies": quantity.varies}
    said.append(next((kind for kind, own in kinds.items() if own), "constant"))
    means = _literal(quantity.means or "a quantity")
    base, along, _ = theory.reader.parted(word)
    text = f"**{base if along else word}**: {means}\n\n{', '.join(said)}"
    if not along:
        return text
    changes = f"`d({', '.join((base, *along))})`, how {base} changes with the place"
    return f"**{word}**: {changes}\n\n{text}"
