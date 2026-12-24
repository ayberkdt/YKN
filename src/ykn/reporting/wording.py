"""Evidence, scopes and formulas in the words of a reader, for :mod:`ykn.reporting.page`.

Nothing here decides anything. A formula is set as people write it (:func:`typeset`) only where
that cannot change what it says; whoever shows it keeps the text as it was written beside it.
"""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from typing import Any, Final

from ykn.evidence.scope import ends, number, range_of
from ykn.reporting.markup import Html, join, raw, tag

__all__ = [
    "KINDS",
    "LISTED",
    "NO_BREAK",
    "as_written",
    "asked",
    "begun",
    "either",
    "grouped",
    "kind",
    "nth",
    "places",
    "region",
    "shows",
    "some",
    "stands",
    "typeset",
    "value",
    "where",
]

#: Most places, records or tests that one sentence names.
LISTED: Final = 3
#: The evidence kinds as a reader would call them: one, several, and what a passing one does.
KINDS: Final = {
    "reference_existence": (
        "a check that the reference exists",
        "checks that the reference exists",
        "found it",
    ),
    "source_text_review": ("a reading of the source", "readings of the source", "confirm(s) it"),
    "equation_to_code_review": (
        "a comparison of the code with its equation",
        "comparisons of the code with its equation",
        "confirm(s) it",
    ),
    "analytic_derivation": ("a derivation on paper", "derivations on paper", "give(s) it"),
    "formal_proof": ("a machine-checked proof", "machine-checked proofs", "give(s) it"),
    "code_test": ("a test", "tests", "show(s) it"),
    "independent_numerical_test": (
        "an independent calculation",
        "independent calculations",
        "agree(s)",
    ),
    "convergence_study": ("a convergence study", "convergence studies", "show(s) it"),
    "certified_numeric_bound": (
        "a certified numerical bound",
        "certified numerical bounds",
        "show(s) it",
    ),
    "experimental_validation": (
        "a comparison with measurements",
        "comparisons with measurements",
        "show(s) it",
    ),
    "benchmark": ("a benchmark", "benchmarks", "show(s) it"),
    "data_license_review": (
        "a check of the licence of the data",
        "checks of the licence of the data",
        "found it in order",
    ),
}


# --- formulas ----------------------------------------------------------------------------------

NO_BREAK: Final = "\N{NO-BREAK SPACE}"
_MINUS: Final = "\N{MINUS SIGN}"
_TIMES: Final = "\N{MULTIPLICATION SIGN}"
_PLAIN: Final = r"\d+(?:\.\d+)?"
_POWER_OF_TEN: Final = r"([-+]?)0*(\d+)(?!\w|\.\d|\^| ?\*\*)"
#: Short words that follow a number and are no unit.
_WORDS: Final = "to|in|at|of|is|or|on|by|as|and|for|the|are|its|has|per|log"
_FORMULAS: Final[tuple[tuple[re.Pattern[str], str], ...]] = tuple(
    (re.compile(pattern), instead)
    for pattern, instead in (
        (r"(?<![<=>!])<=(?![<=>])", "\N{LESS-THAN OR EQUAL TO}"),
        (r"(?<![<=>!])>=(?![<=>])", "\N{GREATER-THAN OR EQUAL TO}"),
        (r"(?<![<=>!])!=(?![<=>])", "\N{NOT EQUAL TO}"),
        (r"\+/-", "\N{PLUS-MINUS SIGN}"),
        # a minus between two terms, not a dash between two words
        (
            r"(?<=[\w)|]) - (?=[\w(|])(?!(?<=[A-Za-z]{3} - )[A-Za-z]{3})",
            f"{NO_BREAK}{_MINUS}{NO_BREAK}",
        ),
        # a sign: before a number, or after what only a term can follow
        (r"(?<![\w)\]-])-(?=\.?\d)|(?:(?<=[=(<>,])|(?<=[=(<>,] ))-(?=[A-Za-z(])", _MINUS),
        # a power with a whole exponent, as Python writes it
        (r"(?<=[\w)]) ?\*\* ?(?=[-+\N{MINUS SIGN}]?\d+(?![\w^]|\.\d))", "^"),
        (r"(?<=[\w)|] )\*(?= [\w(|])", _TIMES),
        # a factor beside its number, unless the product goes on; not in a divisor, where a
        # reader would take both for it: 1 / 2*x is not 1 / (2 x)
        (
            rf"(?<![\w./^*])(?<!\^\N{{MINUS SIGN}})(?<!e[-+])(?<!/ )({_PLAIN})\*"
            r"(?=\(|[A-Za-z][\w.]*(?![\w.*]))",
            f"\\1{NO_BREAK}",
        ),
        (rf"(?<![\w.^])1(?:\.0)?e{_POWER_OF_TEN}", "10^\\1\\2"),
        # for the same reason 1 / 4e3 stays as it is
        (rf"(?<![\w.^/])(?<!/ )({_PLAIN})e{_POWER_OF_TEN}", f"\\1 {_TIMES} 10^\\2\\3"),
        # a unit stays with its number
        (rf"(?<=\d) (?=(?!(?:{_WORDS})\b)[A-Za-z%\N{{DEGREE SIGN}}]{{1,3}}(?!\w))", NO_BREAK),
    )
)
#: Derivatives, in a text that quotes nothing: a closing quote looks the same.
_QUOTED: Final = re.compile(r"(?<![\w'])'(?=\w)")
_PRIMES: Final = (
    (re.compile(r"(?<![\w'])([A-Za-z])''(?![\w'])"), "\\1\N{DOUBLE PRIME}"),
    (re.compile(r"(?<![\w'])([A-Za-z])'(?![\w'])"), "\\1\N{PRIME}"),
)
_POWER: Final = re.compile(
    r"(?<=[\w)|\N{PRIME}\N{DOUBLE PRIME}])\^([-+\N{MINUS SIGN}]?\d+)(?![\w^]|\.\d)"
)


