"""Whether a function of the project computes what a theory says that it does (ADR-0051).

A theory names a function, what the function gives and what its inputs are::

    [code.period]
    function = "orbits.kepler.period"
    gives = "T"
    takes = { mu = "G*(m1 + m2)" }

The source of the function is read as a formula (:mod:`ykn.reading`), its inputs are replaced by
what they are in the theory, and what comes out is a statement like any other of the theory:
``T = 2*pi*sqrt(a^3/(G*(m1 + m2)))``. So the same machinery answers the same questions. Does it
follow? From which assumptions? If it does not, for which numbers does the code go wrong?

Numbers are asked first (:mod:`ykn.chain.points`). One point where the theory holds and the
function returns something else settles the matter. Agreement at every point settles nothing, and
is worth the search for a derivation.

A function that cannot be read, such as one that iterates until something is small, can be named
too. Then nothing here shows what it gives. Whoever calls it is judged as if it kept its word, as
long as it is asked for what its entry says, and the answer names it.
"""

from __future__ import annotations

from collections.abc import Collection, Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass, field, replace
from decimal import Decimal, localcontext
from fractions import Fraction
from functools import cached_property
from typing import Final

from ykn._core.errors import SchemaError
from ykn.chain.points import APART, DIGITS, Points, Values, refuted
from ykn.chain.translate import CLOSE, Setting, Translation, Unlinked
from ykn.reading.compare import familiar
from ykn.reading.formula import NoFormula
from ykn.reading.function import Reading, Result, Way, read
from ykn.reading.project import Sources
from ykn.reading.values import Unreadable
from ykn.theory.document import CodeLink, Theory
from ykn.theory.document import Result as Stated
from ykn.theory.formulas import Formula, FormulaError
from ykn.theory.models import Model
from ykn.theory.polynomials import TooLarge
from ykn.theory.proofs import Ground
from ykn.theory.search import LIMIT, derive, prove
from ykn.theory.signs import STRICT
from ykn.theory.study import Study, sides, values

__all__ = ["VERDICTS", "Computed", "Example", "Links", "Statement"]

#: What can be said of a function, the worst first.
VERDICTS: Final[Mapping[str, str]] = {
    "missing": "there is no such function",
    "differs": "it computes something else",
    "unread": "its source is not read",
    "open": "it is not decided",
    "agrees": "it agrees at every point that was tried, without a derivation",
    "follows": "it follows from the theory",
}
#: At how many points a function is asked, and how many are drawn for them at most.
_POINTS: Final = 24
_DRAWN: Final = 240
#: At how many points a function is asked when an assumption is left out.
_FEW: Final = 8
#: From how many points on a factor that is always the same is worth telling.
_SOME: Final = 3
#: Most ways to a statement that are kept.
_MOST_WAYS: Final = 24
#: The work of a first attempt at a derivation, and of a patient one.
_SHORT: Final = LIMIT // 64
_LONG: Final = LIMIT // 8
#: What can go wrong when a formula is given to algebra.
_NO_ALGEBRA: Final = (NoFormula, TooLarge, SchemaError, FormulaError)


@dataclass(frozen=True, slots=True)
class Example:
    """Numbers for which the assumptions hold and the function returns something else."""

    values: tuple[tuple[str, str], ...]
    code: str
    theory: str
    #: What the function gives divided by what the theory says, where that is always the same.
    factor: str | None = None
    #: Another choice of an assumption with which the function would be right, and for which one.
    instead: tuple[tuple[str, str], ...] = ()


@dataclass(frozen=True)
class Statement:
    """What a function returns on one way through it, as a statement of the theory."""

    part: str
    #: The comparisons of the source that lead this way.
    when: str
    #: ``follows``, ``differs``, ``agrees``, ``open``, or ``never`` for a way that the theory
    #: rules out.
    verdict: str
    says: str
    #: The same with names that the theory has for parts of it, where a derivation needed them.
    short: str = ""
    #: The smallest sets of assumptions from which it follows.
    ways: tuple[tuple[str, ...], ...] = ()
    #: Whether there is certainly no other way.
    complete: bool = True
    #: Other functions of the theory that are taken at their word, by the name of their entry.
    relies: tuple[str, ...] = ()
    example: Example | None = None
    #: At how many points the two agreed.
    points: int = 0
    #: Whether the ways are what numbers say: without one of these assumptions the function gives
    #: something else at a point, and with them it agreed at every one that was tried.
    by_numbers: bool = False
    note: str = ""


