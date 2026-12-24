"""Do supported component claims give a claim about the whole? (ADR-0029)

A composition document names component claims in the order in which their results feed each
other, and writes what each one guarantees as linear inequalities between named quantities::

    {"schema": "ykn-composition/1",
     "composition_id": "lunar.position_error",
     "proposition": "the position error after a day is at most 1 m between 20 and 100 km",
     "scope": {"altitude": {"quantity": {"interval": [20, 100], "unit": "km"}},
               "dtype": {"set": ["float64"]}},
     "units": {"accel_error": "nm/s^2", "position_error": "m"},
     "components": [
        {"claim_id": "lunar.surrogate#accuracy", "gives": ["accel_error"],
         "guarantee": [{"terms": {"accel_error": 1}, "op": ">=", "value": 0},
                       {"terms": {"accel_error": 1}, "op": "<=", "value": 1}]},
        {"claim_id": "orbit.propagate#error_growth", "gives": ["position_error"],
         "rename": {"acc": "accel_error"},
         "guarantee": [{"terms": {"position_error": 1, "accel_error": -0.5},
                        "op": "<=", "value": 0.2}]}],
     "guarantee": [{"terms": {"position_error": 1}, "op": "<=", "value": 1}]}

``scope`` is the target scope of the whole, as in a claim. ``gives`` names the quantities a
component produces; ``rename`` maps the dimensions of its claim to the names used here.
``assume`` may add inequalities, for the whole or for one component, and ``units`` gives the
units of quantities that ``scope`` does not name.

The argument is assume-guarantee reasoning, decided exactly (:mod:`ykn.evidence.linear`):

* A component assumes the target scope of its claim, since that is where its guarantee was
  shown, and its own ``assume``. All of it must follow from the scope and assumptions of the
  whole and from the guarantees of the components before it. Nothing can rest on what comes
  later, so the argument is not circular.
* For every input still allowed some output must meet a component's guarantee. Otherwise
  anything would follow, for some inputs or for all.
* The guarantee of the whole must follow from all of it.
* Every component claim must be ``supported``.

What this does not show is that the inequalities say what the claims say, or that a dimension
a claim does not mention is irrelevant to it. The report puts each proposition beside its
guarantee and lists those dimensions, so that a reader can judge both.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from decimal import Decimal, localcontext
from fractions import Fraction
from typing import Any, Final

from ykn.catalog.constraints import check_conditions
from ykn.contracts.spec import Condition
from ykn.evidence.linear import Conflict, Derived, Row, eliminate, follows, largest, point, row
from ykn.evidence.scope import contains, plain, validate_scope
from ykn.evidence.scope import number as _numeric
from ykn.evidence.studybase import Invalid

__all__ = [
    "COMPOSITION_SCHEMA",
    "VERDICTS",
    "all_hold",
    "evaluate",
    "joint_confidence",
    "scope_text",
    "stated_level",
]

COMPOSITION_SCHEMA: Final = "ykn-composition/1"
#: The verdicts, worst first.
VERDICTS: Final = ("vacuous", "not_shown", "open", "holds")
_MAX_COMPONENTS: Final = 32
_MAX_CONSTRAINTS: Final = 32
_MAX_TERMS: Final = 32
_MAX_VARIABLES: Final = 48
_MAX_ROWS: Final = 256
_ID: Final = re.compile(r"[a-z][a-z0-9_]*(\.[a-z][a-z0-9_]*)*")
_VARIABLE: Final = re.compile(r"[A-Za-z_][A-Za-z0-9_.\-]{0,79}")
_NUMBER: Final = re.compile(r"-?\d{1,60}(\.\d{1,60})?([eE][-+]?\d{1,3})?|-?\d{1,60}/[1-9]\d{0,59}")
_OPS: Final = ("<", "<=", "==", ">=", ">")
_ONE: Final = Fraction(1)
_FIELDS: Final = frozenset(
    {"schema", "composition_id", "proposition", "scope", "units", "assume"}
    | {"components", "guarantee"}
)
_NEEDED: Final = _FIELDS - {"units", "assume"}


# --- reading ----------------------------------------------------------------------------------


@dataclass(frozen=True)
class _Stated:
    """One constraint as its author wrote it, and as rows."""

    text: str
    op: str
    rows: tuple[Row, ...]


@dataclass(frozen=True)
class _Component:
    claim_id: str
    gives: tuple[str, ...]
    rename: Mapping[str, str]
    assume: tuple[_Stated, ...]
    guarantee: tuple[_Stated, ...]


def _shown(value: Fraction) -> str:
    """``value`` exactly, as a short decimal when it has one, else as a fraction."""
    if value.denominator == 1 and abs(value.numerator) < 10**9:
        return str(value.numerator)
    with localcontext() as context:
        context.prec = 40
        near = (Decimal(value.numerator) / Decimal(value.denominator)).normalize()
    return f"{near:g}" if Fraction(near) == value else str(value)


def _side(terms: Mapping[str, Fraction]) -> str:
    parts = []
    for name, factor in terms.items():
        size = "" if abs(factor) == 1 else f"{_shown(abs(factor))}*"
        parts.append(f"{'-' if factor < 0 else '+'} {size}{name}")
    text = " ".join(parts).removeprefix("+ ")
    return "-" + text[2:] if text.startswith("- ") else text


def _rational(value: Any, name: str) -> Fraction:
    """The number as it is written: ``0.1`` is one tenth, not the nearest binary fraction."""
    text = repr(value) if isinstance(value, float) else str(value)
    if _NUMBER.fullmatch(text) is None:  # true, null and lists are no numbers either
        raise Invalid(f"{name} must be a number of at most 60 digits")
    return Fraction(text)


def _stated(found: Any, where: str, owner: str, *, least: int = 0) -> tuple[_Stated, ...]:
    if not isinstance(found, list) or not least <= len(found) <= _MAX_CONSTRAINTS:
        raise Invalid(f"{where} must be a list of {least} to {_MAX_CONSTRAINTS} constraints")
    out = []
    for index, item in enumerate(found):
        at = f"{where}[{index}]"
        if not isinstance(item, Mapping) or set(item) != {"terms", "op", "value"}:
            raise Invalid(f"{at} must have terms, op and value")
        terms, op = item["terms"], item["op"]
        if not isinstance(terms, Mapping) or not 1 <= len(terms) <= _MAX_TERMS:
            raise Invalid(f"{at}.terms must name 1 to {_MAX_TERMS} variables")
        if op not in _OPS:
            raise Invalid(f"{at}.op must be one of {', '.join(_OPS)}")
        read: dict[str, Fraction] = {}
        for name, factor in terms.items():
            if not isinstance(name, str) or _VARIABLE.fullmatch(name) is None:
                raise Invalid(f"{at}.terms: {name!r} is not a variable name")
            read[name] = _rational(factor, f"{at}.terms.{name}")
            if read[name] == 0:
                raise Invalid(f"{at}.terms.{name} must not be zero")
        value = _rational(item["value"], f"{at}.value")
        text = f"{_side(read)} {op} {_shown(value)}"
        out.append(_Stated(text, op, tuple(row(read, op, value, f"{owner}: {text}"))))
    return tuple(out)


def _names(found: Any, where: str) -> dict[str, str]:
    if not isinstance(found, Mapping) or not all(
        isinstance(k, str) and isinstance(v, str) and 0 < len(v) <= 80 for k, v in found.items()
    ):
        raise Invalid(f"{where} must map names to texts")
    return dict(found)


def _components(found: Any) -> list[_Component]:
    if not isinstance(found, list) or not 1 <= len(found) <= _MAX_COMPONENTS:
        raise Invalid(f"components must be a list of 1 to {_MAX_COMPONENTS} entries")
    out = []
    for index, item in enumerate(found):
        at = f"components[{index}]"
        if (
            not isinstance(item, Mapping)
            or not {"claim_id", "gives", "guarantee"} <= set(item)
            or not set(item) <= {"claim_id", "gives", "guarantee", "assume", "rename"}
            or not isinstance(item["claim_id"], str)
        ):
            raise Invalid(f"{at} has claim_id, gives, guarantee and may have assume and rename")
        owner, gives = item["claim_id"], item["gives"]
        if (
            not isinstance(gives, list)
            or not gives
            or not all(isinstance(g, str) and _VARIABLE.fullmatch(g) for g in gives)
        ):
            raise Invalid(f"{at}.gives must be a list of variable names")
        out.append(
            _Component(
                owner,
                tuple(gives),
                _names(item.get("rename", {}), f"{at}.rename"),
                _stated(item.get("assume", []), f"{at}.assume", owner),
                _stated(item["guarantee"], f"{at}.guarantee", owner, least=1),
            )
        )
    return out


def _check_names(
    argument: _Argument, components: Sequence[_Component], goals: Sequence[_Stated]
) -> None:
    """Every quantity is an input of the whole or given by one component before it is used."""
    known = argument.known

    def used(stated: Iterable[_Stated], who: str) -> None:
        for name in sorted({n for s in stated for r in s.rows for n in r.terms} - known):
            raise Invalid(f"{who} uses {name}, which the whole does not state and nothing gives")

    for component in components:
        used(component.assume, f"{component.claim_id}.assume")
        for name in component.gives:
            if name in known:
                raise Invalid(f"{component.claim_id} gives {name}, which is known before it")
            known.add(name)
        used(component.guarantee, f"{component.claim_id}.guarantee")
    used(goals, "guarantee")


# --- the argument -----------------------------------------------------------------------------


@dataclass
class _Argument:
    """What is known so far, and why the composition does not hold."""

    rows: list[Row]
    scope: Mapping[str, Mapping[str, Any]]
    units: Mapping[str, str]
    vacuous: list[str] = field(default_factory=list)
    not_shown: list[str] = field(default_factory=list)
    open: list[str] = field(default_factory=list)

    @property
    def known(self) -> set[str]:
        return {name for r in self.rows for name in r.terms}

    def _bound(self, found: Derived, terms: Mapping[str, Fraction], *, below: bool) -> Any:
        """One bound found and the rows it is the sum of; ``below``: a lower bound of -terms."""
        side = _side({n: -c for n, c in terms.items()} if below else terms)
        sign = (">" if below else "<") + ("" if found.strict else "=")
        return {
            "bound": f"{side} {sign} {_shown(-found.bound if below else found.bound)}",
            "from": [
                {"times": _shown(t), "of": self.rows[i].source}
                for i, t in sorted(found.times.items())
                if t
            ],
        }

    def show(self, who: str, stated: _Stated) -> dict[str, Any]:
        """The derivation of one constraint; a failure is noted with a point that shows it."""
        bounds = []
        for number, goal in enumerate(stated.rows):
            found = follows(self.rows, goal)
            if not isinstance(found, Derived):
                self.not_shown.append(
                    f"{who} {stated.text}, which does not follow: at {_at(found)} everything "
                    "stated before it holds and it does not"
                )
                return {"constraint": stated.text, "shown": False, "bounds": []}
            below = stated.op in (">", ">=") or number == 1
            bounds.append(self._bound(found, goal.terms, below=below))
        return {"constraint": stated.text, "shown": True, "bounds": bounds}

    def show_scope(
        self, claim_id: str, dimension: str, name: str, constraint: Mapping[str, Any]
    ) -> dict[str, Any]:
        """Is this component used only where its claim was shown? One dimension of its scope."""
        wanted = f"{name} within {scope_text(constraint)}"
        given = self.scope.get(name)
        if given is not None and contains({name: constraint}, {name: given}) == "true":
            own = f"{name} within {scope_text(given)}"
            bound = {"bound": own, "from": [{"times": "1", "of": f"scope: {own}"}]}
            return {"constraint": wanted, "shown": True, "bounds": [bound]}
        up, down = {name: _ONE}, {name: -_ONE}
        high = largest(self.rows, up) if name in self.known else None
        low = largest(self.rows, down) if name in self.known else None
        if high is not None and low is not None:
            if _inside((-low.bound, high.bound), constraint, self.units.get(name)):
                bounds = [self._bound(low, down, below=True), self._bound(high, up, below=False)]
                return {"constraint": wanted, "shown": True, "bounds": bounds}
            why = f"here it lies within [{_shown(-low.bound)}, {_shown(high.bound)}]"
            stated, unit = _unit(constraint), self.units.get(name)
            if stated != unit:
                why += f"; its unit is {unit or 'not stated'} here, {stated or 'not stated'} there"
        elif given is not None:
            why = f"the whole is about {name} within {scope_text(given)}"
        else:
            why = f"nothing before it bounds {name}"
        renamed = "" if name == dimension else f" (its {dimension})"
        self.not_shown.append(f"{claim_id} was shown only for {wanted}{renamed}; {why}")
        return {"constraint": wanted, "shown": False, "bounds": []}

    def accept(self, component: _Component) -> None:
        """Add a guarantee, unless some allowed input leaves it no output."""
        given = [r for stated in component.guarantee for r in stated.rows]
        try:
            shadow = eliminate(given, component.gives, _MAX_ROWS)
        except ValueError as exc:
            raise Invalid(f"{component.claim_id}: {exc}") from None
        for goal in shadow:
            found = follows(self.rows, goal)
            if not isinstance(found, Derived):
                self.vacuous.append(
                    f"at {_at(found)} no value of {', '.join(component.gives)} meets the "
                    f"guarantee of {component.claim_id}"
                )
                return
        self.rows.extend(given)


def _at(values: Mapping[str, Fraction]) -> str:
    listed = [f"{name} = {_shown(value)}" for name, value in sorted(values.items())]
    return ", ".join(listed[:8]) + (", ..." if len(listed) > 8 else "") or "any point"


def _unit(constraint: Mapping[str, Any]) -> str | None:
    quantity = constraint.get("quantity")
    return str(quantity["unit"]) if isinstance(quantity, Mapping) else None


def _ends(constraint: Mapping[str, Any]) -> tuple[Fraction, Fraction] | None:
    """The smallest and largest number of a scope constraint, or ``None``."""
    ((kind, value),) = constraint.items()
    if kind == "quantity":
        value = value["interval"]
    elif kind not in ("interval", "points", "set"):
        return None
    if not value or any(_text(v, kind) for v in value):
        return None
    read = [_rational(v, kind) for v in value]
    return min(read), max(read)


def _text(value: Any, kind: str) -> bool:
    """Whether a listed value is no number; in a ``set`` a decimal string is text."""
    return _numeric(value) is None or (kind == "set" and isinstance(value, str))


def _inside(
    here: tuple[Fraction, Fraction], constraint: Mapping[str, Any], unit: str | None
) -> bool:
    ends = _ends(constraint)
    if ends is None or _unit(constraint) != unit:
        return False
    ((kind, value),) = constraint.items()
    if kind in ("points", "set"):  # tested values: the variable must be one of them
        return here[0] == here[1] and here[0] in [_rational(v, kind) for v in value]
    return ends[0] <= here[0] and here[1] <= ends[1]


def scope_text(constraint: Mapping[str, Any]) -> str:
    """One scope constraint in words: ``[20, 100] km``, ``{float64}``, ``versions 2.0 <= v``."""

    def said(value: Any) -> str:
        number = isinstance(value, int | float) and not isinstance(value, bool)
        return _shown(_rational(value, "scope")) if number else str(value)

    ((kind, value),) = constraint.items()
    if kind == "any":
        return "any value"
    if kind == "quantity":
        low, high = value["interval"]
        return f"[{said(low)}, {said(high)}] {value['unit']}"
    if kind == "interval":
        return f"[{said(value[0])}, {said(value[1])}]"
    if kind == "version_range":
        return f"versions {value[0]} <= v" + (f" < {value[1]}" if value[1] is not None else "")
    return "{" + ", ".join(said(v) for v in value) + "}"


def _whole(document: Mapping[str, Any]) -> _Argument:
    """The scope and the assumptions of the whole as the first rows."""
    scope = document["scope"]
    try:
        validate_scope(scope)
    except ValueError as exc:
        raise Invalid(f"scope: {exc}") from None
    scope = plain(scope)
    units = _names(document.get("units", {}), "units")
    rows: list[Row] = []
    for name, constraint in scope.items():
        ends = _ends(constraint)
        unit = _unit(constraint)
        if unit is not None and units.setdefault(name, unit) != unit:
            raise Invalid(f"units gives {name} in {units[name]}, scope in {unit}")
        if ends is None:
            continue
        if _VARIABLE.fullmatch(name) is None:
            raise Invalid(f"scope: {name!r} is not a variable name")
        text = f"scope: {name} within {scope_text(constraint)}"
        rows += row({name: _ONE}, ">=", ends[0], text) + row({name: _ONE}, "<=", ends[1], text)
    for stated in _stated(document.get("assume", []), "assume", "assumed"):
        rows.extend(stated.rows)
    return _Argument(rows, scope, units)


#: Studies that test a hypothesis. Their ``confidence`` says how often a right result passes; a
#: wrong one passes with a probability that nobody states, so it bounds nothing.
_TESTS: Final = frozenset({"nees"})


def stated_level(record: Mapping[str, Any]) -> str | None:
    """With what probability the interval or bound of an audit row holds, if it says so."""
    study = record.get("study") or {}
    values = study.get("values")
    stated = values.get("confidence") if isinstance(values, Mapping) else None
    if stated is None or study.get("kind") in _TESTS:
        return None
    return _shown(_rational(stated, "confidence"))


def all_hold(levels: Iterable[str | None]) -> dict[str, Any] | None:
    """How likely it is at least that all of these intervals and bounds hold.

    Each fails with probability at most one minus its level; the sum bounds the probability
    that any of them does (Boole), whatever their dependence. ``None`` when none has a level.
    """
    stated = [Fraction(level) for level in levels if level is not None]
    if not stated:
        return None
    risk = sum((1 - level for level in stated), Fraction(0))
    return {"records": len(stated), "at_least": _shown(max(Fraction(0), 1 - risk))}


def joint_confidence(evidence: Iterable[Mapping[str, Any]]) -> dict[str, Any] | None:
    """:func:`all_hold` of what these audit rows state."""
    return all_hold(map(stated_level, evidence))


def evaluate(
    document: Mapping[str, Any],
    claims: Mapping[str, Mapping[str, Any]],
    conditions: Mapping[str, Sequence[Condition] | None],
) -> dict[str, Any]:
    """Judge one composition document against the claim rows of an audit.

    ``conditions`` are the declared conditions of the method of each claim, ``None`` when it
    declares none completely. A document that cannot be read raises
    :class:`~ykn.evidence.studybase.Invalid`.
    """
    if document.get("schema") != COMPOSITION_SCHEMA:
        raise Invalid(f"schema must be {COMPOSITION_SCHEMA}")
    if not _NEEDED <= set(document) <= _FIELDS:
        raise Invalid(f"a composition has the fields {', '.join(sorted(_FIELDS))}")
    name, proposition = document["composition_id"], document["proposition"]
    if not isinstance(name, str) or _ID.fullmatch(name) is None or len(name) > 200:
        raise Invalid("composition_id must be dotted lower-case names")
    if not isinstance(proposition, str) or not 0 < len(proposition.strip()) <= 1000:
        raise Invalid("proposition must be a text of at most 1000 characters")
    components = _components(document["components"])
    goals = _stated(document["guarantee"], "guarantee", "whole", least=1)
    argument = _whole(document)
    _check_names(argument, components, goals)
    used = argument.known | {g for c in components for g in c.gives}
    count = len(argument.rows) + sum(len(s.rows) for c in components for s in c.guarantee)
    if len(used) > _MAX_VARIABLES or count > _MAX_ROWS:
        raise Invalid(f"more than {_MAX_VARIABLES} variables or {_MAX_ROWS} inequalities")

    start = point(argument.rows)
    if isinstance(start, Conflict):
        clash = "; ".join(argument.rows[i].source for i in sorted(start.times))
        argument.vacuous.append(f"the assumptions of the whole cannot hold together: {clash}")
    rows: list[dict[str, Any]] = []
    found: dict[str, Mapping[str, Any]] = {}
    for component in components:
        owner, claim = component.claim_id, claims.get(component.claim_id)
        scope = {} if claim is None else claim["scope"]
        if claim is None:
            argument.open.append(f"no claim {owner} in the audit")
        else:
            found[owner] = claim
            if claim["support"] != "supported":
                argument.open.append(f"{owner} is {claim['support']}")
            if not scope:
                argument.open.append(
                    f"{owner} states no target scope, so it is not known where its guarantee was "
                    "shown (its contract or a claim file states one)"
                )
            for name in sorted(component.rename.keys() - scope.keys()):
                argument.not_shown.append(f"rename names {name}, no dimension of {owner}")
        needs = []
        if not argument.vacuous:
            for dimension, constraint in sorted(scope.items()):
                if "any" not in constraint:
                    other = component.rename.get(dimension, dimension)
                    needs.append(argument.show_scope(owner, dimension, other, constraint))
            needs += [argument.show(f"{owner} needs", s) for s in component.assume]
            argument.accept(component)
        rows.append(
            {
                "claim_id": owner,
                "support": "unknown" if claim is None else claim["support"],
                "proposition": None if claim is None else claim["proposition"],
                "gives": list(component.gives),
                "guarantee": [s.text for s in component.guarantee],
                "needs": needs,
                # dimensions of the whole that its claim does not mention: irrelevant or unknown
                "silent_on": []
                if claim is None
                else sorted(set(argument.scope) - {component.rename.get(d, d) for d in scope}),
            }
        )
    shown = []
    if not argument.vacuous:
        shown = [argument.show("the whole promises", s) for s in goals]
    stated = {claim_id: conditions.get(claim_id) for claim_id in found}
    declared = [c for listed in stated.values() for c in listed or ()]
    together = check_conditions(declared)
    if together["status"] == "unsat":
        clash = "; ".join(f"{c['condition_id']}: {c['constraint']}" for c in together["conflict"])
        argument.vacuous.append(f"the conditions of the methods cannot hold together: {clash}")
    reasons = {
        "vacuous": argument.vacuous,
        "not_shown": argument.not_shown,
        "open": argument.open,
    }
    verdict = next((v for v in VERDICTS if reasons.get(v)), "holds")
    return {
        "composition_id": name,
        "proposition": proposition,
        "verdict": verdict,
        "reasons": [reason for v in VERDICTS for reason in reasons.get(v, ())],
        "scope": dict(argument.scope),
        "assume": [s.text for s in _stated(document.get("assume", []), "assume", "assumed")],
        "components": rows,
        "guarantee": shown or [{"constraint": s.text, "shown": False, "bounds": []} for s in goals],
        "conditions": sorted({c.id for c in declared}),
        "conditions_not_declared": sorted(name for name, c in stated.items() if c is None),
        "joint_confidence": joint_confidence(
            record
            for claim in found.values()
            for record in claim.get("evidence", ())
            if record.get("supports")
        ),
    }
