"""Looking for a derivation, or for numbers that show there is none (ADR-0045).

:func:`derive` asks whether a result follows from some assumptions. The answer is one of four:

``derived``        with a proof, which :func:`ykn.theory.proofs.check` has multiplied out;
``fails``          with a model: numbers for which the assumptions hold and the result does not;
``not derivable``  no such numbers were found, but there is no identity of the kind that is
                   looked for either. That is seen from a solution of the assumptions modulo a
                   large prime at which the result is not 0, or from a search that ended. It is
                   also the answer when numbers were found only for formulas in which a function
                   such as ``sin(theta)`` is taken as a number of its own;
``unknown``        the search stopped at its limit, or an inequality did not show.

When a power of something small is dropped, a result can follow in two ways: exactly, without
that assumption, or up to what is dropped. The first way is tried first, and only a result for
which both fail does not follow. An earlier result that holds up to what is dropped can be used in
the second way alone; :class:`~ykn.theory.proofs.Ground` sees to that.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Collection, Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass, replace
from fractions import Fraction
from itertools import combinations_with_replacement
from typing import Final

from ykn.theory.basis import Basis, OutOfWork, Ring, Work
from ykn.theory.document import Result, Theory
from ykn.theory.formulas import Formula, Reader
from ykn.theory.jets import find, jets
from ykn.theory.models import TRIES, Model, names_about
from ykn.theory.polynomials import ONE, ZERO, Monomial, Number, Polynomial, TooLarge, name
from ykn.theory.proofs import (
    MAX_RATE,
    Ground,
    Key,
    Premise,
    Proof,
    Used,
    check,
    relates,
    shown_sign,
    target,
)
from ykn.theory.samples import Samples
from ykn.theory.signs import STRICT

__all__ = [
    "LIMIT",
    "Answer",
    "Known",
    "derive",
    "derive_result",
    "follows",
    "joined",
    "needed",
    "other_roots",
    "prove",
    "spared",
    "tidied",
]

#: The work of one search, in products of two terms.
LIMIT: Final = 2_000_000
#: The work of one attempt to multiply with things that are not 0.
LIFT: Final = 30_000
#: A result with more terms than this is not asked for its other root.
_MOST_ROOTS: Final = 40


@dataclass(frozen=True, slots=True)
class Answer:
    """``verdict`` is ``derived``, ``fails``, ``not derivable`` or ``unknown``."""

    verdict: str
    proof: Proof | None = None
    used: Used | None = None
    model: Model | None = None
    #: The functions that were taken as numbers of their own: their values are no fractions, so
    #: algebra knows of them only what their identities say.
    free: tuple[str, ...] = ()
    #: For a formula about vectors: the answer for each component, by ``.x``, ``.y`` and ``.z``.
    #: The verdict and the model are then those of the one that is named first.
    parts: tuple[tuple[str, Answer], ...] = ()

    def __bool__(self) -> bool:
        return self.verdict == "derived"


def joined(theory: Theory, answers: Iterable[tuple[str, Answer]]) -> Answer:
    """The answer for a formula about vectors: it follows when every component of it does."""
    parts: list[tuple[str, Answer]] = []
    for end, answer in answers:
        parts.append((end, answer))
        if answer.verdict == "fails":  # numbers that break one component break the whole
            break
    for verdict in ("fails", "not derivable", "unknown"):
        first = [part for part in parts if part[1].verdict == verdict]
        if first:
            others = [part for part in parts if part not in first]
            return replace(first[0][1], parts=(*first, *others))
    each = [answer.used for _, answer in parts if answer.used is not None]
    used = Used(
        tuple(n for n in theory.assumptions if any(n in own.assumptions for own in each)),
        tuple(n for n in theory.results if any(n in own.results for own in each)),
        tuple(dict.fromkeys(c for own in each for c in own.conditions)),
        tuple(sorted({n for own in each for n in own.held})),
        tuple(sorted({text for own in each for text in own.mathematics})),
    )
    return Answer("derived", used=used, parts=tuple(parts))


def derive(
    theory: Theory,
    names: Collection[str],
    goal: Formula | None,
    limit: int = LIMIT,
    *,
    examples: bool = True,
) -> Answer:
    """Whether ``goal`` follows from the assumptions and earlier results ``names``.

    Without a goal: whether they contradict each other; ``fails`` then means that they do not,
    and the model is an example.
    """
    if goal is not None and goal.parts:
        each = (
            (end, derive(theory, names, own, limit, examples=examples)) for end, own in goal.parts
        )
        return joined(theory, each)
    exact, *dropping = _grounds(theory, names, goal)
    answer = _decided(exact, limit, examples)
    for ground in dropping:
        if answer:
            break
        more = _decided(ground, limit, examples)
        answer = answer if answer.verdict == "unknown" and not more else more
    return answer


def _grounds(theory: Theory, names: Collection[str], goal: Formula | None) -> list[Ground]:
    """What a derivation may use: everything that is exact, then with what may be dropped."""
    dropping = theory.dropping(names)
    out = [Ground(theory, frozenset(names) - dropping, goal)]
    if dropping and (goal is None or goal.relation in ("=", "!=")):
        cut = Ground(theory, names, goal)
        # a result that divides by something small says more than what is left of it
        if goal is None or all(cut.size(by)[0] in STRICT for by in goal.divides_by):
            out.append(cut)
    return out


def _decided(ground: Ground, limit: int, examples: bool) -> Answer:
    levels = _levels(ground)
    samples = _at_random(ground, levels[-1])
    refuted = samples is not None and samples.refutes(target(ground.goal))
    # with such a name no numbers can be an example, so what is certain is not looked for again
    free = _free(ground, names_about(ground, [p.zero for p in levels[-1]]))
    signs = _in_order(ground, samples) if samples is not None else []

    def certainly() -> bool:
        """Whether the goal fails at a random point that has every sign that is known."""
        assert samples is not None
        return samples.refutes_in_order(target(ground.goal), signs)

    settled = refuted and bool(free) and certainly()
    if ground.small:  # no random point refutes it here, but an example is soon found
        model = find(ground, levels[-1], TRIES // 8)
        if model is not None:
            return _broken(ground, model)
    if not refuted:
        # most derivations are short; what holds but in a special case has none
        answer = _found(ground, levels, LIFT // 4, smallest=False)
        if answer:
            return answer
        zero = samples.special(target(ground.goal)) if samples is not None else None
        if zero is not None and free and samples is not None and samples.signed:
            settled = samples.special(target(ground.goal), signs=signs) is not None
        if zero is not None and not settled:
            refuted, model = True, find(ground, levels[-1], zero=zero) if examples else None
            if model is not None:
                return _broken(ground, model)
    if settled:
        return Answer("not derivable", free=free)
    if not refuted:
        answer = _found(ground, levels, limit // 8, smallest=False)
        if answer:
            return answer
    certain = refuted and certainly()
    look = examples or not certain
    model = find(ground, levels[-1]) if look else None
    if look and model is None and samples is not None:
        # with some quantities 0 the others are easier to choose
        zeros = [samples.special(target(ground.goal)) for _ in range(3)]
        found = (find(ground, levels[-1], zero=z) for z in zeros if z)
        model = next((m for m in found if m is not None), None)
    if model is not None:
        return _broken(ground, model)
    if refuted and samples is not None:
        # a sum of positive things, which has no sign at the points, can still help
        answer = _found(ground, levels, limit // 64, smallest=False)
        return answer or Answer("not derivable" if certain else "unknown")
    return _complete(ground, Known(ground, levels[-1]), limit)


def derive_result(
    theory: Theory,
    names: Collection[str],
    result: Result,
    limit: int = LIMIT,
    *,
    examples: bool = True,
) -> Answer:
    """Whether a result of the theory follows from ``names``.

    An inequality with a ``because`` is derived in two steps: the two sides differ by that
    expression, and the expression shows its sign.
    """
    if result.because is None:
        return derive(theory, names, result.formula, limit, examples=examples)
    names = frozenset(names) - theory.dropping(names)  # what is dropped could have any sign
    left, right = result.formula.text.split(result.formula.relation)
    step = theory.read(f"{left} - ({right}) = {result.because}")
    answer = derive(theory, names, step, limit, examples=examples)
    sign, why = shown_sign(Ground(theory, names, step), step.right)
    if answer.used is None or not relates(result.formula.relation, sign):
        # the expression may be wrong or not needed; the inequality can still be decided
        return derive(theory, names, result.formula, limit, examples=examples)
    own = {c.origin for c in why if c.kind != "declared"}
    own |= {*answer.used.assumptions, *answer.used.results}
    used = replace(
        answer.used,
        assumptions=tuple(n for n in theory.assumptions if n in own),
        results=tuple(n for n in theory.results if n in own),
        conditions=tuple(dict.fromkeys((*answer.used.conditions, *why))),
    )
    return replace(answer, used=used)


def _in_order(ground: Ground, samples: Samples) -> list[tuple[Polynomial, str]]:
    """What has a sign besides the names that the points give one: ``1 - e``, or a root."""
    names = set(samples.names)
    out = [
        (c.polynomial, c.sign)
        for c in ground.conditions
        if c.sign != "nonzero" and c.polynomial.names() <= names
    ]
    own = ((name(n), ground.sign(name(n))[0]) for n in sorted(names))
    return out + [(n, sign) for n, sign in own if sign in ("nonnegative", "nonpositive")]


def _broken(ground: Ground, model: Model) -> Answer:
    """What a model says. A root is what its square says; other functions have true values."""
    free = _free(ground, model.values)
    return Answer("not derivable", free=free) if free else Answer("fails", model=model)


def _free(ground: Ground, names: Iterable[str]) -> tuple[str, ...]:
    """Those that are values of functions which algebra knows by their identities only."""
    calls = ground.theory.reader.calls
    return tuple(sorted(n for n in names if n in calls and calls[n][0] != "sqrt"))


def _at_random(ground: Ground, premises: Sequence[Premise]) -> Samples | None:
    """Solutions of the premises modulo a prime, for a goal that they can refute.

    An identity ``factor * goal = sum of multiplier * premise`` makes the goal 0 wherever the
    premises are 0 and the factor is not. It has no solution of this kind where something small
    is dropped, because a number whose square is 0 is 0.
    """
    known = Known(ground, premises)
    if not known.equation or ground.small:
        return None
    signs = dict.fromkeys(known.nonzero, "nonzero")
    signs |= dict.fromkeys(known.positive, "positive") | dict.fromkeys(known.negative, "negative")
    # an earlier result follows from the others: a point is found without it and has to keep it
    lemmas = [p.zero for p in premises if p.origin in ground.theory.results]
    own = [p.zero for p in premises if p.origin not in ground.theory.results]
    return Samples(own, known.names, signs, known.factors, jets(ground, premises), implied=lemmas)


def prove(
    theory: Theory,
    names: Collection[str],
    goal: Formula | None,
    limit: int = LIMIT // 8,
    *,
    smallest: bool = False,
) -> Answer:
    """Look for a derivation only: ``derived`` or ``unknown``.

    ``smallest`` compares the derivations that several searches find.
    """
    if goal is not None and goal.parts:
        each = (
            (end, prove(theory, names, own, limit, smallest=smallest)) for end, own in goal.parts
        )
        return joined(theory, each)
    for ground in _grounds(theory, names, goal):
        answer = _found(ground, _levels(ground), limit, smallest)
        if answer:
            return answer
    return Answer("unknown")


def follows(theory: Theory, names: Collection[str], goal: Formula) -> bool:
    """Whether a derivation is found. What costs little is tried first.

    Most derivations are short. Where a short search finds none, a special case that breaks the
    goal is looked for before the long search, which could not find one either.
    """
    if goal.parts:
        return all(follows(theory, names, own) for _, own in goal.parts)
    if prove(theory, names, goal, LIFT // 4):
        return True
    ground = Ground(theory, names, goal)
    samples = _at_random(ground, _levels(ground)[-1])
    if samples is not None and samples.special(target(goal)) is not None:
        return False
    return bool(prove(theory, names, goal))


def spared(theory: Theory, names: Collection[str], goal: Formula, answer: Answer) -> Answer:
    """The same result from fewer assumptions, when one of those it uses can be left out.

    A derivation uses what the search met first. ``a^2*d2*w^2 = G*m1`` needs only what moves the
    second body, whatever else was at hand.
    """
    fixed = {n for n in names if n in theory.assumptions and theory.assumptions[n].fixed}
    for name_ in answer.used.assumptions if answer.used is not None else ():
        assert answer.used is not None
        left = {*answer.used.assumptions, *answer.used.results} - {name_}
        if name_ in fixed or name_ not in answer.used.assumptions:
            continue
        for _, own in goal.each:
            ground = Ground(theory, fixed | left, own)
            samples = _at_random(ground, _levels(ground)[-1])
            if samples is not None and samples.refutes(target(own)):
                break
        else:
            answer = prove(theory, fixed | left, goal) or answer
    return answer


def _found(
    ground: Ground, levels: Sequence[Sequence[Premise]], limit: int, smallest: bool
) -> Answer:
    for premises in levels:
        proof = _proof(Known(ground, premises), limit, smallest)
        answer = _checked(ground, proof) if proof is not None else None
        if answer is not None:
            return answer
    return Answer("unknown")


def _levels(ground: Ground) -> list[list[Premise]]:
    """The premises without rates of change that nobody asked for, then with more of them."""
    out = [needed(ground, 0)]
    while len(out) <= MAX_RATE:
        following = needed(ground, len(out))
        if following == out[-1]:
            break
        out.append(following)
    return out


def _checked(ground: Ground, proof: Proof) -> Answer | None:
    """The answer that a derivation gives; none for one that does not hold.

    What the search finds should hold. Whether it does is decided by the check alone.
    """
    used, problems = check(ground, proof)
    return None if problems else Answer("derived", proof, used)


def _proof(known: Known, limit: int, smallest: bool) -> Proof | None:
    """A derivation that taking premises away from the target finds in one of the orders."""
    found = []
    for blocks in known.orders():
        work = Work(limit)
        try:
            proof = _reduced(known, blocks, work)
        except (OutOfWork, TooLarge):
            continue
        if proof is not None:
            if not smallest:
                return proof
            found.append(proof)
            # a search that takes far longer than one that was done finds nothing shorter
            limit = min(limit, 4 * work.done + LIFT)
    return min(found, key=_size) if found else None


def _size(proof: Proof) -> tuple[int, int, int]:
    text = str(proof)
    return (
        len(proof.multipliers),
        sum(len(m.terms) for _, m in proof.multipliers) + text.count("'"),
        len(text),
    )


def _complete(ground: Ground, known: Known, limit: int) -> Answer:
    """Search until there is a derivation or it is certain that there is none of this kind."""
    if not known.equation:
        return Answer("unknown")
    for blocks in known.orders():
        try:
            proof = _refuted(known, blocks, limit // 8)
        except (OutOfWork, TooLarge):
            continue
        if proof is None:
            return Answer("not derivable")
        return _checked(ground, proof) or Answer("unknown")
    return Answer("unknown")


def needed(ground: Ground, order: int, about: Collection[str] = ()) -> list[Premise]:
    """The premises that can matter for the goal, or for quantities, with their rates of change.

    ``v = x'`` or ``x'' = -mu*x/r^3`` only says what its left side is. It matters when that
    quantity is met, and its rate of change matters when the rate of the quantity is met. It also
    matters when the quantity has a sign: ``b = a + c`` with a positive ``b`` says something about
    ``a`` and ``c``. The other premises, and a second one about the same quantity, hold between
    quantities that are there anyway: they are taken with their rates of change up to ``order``.

    What is left out can always be satisfied: each of these premises gives a quantity a value that
    nothing else depends on, and so do its rates of change. So numbers that satisfy the rest can be
    completed. That is why a premise that takes part in a circle is one of the others. A function
    in an inequality is met too: ``sqrt(2) >= b`` is about a number whose square is 2.
    """
    reader = ground.theory.reader
    says: dict[str, str] = {}  # what a premise only says: the quantity, by the premise
    taken: dict[str, str] = {}  # the premise, by the quantity without its rates
    for key in ground.premises:
        quantity = _subject(ground, key)
        if not quantity:
            continue
        base = reader.parted(quantity)[0]
        if base in taken and _order(reader, says[taken[base]]) <= _order(reader, quantity):
            continue
        if base in taken:
            del says[taken[base]]
        taken[base], says[key] = key, quantity
    while tied := _circle(_given_by(ground, says)):
        del taken[reader.parted(says.pop(tied))[0]]
    chosen: dict[str, Premise] = {}
    waiting = set(target(ground.goal).names()) | set(about)
    if not waiting:
        waiting |= set(says.values())
    waiting |= _signed(ground, says)
    conditioned = {n for c in ground.asked for n in c.polynomial.names()}
    waiting |= conditioned & ground.theory.reader.calls.keys()
    changes = _changes(order, sorted(reader.directions) if reader.fields else [])
    for key in ground.premises:
        if key in says:
            continue
        for along, times in changes:
            premise = ground.premise(str(Key(key, along, times)))
            if premise is not None and premise.zero:
                chosen[premise.key] = premise
                waiting |= premise.zero.names()
    met: set[str] = set()
    while waiting:
        quantity = waiting.pop()
        met.add(quantity)
        base = reader.parted(quantity)[0]
        if base in taken:
            key = taken[base]
            more = _more(reader, quantity, says[key])
            premise = None if more is None else ground.premise(str(Key(key, *more)))
            if premise is not None and premise.zero and premise.key not in chosen:
                chosen[premise.key] = premise
                waiting |= premise.zero.names() - met
        for fact in ground.facts([quantity]):
            waiting |= fact.zero.names() - met
    place = {key: i for i, key in enumerate(ground.premises)}

    def rank(text: str) -> tuple[int, int, str, int]:
        key = Key.of(text)
        return place[key.entry], len(key.along) + key.times, key.along, key.times

    return [chosen[key] for key in sorted(chosen, key=rank)] + ground.facts(met)


def _changes(order: int, directions: Sequence[str]) -> list[tuple[str, int]]:
    """The ways to change something up to so many times, with time and along the directions."""
    return [
        ("".join(along), times)
        for total in range(order + 1)
        for times in range(total, -1, -1)
        for along in combinations_with_replacement(directions, total - times)
    ]


def _order(reader: Reader, quantity: str) -> int:
    """How often the name of a change says that something changes."""
    _, along, times = reader.parted(quantity)
    return len(along) + times


def _more(reader: Reader, quantity: str, than: str) -> tuple[str, int] | None:
    """The changes that lead from one name to another one; ``None`` when none do."""
    _, along, times = reader.parted(quantity)
    _, before, often = reader.parted(than)
    left = Counter(along)
    left.subtract(before)
    if times < often or any(count < 0 for count in left.values()):
        return None
    return "".join(sorted(left.elements())), times - often


def _signed(ground: Ground, says: Mapping[str, str]) -> set[str]:
    """The quantities whose sign says something about what gives them their value.

    The sign of what a definition defines shows in it, so that is no restriction.
    """
    conditioned = {n for c in ground.asked for n in c.polynomial.names()}
    out = set[str]()
    for key, quantity in says.items():
        own = ground.theory.assumptions.get(str(ground.premises[key].origin))
        defined = own is not None and own.basis == "definition"
        if quantity in conditioned or (ground.declared(quantity) != "any" and not defined):
            out.add(quantity)
    return out


def _given_by(ground: Ground, says: Mapping[str, str]) -> dict[str, dict[str, int]]:
    """By premise: the premises that give what it mentions, and which of their rates it needs.

    For ``v = x'`` and ``x'' = -k*x`` that is ``-1``: the second one gives ``x''``, which is a rate
    of change more than what the first one mentions.
    """
    reader = ground.theory.reader
    giving = {reader.parted(quantity)[0]: key for key, quantity in says.items()}
    out: dict[str, dict[str, int]] = {}
    for key, quantity in says.items():
        out[key] = {}
        waiting, seen = set(ground.premises[key].zero.names()) - {quantity}, set[str]()
        while waiting:
            met = waiting.pop()
            seen.add(met)
            if met in reader.calls:
                _, inner = reader.calls[met]
                waiting |= (inner.top.names() | inner.bottom().names()) - seen
            elif (other := giving.get(reader.parted(met)[0])) is not None:
                times = reader.parted(met)[2] - reader.parted(says[other])[2]
                out[key][other] = max(times, out[key].get(other, times))
    return out


def _circle(ways: Mapping[str, Mapping[str, int]]) -> str | None:
    """A premise that says the value of a quantity in terms of that same value, if there is one.

    ``x = y'`` and ``y' = c*x`` give neither ``x`` nor ``y'``; together they say something about
    ``c``. ``v = x'`` and ``x'' = -k*v`` give both, because each rate of change is given by those
    before it. So a way that comes back to where it began is a circle when the numbers along it do
    not add up to less than 0. This is the method of Bellman and Ford for the longest way.
    """
    longer, value = len(ways) + 1, dict.fromkeys(ways, 0)
    came: dict[str, str] = {}
    last = None
    for _ in ways:
        last = None
        for start, ends in ways.items():
            for end in sorted(ends):
                reached = value[start] + ends[end] * longer + 1
                if reached > value[end]:
                    value[end], came[end], last = reached, start, end
        if last is None:
            return None
    for _ in ways:
        assert last is not None
        last = came[last]
    return last


def _subject(ground: Ground, key: str) -> str:
    """The quantity that a premise only says the value of: one side of it, alone.

    ``n^2*a^3 = mu`` says more than what ``mu`` is when ``n`` and ``a`` change and ``mu`` does not:
    it ties their rates of change. So does ``y = y/(x - c)``, where ``y`` is on both sides.
    """
    theory, own = ground.theory, ground.formulas.get(key)
    if own is None:
        return ""
    left, right = own.left, own.right
    for side, other in ((left, right), (right, left)):
        inner = side.parts[0] if side.kind == "rate" else side
        if inner.kind != "name":
            continue
        if not theory.quantity(inner.text).varies and theory.changes(own):
            continue
        quantity = inner.text + "'" * (side.power if side.kind == "rate" else 0)
        value = theory.reader.value(other)
        if quantity not in value.top.names() | value.bottom().names():
            return quantity
    return ""


def other_roots(ground: Ground) -> list[Polynomial]:
    """``J*P - l + r`` for the target ``J*P - l - r`` with ``r = sqrt(l^2 + q*J)``.

    The product of the two is an equation of the second degree. When the other one is not 0, the
    target is, so this is what has to be known to say which of the two roots it is. A quantity
    whose square is given, such as ``r`` in ``r^2 = x^2 + y^2``, has two roots as well.
    """
    calls, zero = ground.theory.reader.calls, target(ground.goal)
    out: list[Polynomial] = []
    if not 1 < len(zero.terms) <= _MOST_ROOTS:
        return out
    signed = {n for n in zero.names() if ground.sign(name(n))[0] != "any"}
    for root in sorted(zero.names()):
        if calls.get(root, ("",))[0] == "sqrt" or root in signed:
            terms = {m: -c if dict(m).get(root, 0) % 2 else c for m, c in zero.terms.items()}
            out.append(Polynomial(terms).primitive()[1])
    return [p for p in dict.fromkeys(out) if p != zero.primitive()[1]]


def _of_pi(zero: Polynomial) -> list[Polynomial]:
    """The sums with nothing but pi in them that stand with a product: ``4 - pi`` with ``r^2``."""
    groups: dict[Monomial, dict[Monomial, Number]] = {}
    for monomial, coefficient in zero.terms.items():
        own = tuple(part for part in monomial if part[0] == "pi")
        rest = tuple(part for part in monomial if part[0] != "pi")
        groups.setdefault(rest, {})[own] = coefficient
    return [Polynomial(own).primitive()[1] for own in groups.values() if len(own) > 1]


class Known:
    """The premises, and what may be divided by."""

    def __init__(self, ground: Ground, premises: Sequence[Premise]) -> None:
        self.ground = ground
        self.premises = premises
        self.target = target(ground.goal)
        self.equation = ground.goal is None or ground.goal.relation in ("=", "!=")
        zeros = [p.zero for p in premises]
        names = {n for zero in zeros for n in zero.names()} | self.target.names()
        signs = {n: ground.size(name(n))[0] for n in names}
        self.nonzero = {n for n, sign in signs.items() if sign in STRICT}
        self.positive = {n for n, sign in signs.items() if sign == "positive"}
        self.negative = {n for n, sign in signs.items() if sign == "negative"}
        self.factors = [
            c.polynomial.primitive()[1]
            for c in ground.conditions
            if len(c.polynomial.terms) > 1
            and c.polynomial.names() <= names
            and c.sign in STRICT
            and ground.size(c.polynomial)[0] in STRICT
        ]
        # a premise of two terms is left to the search, which takes the root of both
        about = [self.target, *(zero for zero in zeros if len(zero.terms) > 2)]
        self.factors += [p for p in map(self._partner, about) if p is not None]
        self.factors += [
            p
            for p in other_roots(ground)
            if ground.size(p)[0] in STRICT or ground.vanishing(p) is not None
        ]
        self.factors += [p for z in zeros for p in _of_pi(z) if ground.size(p)[0] in STRICT]
        self.factors = list(dict.fromkeys(self.factors))
        self.names = names

    def _partner(self, polynomial: Polynomial) -> Polynomial | None:
        """``x + y`` for ``x - y`` of positive things: ``x^2 - y^2`` is the product of the two."""
        parts = {m: c for m, c in polynomial.terms.items() if all(n in self.positive for n, _ in m)}
        if len(parts) != 2 or min(parts.values()) > 0 or max(parts.values()) < 0:
            return None
        return Polynomial({m: c if c > 0 else -c for m, c in parts.items()}).primitive()[1]

    def hidden(self, shown: Collection[str]) -> list[str]:
        """The other names, those that few premises mention first."""
        count = {n: sum(n in p.zero.names() for p in self.premises) for n in self.names}
        return sorted(self.names - set(shown), key=lambda n: (count[n], n))

    def _said(self) -> list[str]:
        """The quantities that a premise only gives the value of, each before those it needs."""
        needs: dict[str, frozenset[str]] = {}
        reader = self.ground.theory.reader
        calls = reader.calls
        for premise in self.premises:
            key = Key.of(premise.key)
            quantity = _subject(self.ground, key.entry)
            quantity = reader.changed(quantity, key.along, key.times) if quantity else ""
            for call in sorted(premise.zero.names() & calls.keys()):
                if premise.zero.derivative(call).constant():
                    quantity = call  # r = sqrt(x^2 + y^2) is read as another name for the root
            if premise.zero.degree(quantity) == 1 and quantity not in needs:
                needs[quantity] = premise.zero.names() - {quantity}
        out: list[str] = []

        def visit(quantity: str, above: frozenset[str]) -> None:
            if quantity in needs and quantity not in out and quantity not in above:
                for other in sorted(needs[quantity]):
                    visit(other, above | {quantity})
                out.append(quantity)

        for quantity in needs:
            visit(quantity, frozenset())
        return out[::-1]

    def orders(self) -> Iterator[list[list[str]]]:
        """Orders of the names to try: hidden quantities one by one, then all by degree.

        The first order takes every quantity that a premise gives the value of before the
        quantities in that value, so taking premises away is putting values in.

        An inequality shows when it is written in the right quantities, so for one every
        quantity in it gets its turn to be replaced by others.
        """
        shown = sorted(self.target.names())
        hidden = self.hidden(shown)
        said = self._said()
        if said:
            free = [n for n in hidden if n not in said]
            last = [n for n in shown if n not in said]
            yield [[n] for n in [*said, *free]] + ([last] if last else [])
        yield [[n] for n in hidden] + ([shown] if shown else [])
        if hidden:
            yield [hidden + shown]
        if not self.equation:
            for first in shown:
                rest = [n for n in shown if n != first]
                yield [[first], hidden + rest]
                yield [[first], rest + hidden]

    def basis(self, ring: Ring, given: Sequence[Polynomial], work: Work) -> Basis:
        def never(consequence: Polynomial) -> bool:
            # worth its time only where a contradiction is what is looked for
            return self.target == ONE and self.ground.size(consequence)[0] in STRICT

        return Basis(
            ring,
            given,
            work,
            nonzero=self.nonzero,
            positive=self.positive,
            negative=self.negative,
            factors=self.factors,
            never=never,
        )


def _reduced(known: Known, blocks: Sequence[Sequence[str]], work: Work) -> Proof | None:
    """Take premises away from the target until nothing is left of it, or only a plain sign."""
    ring = Ring(blocks)
    basis = known.basis(ring, [p.zero for p in known.premises], work)
    basis.begin()
    below, left = ring.terms(known.target)
    steps: list[tuple[Fraction, int, int]] = []
    scale = Fraction(1)  # scale * below * target = sum of steps * scale + left
    lifted: tuple[dict[Polynomial, int], list[tuple[Fraction, int, int]]] | None = None
    growing, first = True, True
    while True:
        left, more, new = basis.reduce(left)
        steps += [(c / scale, m, i) for c, m, i in new]
        scale *= more
        if not left if known.equation else _shows(known, ring.polynomial(left)):
            break
        # with the premises alone, and again when nothing else is left to try
        if known.equation and (first or not growing):
            lifted = _lifted(known, basis, left)
        if lifted is not None:
            break
        if not growing:
            return None
        first, growing = False, basis.grow()
    powers, last = lifted or ({}, [])
    if lifted is not None:
        for factor, power in powers.items():
            for _ in range(power):
                terms = ring.terms(factor)[1]
                steps = [(c * d, m + n, i) for c, m, i in steps for n, d in terms.items()]
        steps += [(c / scale, m, i) for c, m, i in last]
        left = {}
    size, own, multipliers = basis.explain(steps)
    rest = ring.polynomial(left) * (1 / (scale * below))
    if not known.equation:
        # the factor has to be positive: what is only known not to be 0 is taken twice
        for f, power in own.items():
            if power % 2 and known.ground.sign(f)[0] != "positive":
                own[f] = power + 1
                multipliers = {i: m * f for i, m in multipliers.items()}
    for f, power in powers.items():
        own[f] = own.get(f, 0) + power
    return tidied(known, size * below, own, 1, multipliers, rest)


def _lifted(
    known: Known, basis: Basis, left: Mapping[int, int]
) -> tuple[dict[Polynomial, int], list[tuple[Fraction, int, int]]] | None:
    """Things that are not 0 whose product with the rest reduces to 0, as few as possible.

    What the formulas divide by is tried first: that is the factor a person would multiply with.
    """
    ring = basis.ring
    every = [name(n) for n in sorted(known.nonzero)] + known.factors
    divided = {
        c.polynomial for c in known.ground.conditions if c.kind == "meaning" and c.sign == "nonzero"
    }

    def steps_for(powers: Mapping[Polynomial, int]) -> list[tuple[Fraction, int, int]] | None:
        whole, basis.work = basis.work, Work(LIFT)
        try:
            terms = dict(left)
            for factor, power in powers.items():
                for _ in range(power):
                    terms = basis.times(terms, ring.terms(factor)[1])
            done, _, steps = basis.reduce(terms)
        except OutOfWork:  # the product is too long; that ends this attempt and not the search
            return None
        finally:
            spent, basis.work = basis.work.done, whole
        whole.spend(spent)
        return None if done else steps

    # what is divided by r^7 takes seven times r to be a polynomial
    high = max((p for own in known.premises for m in own.zero.terms for _, p in m), default=0)
    powers_to_try = (1, 2, 3, 4, high) if high > 4 else (1, 2, 3, 4)
    choices = [[f for f in every if f in divided], every]
    for factors, power in ((f, p) for f in choices if f for p in powers_to_try):
        powers = dict.fromkeys(factors, power)
        if steps_for(powers) is not None:
            break
    else:
        return None
    for factor in factors:
        while powers[factor]:
            powers[factor] -= 1
            if steps_for(powers) is None:
                powers[factor] += 1
                break
    powers = {f: p for f, p in powers.items() if p}
    steps = steps_for(powers)
    assert steps is not None
    return powers, steps


def _shows(known: Known, left: Polynomial) -> bool:
    assert known.ground.goal is not None
    return relates(known.ground.goal.relation, known.ground.sign(left)[0])


def _refuted(known: Known, blocks: Sequence[Sequence[str]], limit: int) -> Proof | None:
    """Suppose the target has an inverse; if 1 = 0 follows, a power of the target is 0.

    The things that are not 0 get an inverse too, so the search is complete: ``None`` means that
    no identity exists. Where something small is dropped only the target itself will do, so it is
    asked whether that is left when the premises are taken away.
    """
    inverse = {f"1/({f})": f for f in [name(n) for n in sorted(known.nonzero)] + known.factors}
    over = "1/target"
    plain = known.target.constant() is not None or bool(known.ground.small)
    unknown = [] if plain else [over]
    ring = Ring([unknown + list(inverse)] * bool(unknown or inverse) + [list(b) for b in blocks])
    given = [p.zero for p in known.premises]
    given += [name(key) * f - ONE for key, f in inverse.items()]
    given += [name(over) * known.target - ONE] * len(unknown)
    work = Work(limit)
    basis = known.basis(ring, given, work)
    basis.complete()
    below, wanted = (1, {0: 1}) if unknown else ring.terms(known.target)
    left, _, steps = basis.reduce(wanted)
    if left:
        return None
    size, factor, multipliers = basis.explain(steps)
    kept = {i: m for i, m in multipliers.items() if i < len(known.premises)}
    parts = {over: known.target, **inverse} if unknown else inverse
    tops = {key: max((m.degree(key) for m in kept.values()), default=0) for key in parts}
    if unknown and not tops[over]:
        tops[over] = 1
    cleared = {i: _cleared(m, parts, tops) for i, m in kept.items()}
    for key, f in inverse.items():
        if tops[key]:
            factor[f] = factor.get(f, 0) + tops[key]
    return tidied(known, size * below, factor, tops.get(over, 1), cleared, ZERO)


def _cleared(
    polynomial: Polynomial, parts: Mapping[str, Polynomial], tops: Mapping[str, int]
) -> Polynomial:
    """With ``1/f`` in the place of its name, times ``f`` to the highest power of any ``1/f``."""
    out = ZERO
    for monomial, coefficient in polynomial.terms.items():
        powers = {n: p for n, p in monomial if n in parts}
        term = Polynomial({tuple((n, p) for n, p in monomial if n not in parts): coefficient})
        for key, top in tops.items():
            term = term * parts[key] ** (top - powers.get(key, 0))
        out = out + term
    return out


def tidied(
    known: Known,
    size: Fraction,
    factor: Mapping[Polynomial, int],
    power: int,
    multipliers: Mapping[int, Polynomial],
    rest: Polynomial,
) -> Proof:
    """The proof of ``factor * (target^power - rest) = sum of multipliers / size``, simplified."""
    parts = {i: m * (1 / size) for i, m in multipliers.items() if m}
    left: dict[Polynomial, int] = {}
    for f, times in factor.items():
        step = 1 if known.equation or known.ground.sign(f)[0] == "positive" else 2
        kept = times
        while kept >= step:
            less = {i: m.divided(f**step) for i, m in parts.items()}
            if any(m is None for m in less.values()):
                break
            parts, kept = {i: m for i, m in less.items() if m}, kept - step
        if kept:
            left[f] = kept
    product = tuple(sorted(left.items(), key=lambda item: str(item[0])))
    return Proof(
        product,
        power,
        (((*product, (rest, 1)), ONE),) if rest else (),
        tuple((known.premises[i].key, m) for i, m in sorted(parts.items())),
    )
