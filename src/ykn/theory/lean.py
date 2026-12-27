"""A derivation as a Lean theorem, so that a second program can check it (ADR-0046).

The theorem has one hypothesis for everything that the derivation uses and no other. It holds in
every field of characteristic 0, so for the rational, the real and the complex numbers. The proof
is the identity that YKN found, step by step: Lean does not search, it multiplies out. Only core
Lean is needed (``Lean.Grind``), no library.

What Lean cannot know is written next to the hypothesis: that an equation is the rate of change of
an assumption, that a name stands for a square root, and that something is not 0 because its parts
are positive.

A result that holds up to a power that is dropped becomes an exact theorem: what was dropped
stands in it as a last term. ``e^2 = 0`` as a hypothesis would make ``e`` zero in a field.

A result about vectors becomes one theorem for each component. Lean gets the components as
numbers of their own, ``r_x`` for ``r.x``, and so it does with changes: ``E_x_y`` is ``E.x_y``.
"""

from __future__ import annotations

import re
from collections.abc import Collection, Iterator, Mapping, Sequence
from fractions import Fraction
from typing import Final

from ykn.theory.document import Theory
from ykn.theory.formulas import FUNCTIONS, Formula, Node, Ratio, factors_of, ratio
from ykn.theory.polynomials import ZERO, Polynomial, digits
from ykn.theory.proofs import Ground, Key, Proof, target
from ykn.theory.signs import STRICT

__all__ = ["HEAD", "theorem"]

HEAD: Final = """/-!
Theorems whose hypotheses are the assumptions of a theory, written by `ykn theory lean`.
Each proof is an identity between polynomials that Lean multiplies out (ADR-0046).
-/

open Lean.Grind

-- the theorems share one field, also those that need less of it
set_option linter.unusedSectionVars false
-- what a result divides by is said to be not 0, also where 1/0 = 0 would do for the proof
set_option linter.unusedVariables false
-- an identity with a hundred terms takes more than a tactic is given
set_option maxHeartbeats 4000000

namespace Theories

variable {Number : Type} [Field Number] [IsCharP Number 0]

/-- What multiplies to 0 and is not 0 leaves 0. -/
theorem cancel {a b : Number} (product : a * b = 0) (nonzero : a ≠ 0) : b = 0 := by
  rcases Field.of_mul_eq_zero product with zero | zero
  · exact absurd zero nonzero
  · exact zero

/-- One factor of a product, when the other one is not 0. -/
theorem solve {a b c : Number} (product : a * b = c) (nonzero : a ≠ 0) : b = c * a⁻¹ := by
  grind

/-- Two things are equal when nothing is left of their difference. -/
theorem equal {a b : Number} (apart : a - b = 0) : a = b := by
  grind

/-- What is left of the difference of two sides, times what both are divided by. -/
theorem put {a b c d w : Number} (apart : a = c * w + b) (done : c = d) : a = b + d * w := by
  grind

/-- The two sides of a result, when nothing is left. -/
theorem same {a b c w : Number} (apart : a = c * w + b) (done : c = 0) : a = b := by
  grind
"""

#: Words that Lean keeps for itself.
# fmt: off
_KEPT: Final = frozenset((
    "Prop", "Sort", "Type", "abbrev", "at", "attribute", "axiom", "bif", "break", "by", "calc",
    "catch", "class", "coinductive", "continue", "def", "deriving", "do", "dsimproc", "elab",
    "else", "end", "example", "exists", "export", "extends", "finally", "for", "forall", "from",
    "fun", "generalizing", "have", "haveI", "hiding", "if", "import", "in", "include", "inductive",
    "infix", "infixl", "infixr", "initialize", "instance", "let", "letI", "local", "macro", "match",
    "matches", "meta", "mut", "mutual", "namespace", "nofun", "nomatch", "noncomputable", "nonrec",
    "notation", "omit", "opaque", "open", "partial", "postfix", "prefix", "private", "protected",
    "public", "renaming", "repeat", "return", "scoped", "seal", "section", "show", "simproc",
    "sorry", "structure", "suffices", "syntax", "then", "theorem", "try", "universe", "unless",
    "unsafe", "unseal", "until", "using", "variable", "where", "while", "with",
))
# fmt: on
#: How tightly an expression binds: a power of a sum needs brackets, and so does one of a power.
_SUM, _PRODUCT, _POWER, _ATOM = 1, 2, 3, 4
#: Names that the proofs below use for themselves.
_OWN: Final = re.compile(
    rf"(zero|nonzero|fact|over|inverse|norm|{'|'.join(FUNCTIONS)})_\d+"
    r"|product|identity|done|apart|cancel|solve|equal|put|same|Number"
)