@dataclass(frozen=True)
class Computed:
    """The answer about one entry of a theory."""

    theory: Theory
    link: CodeLink
    verdict: str
    statements: tuple[Statement, ...] = ()
    symbol: str = ""
    path: str = ""
    line: int = 0
    #: Constants of the source that stand for a quantity: the name, its number, the quantity.
    constants: tuple[tuple[str, str, str], ...] = ()
    #: When the function raises an exception although the theory allows the values.
    refuses: tuple[tuple[str, str], ...] = ()
    #: Arguments that were read with their default.
    defaults: tuple[tuple[str, str], ...] = ()
    reason: str = ""

    @property
    def ways(self) -> tuple[tuple[str, ...], ...]:
        """The smallest sets of assumptions from which all that it returns follows."""
        found = [frozenset[str]()]
        for statement in self.statements:
            if statement.verdict != "never":
                own = [frozenset(way) for way in statement.ways]
                found = _smallest(a | b for a in found for b in own)
        return _in_order(found, self.theory)

    @property
    def relies(self) -> tuple[str, ...]:
        return tuple(dict.fromkeys(name for s in self.statements for name in s.relies))


def _smallest(sets: Iterable[frozenset[str]]) -> list[frozenset[str]]:
    out: list[frozenset[str]] = []
    for own in sorted(set(sets), key=lambda way: (len(way), sorted(way))):
        if not any(other <= own for other in out):
            out.append(own)
    return out[:_MOST_WAYS]


def _in_order(ways: Iterable[frozenset[str]], theory: Theory) -> tuple[tuple[str, ...], ...]:
    return tuple(tuple(n for n in theory.assumptions if n in way) for way in ways)