def typeset(text: str) -> Html:
    """``text`` with its formulas as people write them: ``<=``, ``n^2``, ``1e-12``, ``f''``."""
    for pattern, instead in (*_FORMULAS, *(() if _QUOTED.search(text) else _PRIMES)):
        text = pattern.sub(instead, text)
    pieces = _POWER.split(text)  # every second one is an exponent
    return join(
        tag("sup", piece.removeprefix("+").replace("-", _MINUS)) if index % 2 else piece
        for index, piece in enumerate(pieces)
    )


def as_written(text: str) -> list[tuple[str, str]]:
    """The text itself, where :func:`typeset` changes more than its spaces."""
    changed = typeset(text).replace(NO_BREAK, " ") != raw(text)
    return [("As written", text)] if changed else []


# --- numbers and lists -------------------------------------------------------------------------


def grouped(text: str) -> str:
    """The digits of a written number in threes, from five of them on."""
    whole, dot, rest = text.partition(".")
    if re.fullmatch(r"-?\d{5,}", whole) and re.fullmatch(r"\d*", rest):
        return f"{int(whole):,}".replace(",", "\N{NARROW NO-BREAK SPACE}") + dot + rest
    return text


def value(found: Any) -> str:
    if isinstance(found, bool) or not isinstance(found, int | float):
        return grouped(found) if isinstance(found, str) and number(found) else str(found)
    if isinstance(found, float) and found.is_integer() and abs(found) < 1e15:
        found = int(found)
    return grouped(str(found))


def either(listed: Sequence[str], word: str = "or") -> str:
    """``a, b or c``."""
    if len(listed) < 2:
        return "".join(listed)
    return f"{', '.join(listed[:-1])} {word} {listed[-1]}"


def some(listed: Sequence[str]) -> str:
    more = len(listed) - LISTED
    return "; ".join(listed[:LISTED]) + (f"; and {more} more" if more > 0 else "")


def nth(index: int) -> str:
    words = ("first", "second", "third", "fourth", "fifth", "sixth", "seventh", "eighth", "ninth")
    return f"the {words[index]} claim" if index < len(words) else f"claim {index + 1}"


def begun(sentence: str) -> str:
    return sentence[:1].upper() + sentence[1:]


# --- scopes ------------------------------------------------------------------------------------