class _Names:
    """Names of quantities and functions as Lean identifiers.

    ``taken`` are the names of the hypotheses. A quantity with such a name, or with one that the
    proof uses, gets a line at its end.
    """

    def __init__(self, quantities: Collection[str], taken: Collection[str]) -> None:
        self.quantities = frozenset(quantities)
        self.taken = set(taken)
        self.given: dict[str, str] = {}
        self.calls: dict[str, str] = {}

    def of(self, quantity: str) -> str:
        if "(" in quantity:
            word = quantity.partition("(")[0]
            return self.calls.setdefault(quantity, f"{word}_{len(self.calls) + 1}")
        base = quantity.rstrip("'")
        if base not in self.given:
            own, others = base.replace(".", "_"), self.taken | self.quantities - {base}
            while own in others or _OWN.fullmatch(own):
                own += "_"
            self.given[base] = own
            self.taken.add(own)
        return _quoted(self.given[base], quantity[len(base) :])

    def polynomial(self, polynomial: Polynomial) -> str:
        if not polynomial:
            return "0"
        out = ""
        for monomial, coefficient in polynomial.ordered():
            number = Fraction(coefficient)
            size = abs(number)
            parts = [] if size == 1 and monomial else [_number(size)]
            parts += [self.of(n) + (f"^{p}" if p > 1 else "") for n, p in monomial]
            sign = "-" if number < 0 else "+"
            term = " * ".join(parts)
            out += f" {sign} {term}" if out else ("-" if sign == "-" else "") + term
        return out

    def node(self, theory: Theory, node: Node, inside: int = _SUM) -> str:
        """The expression as it was written, with ``a * b⁻¹`` for ``a/b``.

        ``inside`` says how tightly the place where it is put binds; what binds less gets
        brackets.
        """
        kind, parts = node.kind, node.parts
        if not _met(theory, node):  # Lean cannot tell of what kind these numbers are
            text, level = _reckoned(theory.reader.value(node))
        elif kind == "name":
            text, level = self.of(node.text), _ATOM
        elif kind in ("rate", "change", "call"):
            text, level = self.worked_out(theory.reader.value(node))
        elif kind == "power":
            text, level = f"{self.node(theory, parts[0], _ATOM)}^{node.power}", _POWER
        elif kind == "negate":
            inner = self.node(theory, parts[0], _PRODUCT)
            text, level = _negative(inner, parts[0].kind == "power"), _SUM
        elif kind in ("add", "subtract"):
            right = self.node(theory, parts[1], _PRODUCT if kind == "subtract" else _SUM)
            sign = "+" if kind == "add" else "-"
            text, level = f"{self.node(theory, parts[0])} {sign} {right}", _SUM
        else:
            left = self.node(theory, parts[0], _PRODUCT)
            if kind == "times":
                right = self.node(theory, parts[1], _POWER)
            else:
                right = self.under(theory, parts[1], _PRODUCT)
            text, level = f"{left} * {right}", _PRODUCT
        return f"({text})" if level < inside else text

    def under(self, theory: Theory, node: Node, inside: int) -> str:
        """One over a written expression, factor by factor."""
        if node.kind == "times":
            text = " * ".join(self.under(theory, part, _PRODUCT) for part in node.parts)
            level = _PRODUCT
        elif node.kind == "power":
            text = f"{self.under(theory, node.parts[0], _ATOM)}^{node.power}"
            level = _POWER
        else:
            text, level = f"{self.node(theory, node, _ATOM)}⁻¹", _ATOM
        return f"({text})" if level < inside else text

    def worked_out(self, value: Ratio) -> tuple[str, int]:
        """A value that YKN reckoned, and how tightly its text binds."""
        text, terms = self.ratio(value), value.top.terms
        if value.below:
            return text, _PRODUCT
        if len(terms) != 1:
            return text, _ATOM  # it is 0, or a sum that has brackets
        ((monomial, coefficient),) = terms.items()
        if coefficient < 0:
            power = coefficient == -1 and len(monomial) == 1 and monomial[0][1] > 1
            return _negative(text[1:], power), _SUM
        if len(monomial) + (coefficient != 1) > 1:
            return text, _PRODUCT
        return text, _POWER if monomial and monomial[0][1] > 1 else _ATOM

    def ratio(self, value: Ratio) -> str:
        text = self.polynomial(value.top)
        if len(value.top.terms) > 1:
            text = f"({text})"
        return " * ".join([text, *(self.inverse(f, p) for f, p in value.below)])

    def inverse(self, factor: Polynomial, power: int) -> str:
        text = self.polynomial(factor)
        text = f"({text})" if len(factor.terms) > 1 else text
        return f"{text}⁻¹" + (f"^{power}" if power > 1 else "")