@dataclass
class Links:
    """The functions that a theory names, and what each of them computes."""

    sources: Sources
    theory: Theory
    _symbols: dict[str, str | None] = field(default_factory=dict)
    _done: dict[str, Computed] = field(default_factory=dict)
    _drawn: dict[tuple[frozenset[str], frozenset[str]], tuple[Points, list[Values]]] = field(
        default_factory=dict
    )

    @cached_property
    def known(self) -> Study:
        """What the results of the theory rest on, worked out once."""
        # what a field is elsewhere has no value at a point, so decimals say nothing about it
        return Study(self.theory, None if self.theory.reader.fields else refuted)

    def every(self) -> list[Computed]:
        return [self.computed(name) for name in self.theory.code]

    def points(self, names: Collection[str], about: Collection[str]) -> tuple[Points, list[Values]]:
        """Points at which these assumptions hold, drawn once for every function that asks."""
        key = frozenset(names), frozenset(about) - {"pi"}
        if key not in self._drawn:
            sampler = Points(Ground(self.theory, key[0]), key[1])
            self._drawn[key] = sampler, list(sampler.found(_DRAWN))
        return self._drawn[key]

    def computed(self, name: str) -> Computed:
        if name not in self._done:
            self._done[name] = self._computed(self.theory.code[name])
        return self._done[name]

    def symbol(self, link: CodeLink) -> str | None:
        """The import name of the function that an entry names."""
        if link.name not in self._symbols:
            try:
                self._symbols[link.name] = self.sources.find(link.function)
            except LookupError:
                self._symbols[link.name] = None
        return self._symbols[link.name]

    def about(self, symbol: str) -> list[CodeLink]:
        """The entries that are about a function."""
        own = [link for link in self.theory.code.values() if self.symbol(link) == symbol]
        return [self._taking(link, symbol) for link in own]

    def _taking(self, link: CodeLink, symbol: str) -> CodeLink:
        """The entry with an array for every argument that is called as a vector is."""
        definition = self.sources.index.definition(symbol)
        assert definition is not None
        spec = getattr(definition.nodes[0], "args", None)
        own = [a.arg for a in (*spec.posonlyargs, *spec.args, *spec.kwonlyargs)] if spec else []
        said = {name.partition("[")[0] for name in link.takes} | link.given.keys()
        more = [name for name in own if name in self.theory.vectors and name not in said]
        if not more:
            return link
        takes, shapes = dict(link.takes), dict(link.shapes)
        for name in more:
            each = self.theory.reader.components(name)
            takes |= {f"{name}[{k}]": component for k, component in enumerate(each)}
            shapes[name] = (len(each),)
        return replace(link, takes=takes, shapes=shapes)

    def _computed(self, link: CodeLink) -> Computed:
        try:
            symbol = self.sources.find(link.function)
        except LookupError as error:
            return Computed(self.theory, link, "missing", reason=str(error.args[0]))
        definition = self.sources.index.definition(symbol)
        assert definition is not None
        link = self._taking(link, symbol)
        base = Computed(
            self.theory,
            link,
            "unread",
            symbol=symbol,
            path=definition.path,
            line=definition.nodes[0].lineno,
        )
        try:
            reading = self._read(symbol, link)
        except Unreadable as error:
            where = f" (line {error.line})" if error.line else ""
            return replace(base, reason=f"{error.reason}{where}")
        judge = _Judge(self, link, reading)
        base = replace(base, defaults=reading.defaults)
        try:
            statements = tuple(judge.statements())
        except Unlinked as error:
            return replace(base, verdict="open", reason=str(error))
        verdicts = [s.verdict for s in statements if s.verdict != "never"]
        return replace(
            base,
            verdict=min(verdicts, key=list(VERDICTS).index, default="open"),
            statements=statements,
            constants=tuple(judge.constants),
            refuses=tuple(judge.refuses()),
            reason="" if verdicts else "no way through the function belongs to the theory",
        )

    def _read(self, symbol: str, link: CodeLink) -> Reading:
        """The function with what it calls. A function of the theory that is long stays a name."""
        options = {
            "known": {n: float(v) if isinstance(v, Fraction) else v for n, v in link.given.items()},
            "free": [n.partition("[")[0] for n in link.takes],
            "shapes": link.shapes,
        }
        named = {s for own in self.theory.code.values() if (s := self.symbol(own))} - {symbol}
        first = read(self.sources.index, symbol, **options)  # type: ignore[arg-type]
        apart = [name for name, _ in first.apart]
        if all(name in named for name in apart):
            return first
        keep = [name for name in apart if name in named]
        return read(self.sources.index, symbol, inline=True, apart=keep, **options)  # type: ignore[arg-type]


# --- one function -----------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class _Seen:
    #: The points at which the function was asked.
    points: Sequence[Values] = ()
    example: Example | None = None
    #: Whether the two agreed at all of them.
    close: bool = True