def _one(name: str, constraint: Mapping[str, Any]) -> str:
    ((form, found),) = constraint.items()
    if form == "any":
        return f"any {name}"
    if form in ("interval", "quantity"):
        low, high = found if form == "interval" else found["interval"]
        unit = "" if form == "interval" else f"{NO_BREAK}{found['unit']}"
        if low == high:
            return f"{name} = {value(low)}{unit}"
        return f"{name} from {value(low)} to {value(high)}{unit}"
    if form == "version_range":
        low, high = found
        return f"{name} from version {low}" + ("" if high is None else f" to below {high}")
    # a decimal string in a set is text, as versions are
    shown = [v if form == "set" and isinstance(v, str) else value(v) for v in found]
    if len(shown) > 6:
        shown = [*shown[:5], f"{len(shown) - 5} more"]
    return f"{name} = {either(shown)}"


def where(scope: Mapping[str, Any]) -> str:
    """The cases of a scope: ``altitude from 0 to 84 000 m, n = 8 or 64``."""
    return ", ".join(_one(name, scope[name]) for name in sorted(scope))


def region(found: Mapping[str, Any]) -> str:
    """A region that :func:`~ykn.evidence.coverage.lacking` leaves: ``n between 10 and 20``."""
    said = []
    for name in sorted(found):
        form, ends = next(iter(found[name].items()))  # what qualifies them comes after
        if form in ("interval", "open_interval"):
            left, right = found[name].get("closed", (False, False))
            start = "from" if left else "above" if right else "between"
            end = "to" if right else "to below" if left else "and"
            said.append(f"{name} {start} {value(ends[0])} {end} {value(ends[1])}")
        elif form == "versions_from":
            below = found[name]["below"]
            said.append(f"{name} from version {ends}" + (f" to below {below}" if below else ""))
        else:
            said.append(f"any {name}" if form == "any" else f"{name} = {value(ends)}")
    return ", ".join(said) or "every case"


def places(scopes: Sequence[Mapping[str, Any]]) -> str:
    """Several scopes; ranges of one quantity in their order, with its name once."""
    said = list(dict.fromkeys(map(where, scopes)))
    names = {name for scope in scopes for name in scope}
    if len(said) < 2 or len(names) != 1:
        return some(said)
    (name,) = names
    if not all(scope and range_of(scope[name]) for scope in scopes):
        return some(said)
    ordered = sorted(scopes, key=lambda scope: ends(range_of(scope[name]) or [0, 0]))
    first, *rest = dict.fromkeys(map(where, ordered))
    said = [first, *(other.removeprefix(f"{name} ") for other in rest)]
    return either(said, "and") if len(said) <= LISTED else some(said)


# --- evidence ----------------------------------------------------------------------------------


def kind(name: str) -> str:
    return KINDS[name][0] if name in KINDS else name


def shows(name: str, count: int) -> str:
    """What ``count`` passing records of a kind do: ``a test shows it``, ``2 tests show it``."""
    one, several, does = KINDS.get(name, (name, f"records of {name}", "show(s) it"))
    if count == 1:
        return f"{one} {does.replace('(s)', 's')}"
    return f"{count} {several} {does.replace('(s)', '')}"


def asked(requirement: Mapping[str, Any], inside: bool = False) -> str:
    """The evidence that a claim asks for."""
    if "kind" in requirement:
        return kind(str(requirement["kind"]))
    ((how, listed),) = requirement.items()
    text = either([asked(part, True) for part in listed], "and" if how == "all_of" else "or")
    return f"({text})" if inside and len(listed) > 1 else text


# --- states -------------------------------------------------------------------------------------


def stands(row: Mapping[str, Any], cases: Sequence[Mapping[str, Any]]) -> tuple[str, str]:
    """The state of a claim in a sentence, and its mark."""
    scope, support = row["scope"], row["support"]
    if support == "supported":
        if not scope:
            return "Shown. It does not say for which cases.", "shown"
        many = "both" if len(cases) == 2 else f"all {len(cases)}"
        at = f"in {many} cases, " if len(cases) > 1 else "for "
        return f"Shown {at}{where(scope)}.", "shown"
    if support == "contradicted":
        return "Contradicted: it fails in a case it speaks of.", "fails"
    if support == "review_required":
        return "Someone has to decide: something speaks against it.", "asks"
    if not scope:
        return "Not shown yet. It does not say for which cases.", "hole"
    met = sum(bool(case["requirement_met"]) for case in cases)
    if met:
        return f"Not shown yet: only {met} of {len(cases)} cases.", "hole"
    return "Not shown yet.", "hole"