def _negative(text: str, power: bool) -> str:
    """``-x^2`` says to Lean that ``x^2`` is a whole number, unless something else speaks for it."""
    return f"-({text} : Number)" if power else f"-{text}"


def _reckoned(value: Ratio) -> tuple[str, int]:
    """The value of an expression without quantities, and how tightly its text binds."""
    number = Fraction(value.top.constant() or 0)
    if number.denominator != 1:
        return f"{digits(number.numerator)} * {digits(number.denominator)}⁻¹", _PRODUCT
    return digits(number), _ATOM if number >= 0 else _SUM


def _number(value: Fraction) -> str:
    if value.denominator == 1:
        return digits(value.numerator)
    return f"({digits(value.numerator)} * {digits(value.denominator)}⁻¹)"


def _hypotheses(ground: Ground, proof: Proof) -> dict[str, str]:
    """The name in Lean of every premise that is written as a hypothesis."""
    out: dict[str, str] = {}
    for key, _ in proof.multipliers:
        if key in ground.dropping:
            continue
        part = Key.of(key)
        own = part.entry in ground.formulas
        word = part.entry.replace(".", "_") if own else f"fact_{len(out) + 1}"
        if own:
            word += f"_along_{part.along}" if part.along else ""
            word += "_rate" * part.times
        while word in out.values() or (own and _OWN.fullmatch(word)):
            word += "_"
        out[key] = word
    return out


def _quoted(word: str, rates: str = "") -> str:
    return f"«{word}{rates}»" if word in _KEPT else word + rates


def _met(theory: Theory, node: Node) -> set[str]:
    """The names that a written part has in Lean: a function of something is one name."""
    if node.kind == "name":
        return {node.text}
    if node.kind in ("rate", "change", "call"):
        value = theory.reader.value(node)
        return {n for p in (value.top, *(f for f, _ in value.below)) for n in p.names()}
    return {n for part in node.parts for n in _met(theory, part)}


def _divisors(theory: Theory, node: Node) -> Iterator[Polynomial]:
    """What a written part divides by, but not what is divided by inside of a function."""
    if node.kind == "call":
        return
    if node.kind in ("rate", "change"):
        yield from (factor for factor, _ in theory.reader.value(node).below)
        return
    for part in node.parts:
        yield from _divisors(theory, part)
    if node.kind == "over":
        yield from factors_of(theory.reader.value(node.parts[1]).top)[1]


def _inverses(theory: Theory, names: _Names, goal: Formula) -> list[tuple[str, str]]:
    """What a result divides by as it is written, and in the words of the other steps.

    ``(a - b)⁻¹`` and ``(b - a)⁻¹`` are two unknown things to Lean until somebody says what they
    have to do with each other.
    """
    out: dict[str, str] = {}
    waiting = [goal.right, goal.left]
    while waiting:
        node = waiting.pop()
        if node.kind in ("call", "rate", "change"):
            continue
        waiting += node.parts[::-1]
        under = [node.parts[1]] if node.kind == "over" else []
        while under:
            by = under.pop()
            if by.kind in ("times", "power"):
                under += by.parts
            if by.kind in ("times", "power") or not _met(theory, by):
                continue
            value = theory.reader.value(by)
            size, factors = factors_of(value.top)
            text = f"{names.node(theory, by, _ATOM)}⁻¹"
            plain = names.ratio(Ratio(value.bottom() * (1 / size), tuple(factors.items())))
            if plain not in (text, f"1 * {text}"):
                out.setdefault(text, plain)
    return list(out.items())


def _one_quotient(goal: Formula) -> bool:
    """Whether the result says that a rate of change is 0, or a change with the place.

    YKN writes the rate as one quotient, so nothing in it has to be cancelled. That what it
    divides by is not 0 would be a hypothesis that the proof does not use.
    """
    left, right = goal.left, goal.right
    changes = left.kind in ("rate", "change")
    return changes and right.kind == "number" and not Fraction(right.text)


def _changed(key: Key) -> str:
    """Which change of an assumption a premise is."""
    if not key.along:
        return f"the rate of change of {key.entry}, worked out by YKN"
    ways = [f"along {axis}" for axis in key.along] + ["in time"] * key.times
    return f"how {key.entry} changes {' and '.join(ways)}, worked out by YKN"