class _Judge:
    """Turns what was read into statements of the theory, and looks whether they hold."""

    def __init__(self, links: Links, link: CodeLink, reading: Reading) -> None:
        self.links, self.link, self.reading = links, link, reading
        self.theory = theory = links.theory
        self.fixed = [a.name for a in theory.assumptions.values() if a.fixed]
        #: The assumptions that may be used, those behind the results among them.
        self.names = {n for n in link.using or theory.in_force() if n in theory.assumptions}
        for lemma in (n for n in link.using if n in theory.results):
            self.names |= set(links.known.among(lemma))
        self.setting = Setting(
            theory, link, reading, frozenset({*self.names, *self.fixed}), self._others
        )
        self.constants: list[tuple[str, str, str]] = []

    def _others(self, symbol: str) -> list[CodeLink]:
        return [own for own in self.links.about(symbol) if own.name != self.link.name]

    def statements(self) -> Iterator[Statement]:
        ways = list(self.reading.returning())
        if not ways:
            raise Unlinked("it never returns anything")
        for way in ways:
            for part, gives in self.link.gives.items():
                result = _part(way, part)
                if isinstance(result, str):
                    yield self._without(way, part, gives, result)
                else:
                    yield self._statement(way, part, gives, result)

    def _without(self, way: Way, part: str, gives: str, why: str) -> Statement:
        """A way on which the part that is meant is no number, or is not there."""
        told = Translation(self.setting, way, None)
        base = Statement(part, way.when, "open", f"{gives} = ...", note=why)
        unseen = not any(self._goes(told, point) for point in self._points)
        return replace(base, verdict="never") if unseen and self._never(told) else base

    def _statement(self, way: Way, part: str, gives: str, result: Result) -> Statement:
        told = Translation(self.setting, way, result)
        self.constants += [c for c in told.constants if c not in self.constants]
        name = f"code.{self.link.name}{part if part.startswith('[') or not part else f'.{part}'}"
        base = Statement(part, way.when, "open", f"{gives} = {told.said()}")
        base = replace(base, relies=tuple(told.relies))
        seen = self._seen(told, gives)
        if seen.example is not None:
            example = replace(seen.example, instead=tuple(self._instead(told, gives)))
            return replace(base, verdict="differs", example=example)
        base = replace(base, points=len(seen.points) if seen.close else 0)
        if not base.points and self._never(told):
            return replace(base, verdict="never")
        try:
            study = self._study(told, name, gives, self.link.using)
        except _NO_ALGEBRA as error:
            base = replace(base, note=str(error))
            return self._by_numbers(base, told, gives) if base.points else base
        if not base.points:
            derived = self._derived(base, study, name, told)
            settled = derived or self._broken(base, study, name, told)
            if settled.verdict == "open" and not settled.note and way.conditions:
                return replace(settled, note="no values were found that go this way")
            return settled
        for asked, limit in self._attempts(told, seen.points, name, gives, study):
            goal = asked.result(name)
            lemmas = {n for n in goal.using if n in asked.theory.results}
            among = {*asked.among(name), *self.fixed, *told.defined, *lemmas}
            if prove(asked.theory, among, goal.formula, limit):
                found = self._derived(base, asked, name, told)
                if found is not None:
                    return found
        return self._by_numbers(replace(base, note=told.doubt), told, gives)

    def _instead(self, told: Translation, gives: str) -> Iterator[tuple[str, str]]:
        """The other choices of the theory with which the function agrees at every point."""
        for own in self.theory.assumptions.values():
            first = own.instead_of
            if first is None or first not in self.names:
                continue
            names = {*(self.names - {first}), own.name, *self.fixed}
            if self.theory.dropping(names):
                continue
            seen = self._asked_at(self._drawing(names - self.theory.momentary), told, gives, _FEW)
            if len(seen.points) >= _FEW and seen.example is None and seen.close:
                yield own.name, first

    def _attempts(
        self,
        told: Translation,
        points: Sequence[Values],
        name: str,
        gives: str,
        plain: Study,
    ) -> Iterator[tuple[Study, int]]:
        """The question in several forms, what costs little first, with the work for each.

        It is asked as it stands; with the steps of the function under the names that the theory
        has for them; with the results of the theory at hand; and once more with patience.
        """
        assert self._sampler is not None
        yield plain, _SHORT
        try:
            known = told.recognize(points, self._sampler)
            named = self._study(told, name, gives, self.link.using) if known else plain
            if known:
                yield named, _SHORT
            if self.theory.results and not self.link.using:
                for lemma in self.theory.results:  # once, for all functions
                    self.links.known.frontier(lemma)
                every = [*self.theory.in_force(), *self.theory.results]
                yield self._study(told, name, gives, every), _LONG
            yield named, _LONG
        except _NO_ALGEBRA:
            return

    def _by_numbers(self, base: Statement, told: Translation, gives: str) -> Statement:
        """An answer without a derivation, with the assumptions that numbers say it needs.

        One assumption after the other is left out, and the function is asked where it fails.
        Where the function then gives something else, the assumption is needed, and that is
        certain. Where it still agrees, the assumption is taken for one that does not matter.
        """
        kept = [n for n in self.theory.assumptions if n in self.names - set(self.fixed)]
        for name in list(kept):
            fewer = {*(n for n in kept if n != name), *self.fixed} - self.theory.momentary
            drawn = self._drawing(fewer, self.theory.assumptions[name].formula)
            seen = self._asked_at(drawn, told, gives, _FEW)
            if not seen.points:  # it may follow from the others
                seen = self._asked_at(self._drawing(fewer), told, gives, _FEW)
            if len(seen.points) >= _FEW and seen.example is None and seen.close:
                kept.remove(name)
        return replace(base, verdict="agrees", ways=(tuple(kept),), complete=False, by_numbers=True)

    def _study(self, told: Translation, name: str, gives: str, using: Sequence[str]) -> Study:
        """The theory with what the function returns as one more statement."""
        says = f"{gives} = {told.formula()}"

        def rests(names: Sequence[str]) -> list[str]:
            return [*names, *(n for n, _, _ in told.assumed), *told.defined] if names else []

        own = rests(self.link.using)
        asked = [(f"{name}?{k}", text, own) for k, text in enumerate(told.asked, 1)]
        return self.links.known.also(told.extended([*asked, (name, says, rests(using))]))

    def _never(self, told: Translation) -> bool:
        """Whether the theory rules out what the comparisons on this way say.

        Their contradiction can have a derivation. Or an equation of the theory has two sides that
        cannot be equal here: ``e^2 - 1 = 2*E*H^2/mu^2`` for ``e >= 1`` and ``E < 0``.
        """
        if told.assumed and self._points and self._sampler is not None:
            told.recognize(self._points, self._sampler)
        own = {n for n, _, _ in told.assumed}
        if not own:
            return False
        try:
            theory = told.extended([])
        except (SchemaError, FormulaError, TooLarge):
            return False
        among = {*self.names, *self.fixed, *told.defined, *own}
        used = derive(theory, among, None, _LONG).used
        if used is not None and own & set(used.assumptions):
            return True
        ground = Ground(theory, among)
        return any(ground.sign(p.zero)[0] in STRICT for p in ground.premises.values())

    def _derived(
        self, base: Statement, study: Study, name: str, told: Translation
    ) -> Statement | None:
        """The statement with the assumptions that it needs, if there is a derivation."""
        found = study.frontier(name)
        own = {n for n, _, _ in told.assumed}
        ways, complete = [frozenset(way) - own for way in found.ways], found.complete
        for k in range(1, len(told.asked) + 1):
            asked = study.frontier(f"{name}?{k}")
            ways = [way | (frozenset(more) - own) for way in ways for more in asked.ways]
            complete = complete and asked.complete
        if not ways:
            return None
        shown = _in_order(_smallest(ways), self.theory)
        said = study.result(name).formula.text
        base = replace(base, short=said if said != base.says else "")
        return replace(base, verdict="follows", ways=shown, complete=complete)

    def _broken(self, base: Statement, study: Study, name: str, told: Translation) -> Statement:
        """Without a point and without a derivation: whether algebra has numbers against it."""
        result = study.result(name)
        among = {*study.among(name), *self.fixed, *told.defined}
        if not (told.unknown or told.foreign):
            whole = derive(study.theory, among, result.formula)
            if whole.verdict == "fails" and whole.model is not None:
                return replace(base, verdict="differs", example=_from(study, whole.model, result))
        return replace(base, note=told.doubt)

    # --- numbers ------------------------------------------------------------------------------

    def _seen(self, told: Translation, gives: str) -> _Seen:
        """What the function returns and what the theory says, at points where the theory holds."""
        if told.unknown or self._sampler is None:
            return _Seen()
        return self._asked_at((self._sampler, self._points), told, gives, _POINTS)

    def _asked_at(
        self, drawn: tuple[Points, Iterable[Values]], told: Translation, gives: str, count: int
    ) -> _Seen:
        sampler, points = drawn
        tried, close, ratios = list[Values](), True, list[Fraction]()
        example: Example | None = None
        said = self.theory.expression(gives)
        for point in points:
            if len(tried) >= count:
                break
            try:
                if not told.taken(point, sampler):
                    continue
                code = told.value(point, sampler)
                theory = Fraction(sampler.ratio(said, point))
            except (ArithmeticError, ValueError, LookupError):
                continue
            tried.append(point)
            ratios += [code / theory] if theory else []
            apart, largest = abs(code - theory), max(abs(code), abs(theory))
            if apart > Fraction(APART) * largest and example is None:
                named = [n for n in told.mentioned(gives) if n in point]
                numbers = [(n, f"{point[n]:.6g}") for n in named]
                example = Example(tuple(numbers), f"{float(code):.6g}", f"{float(theory):.6g}")
            if example is not None and len(tried) >= _FEW:
                break  # enough to see whether the two are always as far apart
            close = close and apart <= CLOSE * largest
        if example is not None and len(ratios) == len(tried) >= _SOME:
            first = ratios[0]
            if first and all(abs(r - first) <= CLOSE * abs(first) for r in ratios):
                with localcontext(prec=DIGITS):
                    value = Decimal(first.numerator) / Decimal(first.denominator)
                    example = replace(example, factor=familiar(value))
        return _Seen(tried, example, close)

    @cached_property
    def _about(self) -> set[str]:
        """The quantities that the entries of the theory speak of."""
        theory = self.theory
        out = {own for own, _ in self.reading.inputs if own in theory.quantities}
        for entry in theory.code.values():
            for text in (*entry.takes.values(), *entry.gives.values()):
                value = theory.expression(text)
                out |= value.top.names() | value.bottom().names()
        return out - {"pi"}

    def _drawing(
        self, names: Collection[str], against: Formula | None = None
    ) -> tuple[Points, Iterable[Values]]:
        """Points at which some of the assumptions hold, and ``against`` does not."""
        sampler = Points(Ground(self.theory, names), self._about, against)
        return sampler, sampler.found(_DRAWN)

    @cached_property
    def _whole(self) -> tuple[Points | None, list[Values]]:
        """What draws points at which the theory holds, and such points; none where powers are
        dropped."""
        theory = self.theory
        if theory.dropping(self.names):
            return None, []
        names = {*(self.names - theory.momentary), *self.fixed}
        # with every quantity a step of the function can be recognized; it can be too much to ask
        whole = self.links.points(names, {*self._about, *theory.quantities})
        return whole if whole[1] else self.links.points(names, self._about)

    @property
    def _sampler(self) -> Points | None:
        return self._whole[0]

    @property
    def _points(self) -> list[Values]:
        return self._whole[1]

    def refuses(self) -> Iterator[tuple[str, str]]:
        """The ways that end in an exception and that values of the theory can take."""
        for way in (way for way in self.reading.ways if way.raises):
            try:
                told = Translation(self.setting, way, None)
            except Unlinked:
                continue
            if any(self._goes(told, point) for point in self._points):
                yield way.when, way.raises

    def _goes(self, told: Translation, point: Values) -> bool:
        assert self._sampler is not None
        try:
            return told.taken(point, self._sampler)
        except (ArithmeticError, ValueError, LookupError):
            return False


def _part(way: Way, part: str) -> Result | str:
    """The part that is meant, or why there is none."""
    if not part:
        if len(way.results) != 1:
            names = [r.label.strip("[].\"'") for r in way.results]
            each = ", ".join(f'{name} = "..."' for name in names if name.isidentifier())
            how = f"{{ {each} }}" if len(each.split(", ")) == len(names) else "[...]"
            return f"it returns {len(names)} numbers; gives = {how} says what each one is"
        return way.results[0]
    for result in way.results:
        if part in (result.label, result.label.strip("[].\"'"), result.name):
            return result
    for label, word in way.others:
        if part in (label, label.strip("[].\"'")):
            return f"{part} is {word}"
    known = ", ".join(r.label.strip(".") or r.name for r in way.results)
    return f"{part} is nothing that it returns: {known}"


def _from(study: Study, model: Model, result: Stated) -> Example:
    theory, code = sides(study, result.formula, model)
    return Example(tuple(values(study.theory, result.formula, model)[1]), code, theory)