def theorem(ground: Ground, proof: Proof, title: str, means: str = "", end: str = "") -> str | None:
    """The Lean text of one derivation; ``None`` for a proof of a kind that is not written.

    ``end`` is the component of the result that the derivation is for, ``.x`` or nothing.
    """
    goal = ground.goal
    if goal is None or goal.relation != "=" or proof.power != 1 or proof.rest:
        return None
    theory, hypotheses = ground.theory, _hypotheses(ground, proof)
    names = _Names(theory.quantities, hypotheses.values())
    met = {n for side in (goal.left, goal.right) for n in _met(theory, side)}
    zeros: list[tuple[str, str, str, str]] = []  # hypothesis, its statement, polynomial, remark
    conditions: dict[Polynomial, str] = {}
    used: list[tuple[str, Polynomial, Polynomial]] = []
    dropped = ZERO
    for key, multiplier in proof.multipliers:
        premise = ground.premise(key)
        assert premise is not None
        if key in ground.dropping:
            dropped = dropped + multiplier * premise.zero
            continue
        part = Key.of(key)
        formula, base = ground.formulas.get(part.entry), premise.origin or ""
        word = _quoted(hypotheses[key])
        polynomial = names.polynomial(premise.zero)
        if formula is not None and key == part.entry:
            own = theory.assumptions.get(base) or theory.results[base]
            says = _statement(theory, names, formula)
            remark = own.means
            if base in theory.near:  # the theorem of that name says what is left over
                remark = f"{remark or base}: up to what is dropped, see the theorem {base}"
            for side in (formula.left, formula.right):
                met |= _met(theory, side)
                for by in _divisors(theory, side):
                    conditions.setdefault(by, "a formula divides by it")
        elif formula is not None:
            says, remark = f"{polynomial} = 0", _changed(part)
        else:
            says, remark = f"{polynomial} = 0", key
        zeros.append((word, says, polynomial, remark))
        used.append((word, multiplier, premise.zero))
    if not _one_quotient(goal):
        for side in (goal.left, goal.right):
            for by in _divisors(theory, side):
                conditions.setdefault(by, "the result divides by it")
    for factor, _ in proof.factor:
        sign, why = ground.size(factor)
        near = " and what is small is small enough" if factor.names() & ground.small else ""
        text = "because " + ", ".join(c.says for c in why) + near
        if sign not in STRICT and (also := ground.vanishing(factor)) is not None:
            text = "where it is 0 both sides are, because " + ", ".join(c.says for c in also)
        conditions.setdefault(factor, text)
    zero = target(goal)
    quantities = sorted(
        {n for _, m, z in used for n in m.names() | z.names()}
        | met
        | zero.names()
        | dropped.names()
        | {n for c in conditions for n in c.names()}
    )
    component = f" ({end[1:]} component)" if end else ""
    lines = [f"/-- {means or goal.text}{component} -/", f"theorem {_quoted(title)}{end}"]
    if quantities:
        lines.append(f"    ({' '.join(names.of(n) for n in quantities)} : Number)")
    for word, says, _, remark in zeros:
        lines += [f"    -- {remark}"] if remark else []
        lines.append(f"    ({word} : {says})")
    words = {}
    for i, (factor, why_) in enumerate(conditions.items(), 1):
        words[factor] = f"nonzero_{i}"
        lines += [f"    -- {why_}", f"    (nonzero_{i} : {names.polynomial(factor)} ≠ 0)"]
    rest = ratio(dropped, dict(proof.factor))
    under = dict(rest.below)
    for factor, power in goal.difference.below:
        under[factor] = under.get(factor, 0) + power
    more = f" + {names.ratio(Ratio(rest.top, tuple(under.items())))}" if dropped else ""
    lines.append(f"    : {_statement(theory, names, goal)}{more} := by")
    if zero:
        lines += _identity(names, proof, zeros, used, (zero, rest), words)
        lines += _conclusion(theory, names, goal, zero, rest, words)
    else:  # both sides are the same expression, written in two ways
        lines.append("  grind")
    return "\n".join(lines) + "\n"


def _statement(theory: Theory, names: _Names, formula: Formula) -> str:
    left, right = (names.node(theory, side) for side in (formula.left, formula.right))
    if not _met(theory, formula.left) | _met(theory, formula.right):
        left = f"({left} : Number)"  # nothing else says of what kind the numbers are
    return f"{left} = {right}"


def _identity(
    names: _Names,
    proof: Proof,
    zeros: Sequence[tuple[str, str, str, str]],
    used: Sequence[tuple[str, Polynomial, Polynomial]],
    ends: tuple[Polynomial, Ratio],
    words: Mapping[Polynomial, str],
) -> list[str]:
    """The identity in steps. Each step sees only what it needs, so that nothing is searched.

    ``ends`` is what is 0 by the identity, and what it is instead when a power was dropped. The
    factors that both have in common are taken off first, so nothing is multiplied by an inverse
    that is then taken away again.
    """
    zero, rest = ends
    lines = []
    given = [word for word, _, _, _ in zeros]
    for i, (word, says, polynomial, _) in enumerate(zeros, 1):
        if says == f"{polynomial} = 0":
            lines.append(f"  have zero_{i} := {word}")
            continue
        others = [w for w in given if w != word] + [f"zero_{j}" for j in range(1, i)]
        clear = f"clear {' '.join(others)}; " if others else ""
        lines.append(f"  have zero_{i} : ({polynomial} : Number) = 0 := by {clear}grind")
    zeroed = [f"zero_{i}" for i in range(1, len(zeros) + 1)]
    # a longer one first: g = 0 would change g*t - v = 0 before that is used
    texts = {text: f"zero_{i}" for i, (_, _, text, _) in enumerate(zeros, 1)}
    in_turn = [texts[text] for text in sorted(texts, key=len, reverse=True)]
    everything = " ".join([*given, *zeroed])
    kept = dict(rest.below) if rest.top else {}
    inner = f"({names.polynomial(zero)})"
    for factor, power in kept.items():
        for _ in range(power):
            inner = f"({names.polynomial(factor)}) * ({inner})"
    product, cancel = (
        f"({inner} - ({names.polynomial(rest.top)}))" if rest.top else inner,
        "product",
    )
    for factor, power in proof.factor:
        for _ in range(power - kept.get(factor, 0)):
            product = f"({names.polynomial(factor)}) * ({product})"
    for factor, power in reversed(proof.factor):
        for _ in range(power - kept.get(factor, 0)):
            cancel = f"cancel ({cancel}) {words[factor]}"
    combination = " + ".join(
        f"({names.polynomial(m)}) * ({polynomial})"
        for (_, m, _), (_, _, polynomial, _) in zip(used, zeros, strict=True)
    )
    clear = f"clear {everything}; " if everything else ""
    lines += [
        f"  have product : ({product} : Number) = 0 := by",
        f"    have identity : ({product} : Number) = {combination or '0'} := by {clear}grind",
        f"    rw [{', '.join(['identity', *in_turn])}]",
        f"    {clear}grind",
    ]
    if rest.top:
        value = f"({names.polynomial(rest.top)})"
        cancel = f"equal ({cancel})"
        for factor, power in reversed(list(kept.items())):
            for _ in range(power):
                cancel = f"solve ({cancel}) {words[factor]}"
                value = f"({value} * {names.inverse(factor, 1)})"
    else:
        value = "0"
    lines += [
        f"  have done : ({names.polynomial(zero)} : Number) = {value} := {cancel}",
        f"  clear product {everything}".rstrip(),
    ]
    return lines


def _conclusion(
    theory: Theory,
    names: _Names,
    goal: Formula,
    zero: Polynomial,
    rest: Ratio,
    words: Mapping[Polynomial, str],
) -> list[str]:
    """From the polynomial that is 0 to the two sides of the result as they were written."""
    left, right = (names.node(theory, side, _PRODUCT) for side in (goal.left, goal.right))
    under = [names.inverse(f, p) for f, p in goal.difference.below]
    whole = f"({names.polynomial(zero)}) * ({' * '.join(under) or '1'})"
    idle = [w for f, w in words.items() if f not in goal.divides_by]
    clear = f"clear {' '.join(['done', *idle])}; "
    lines = [
        f"  have inverse_{i} : ({text} : Number) = {plain} := by {clear}grind"
        for i, (text, plain) in enumerate(_inverses(theory, names, goal), 1)
    ]
    lines.append(f"  have apart : ({left} : Number) = {whole} + {right} := by {clear}grind")
    if not rest.top:
        return [*lines, "  exact same apart done"]
    inverses = [names.inverse(f, 1) for f, _ in (*goal.difference.below, *rest.below)]
    return [
        *lines,
        f"  refine (put apart done).trans (congrArg ({right} + ·) ?_)",
        f"  clear done apart {' '.join(words.values())}".rstrip(),
        *(f"  generalize {text} = over_{i}" for i, text in enumerate(dict.fromkeys(inverses), 1)),
        "  grind",
    ]
