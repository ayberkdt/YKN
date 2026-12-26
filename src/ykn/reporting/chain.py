"""What rests on what, in words: ``ykn why``, ``ykn impact`` and ``ykn theory code`` (ADR-0051)."""

from __future__ import annotations

from collections.abc import Collection, Iterable, Mapping, Sequence
from textwrap import wrap
from typing import Any, Final

from ykn.chain.code import Computed, Statement
from ykn.chain.graph import KINDS, Chain, Key, Node

__all__ = ["code_report", "impact", "why"]

Report = tuple[dict[str, Any], list[str]]
_WIDTH: Final = 98
#: Most entries of one list.
_MOST: Final = 12

#: How the state of an entry of a theory is said in front of it.
_IN_FRONT: Final = {
    "follows": "follows",
    "differs": "does NOT follow",
    "missing": "no such function",
    "agrees": "agrees, not derived",
    "open": "not decided",
    "unread": "not read",
}


def _fold(text: str, first: str, rest: str) -> list[str]:
    return wrap(
        text,
        _WIDTH,
        initial_indent=first,
        subsequent_indent=rest,
        break_long_words=False,
        break_on_hyphens=False,
    ) or [first.rstrip()]


# --- ykn theory code -----------------------------------------------------------------------------


def code_report(found: Sequence[Computed], *, short: bool = False) -> Report:
    """What the functions of a theory compute; ``short`` leaves out what is in order."""
    lines: list[str] = []
    for own in found:
        gives = ", ".join(own.link.gives.values())
        symbol = own.symbol or own.link.function
        if short and own.verdict == "follows":
            lines.append(f"  follows: code.{own.link.name}: {symbol} gives {gives}")
            continue
        lines.append(f"  {_IN_FRONT[own.verdict]}: code.{own.link.name}: {symbol} gives {gives}")
        lines += _about(own)
    payload = {"code": [code_dict(own) for own in found]}
    return payload, lines


def _about(own: Computed) -> list[str]:
    lines: list[str] = []
    if own.reason:
        lines += _fold(own.reason, "      ", "        ")
    for s in own.statements:
        when = f" when {s.when}" if s.when else ""
        if s.verdict == "never":
            lines += _fold(f"the theory rules out its way{when}", "      ", "        ")
            continue
        if s.verdict == "follows" and s.says == _trivial(s.says):
            continue
        lines += _fold(f"{s.says}{when}", "      ", "        ")
        lines += _why_not(s)
    if own.verdict == "follows":
        lines += _fold(f"from {_ways(own.ways)}", "      ", "        ")
    elif own.verdict == "agrees":
        text = f"by the numbers it needs {_ways(own.ways)}"
        lines += _fold(text, "      ", "        ")
    for name in own.relies:
        other = own.theory.code[name]
        text = f"as long as {other.function} gives {', '.join(other.gives.values())}"
        lines += _fold(f"{text} (code.{name})", "      ", "        ")
    if own.constants:
        said = ", ".join(f"{n} = {v} stands for {q}" for n, v, q in own.constants)
        lines += _fold(said, "      ", "        ")
    if own.defaults:
        said = ", ".join(f"{n}={v}" for n, v in own.defaults)
        lines += _fold(f"read for {said}, the default", "      ", "        ")
    for when, error in own.refuses:
        text = f"it raises {error} when {when}, which the theory does not exclude"
        lines += _fold(text, "      ", "        ")
    if own.link.claim and own.verdict != "follows":
        lines.append(f"      claim {own.link.claim} is to show it")
    elif own.verdict in ("agrees", "unread"):
        lines.append('      claim = "..." can name what shows it')
    return lines


def _trivial(says: str) -> str:
    """The statement when both of its sides are the same text."""
    left, _, right = says.partition(" = ")
    return says if left == right else ""


def _why_not(s: Statement) -> list[str]:
    if s.example is not None:
        point = ", ".join(f"{n} = {v}" for n, v in s.example.values)
        text = f"with {point} the function gives {s.example.code}, the theory {s.example.theory}"
        lines = _fold(text, "        ", "          ")
        if s.example.factor is not None:
            text = f"it gives {s.example.factor} times what the theory says, wherever it was tried"
            lines += _fold(text, "        ", "          ")
        for name, first in s.example.instead:
            text = f"it agrees with the theory with {name} in the place of {first}"
            lines += _fold(text, "        ", "          ")
        return lines
    if s.verdict == "agrees":
        text = f"the same at {s.points} points in forty digits, and no derivation was found"
        return _fold(f"{text}: {s.note}" if s.note else text, "        ", "          ")
    if s.verdict == "open":
        return _fold(s.note or "no point could be tried", "        ", "          ")
    return []


def _ways(ways: Sequence[Sequence[str]]) -> str:
    return "; or from ".join(", ".join(way) or "the definitions alone" for way in ways)


def code_dict(own: Computed) -> dict[str, Any]:
    return {
        "entry": own.link.name,
        "function": own.symbol or own.link.function,
        "path": own.path or None,
        "line": own.line or None,
        "gives": dict(own.link.gives),
        "verdict": own.verdict,
        "reason": own.reason or None,
        "ways": [list(way) for way in own.ways] if own.verdict in ("follows", "agrees") else [],
        "relies_on": list(own.relies),
        "claim": own.link.claim,
        "constants": [{"name": n, "value": v, "stands_for": q} for n, v, q in own.constants],
        "raises": [{"when": w, "error": e} for w, e in own.refuses],
        "statements": [
            {
                "part": s.part or None,
                "when": s.when or None,
                "says": s.says,
                "verdict": s.verdict,
                "ways": [list(way) for way in s.ways],
                "ways_complete": s.complete,
                "by_numbers": s.by_numbers,
                "points": s.points,
                "example": None
                if s.example is None
                else {
                    "values": dict(s.example.values),
                    "code_gives": s.example.code,
                    "theory_gives": s.example.theory,
                    "factor": s.example.factor,
                    "agrees_with": [
                        {"assumption": n, "in_the_place_of": f} for n, f in s.example.instead
                    ],
                },
                "note": s.note or None,
            }
            for s in own.statements
        ],
    }


# --- ykn why -------------------------------------------------------------------------------------


def why(chain: Chain, key: Key) -> Report:
    """What a node rests on, down to what is taken for granted."""
    node = chain.node(key)
    lines = _title(node)
    if node.kind == "function":
        lines += _why_function(chain, node)
    elif node.kind == "code":
        lines += ["", *_why_code(chain, node)]
    elif node.kind == "result":
        lines += ["", *_why_result(chain, node)]
    elif node.kind == "claim":
        lines += _why_claim(chain, node)
    elif node.kind == "note" and node.ways:
        lines += ["", "It rests on", *_rows(chain, sorted(node.ways[0]))]
    elif node.kind == "assumption":
        lines += _why_assumption(chain, node)
    lines += _also(chain, key)
    reached = _reached(chain, key)
    return {"node": _dict(node), "rests_on": [_dict(chain.node(k)) for k in reached]}, lines


def _reached(chain: Chain, key: Key) -> list[Key]:
    out: dict[Key, None] = {}
    waiting = [key]
    while waiting:
        for way in chain.node(waiting.pop(0)).ways:
            for other in sorted(way):
                if other not in out and other != key:
                    out[other] = None
                    waiting.append(other)
    return list(out)


def _title(node: Node) -> list[str]:
    head = f"{node.name}  ({KINDS[node.kind]}{f', {node.where}' if node.where else ''})"
    lines = [head]
    if node.says and node.kind != "code":
        lines += _fold(node.says, "    ", "      ")
    if node.kind in ("result", "claim", "note"):
        lines.append(f"    {node.stands}")
    return lines


def _why_function(chain: Chain, node: Node) -> list[str]:
    lines: list[str] = []
    for name in node.more["computes"]:
        lines += ["", *_why_code(chain, chain.node(("code", name)))]
    lines.append("")
    for claim_id in node.more["claims"]:
        own = chain.node(("claim", claim_id))
        lines += _fold(f"claimed: {own.says}: {own.stands}  [{claim_id}]", "", "    ")
    if not node.more["claims"]:
        lines.append("Nothing is claimed of it.")
    below = sorted(k for way in node.ways for k in way if k[0] == "function")
    if below:
        lines += ["", "It calls", *_rows(chain, below)]
    cited = sorted(k for way in node.ways for k in way if k[0] == "source")
    if cited:
        lines += ["", "It cites", *(f"    {name}" for _, name in cited)]
    return lines


def _why_code(chain: Chain, node: Node) -> list[str]:
    found: Computed = node.more["computed"]
    theory = node.name.partition(":")[0]
    gives = ", ".join(_with_meaning(found, text) for text in found.link.gives.values())
    lines = _fold(f"It gives {gives}, by the theory {theory}: {node.stands}", "", "    ")
    for s in found.statements:
        if s.verdict == "never" or _trivial(s.says):
            continue
        lines += _fold(s.says + (f" when {s.when}" if s.when else ""), "    ", "      ")
        lines += _why_not(s) if s.verdict == "differs" else []
    if found.verdict in ("follows", "agrees"):
        first = "because of" if node.state == "holds" else "by the numbers it needs"
        lines += _assumed(chain, node.ways, f"  {first}")
    for name in found.relies:
        other = chain.node(("code", f"{theory}:code.{name}"))
        lines += _fold(f"as long as {other.says}: it {other.stands}", "  ", "    ")
    if found.link.claim:
        own = chain.node(("claim", found.link.claim))
        lines += _fold(f"claim {own.name} {own.stands}", "  ", "    ")
    return lines


def _with_meaning(found: Computed, text: str) -> str:
    quantity = found.theory.quantities.get(text.rstrip("'"))
    return f"{text} ({quantity.means})" if quantity is not None and quantity.means else text


def _why_result(chain: Chain, node: Node) -> list[str]:
    if node.state != "holds":
        theory = node.name.partition(":")
        return [f"Next: ykn theory needs {node.where} {theory[2]}"]
    return _assumed(chain, node.ways, "It rests on")


def _why_assumption(chain: Chain, node: Node) -> list[str]:
    lines = [f"    {node.more['basis']}" + (f": {m}" if (m := node.more["means"]) else "")]
    if node.more["instead_of"]:
        lines.append(f"    another choice for {node.more['instead_of']}, not in force")
    lines += [f"    source: {name}" for way in node.ways for _, name in way]
    return lines


def _why_claim(chain: Chain, node: Node) -> list[str]:
    lines = []
    tests: Sequence[str] = node.more.get("tests", ())
    if tests:
        lines += ["", "Shown by", *(f"    {test}" for test in tests[:_MOST])]
        lines += [f"    and {len(tests) - _MOST} more"] if len(tests) > _MOST else []
    below = sorted(k for way in node.ways for k in way)
    if below:
        lines += ["", "It is about", *_rows(chain, below)]
    return lines


def _assumed(chain: Chain, ways: Sequence[Collection[Key]], first: str) -> list[str]:
    """The assumptions of each way, one a line, in the order of the theory."""
    lines: list[str] = []
    for k, way in enumerate(ways):
        own = [chain.node(key) for key in chain.ordered(way) if key[0] in ("assumption", "result")]
        lines.append(f"{first[: len(first) - len(first.lstrip())]}or" if k else first)
        if not own:
            lines.append("    the definitions alone")
        width = max((len(n.name.partition(":")[2]) for n in own), default=0)
        for n in own:
            basis = n.more.get("basis", "result")
            means = f": {n.more['means']}" if n.more.get("means") else ""
            text = f"{n.name.partition(':')[2]:<{width}}  {n.says}   ({basis}{means})"
            lines += _fold(text, "    ", " " * (width + 8))
    return lines


def _also(chain: Chain, key: Key) -> list[str]:
    """Under which other names the same thing is recorded."""
    same = sorted(chain.same.get(key, frozenset()) - {key})
    if not same:
        return []
    said = ", ".join(f"{name} ({KINDS[kind]})" for kind, name in same)
    return ["", *_fold(f"Recorded as well as {said}", "", "    ")]


def _rows(chain: Chain, keys: Iterable[Key]) -> list[str]:
    nodes = [chain.node(key) for key in keys]
    lines = []
    for node in nodes[:_MOST]:
        text = node.name + (f"  {node.says}" if node.says else "")
        if node.stands and node.kind != "assumption":
            text += f": {node.stands}"
        if node.kind == "function":
            text = node.name + _function_state(chain, node)
        lines += _fold(text, "    ", "        ")
    if len(nodes) > _MOST:
        lines.append(f"    and {len(nodes) - _MOST} more (--json lists all)")
    return lines


def _function_state(chain: Chain, node: Node) -> str:
    said = []
    for name in node.more["computes"]:
        own = chain.node(("code", name))
        said.append(f"gives {', '.join(own.more['computed'].link.gives.values())}, {own.stands}")
    claims = [chain.node(("claim", c)) for c in node.more["claims"]]
    if claims:
        shown = sum(c.state == "holds" for c in claims)
        said.append(f"{len(claims)} claim{'s' * (len(claims) > 1)}, {shown} shown")
    return f"  {'; '.join(said)}" if said else ""


# --- ykn impact ----------------------------------------------------------------------------------


def impact(chain: Chain, keys: Collection[Key]) -> Report:
    """What has to be looked at again when some things do not hold."""
    withdrawn = chain.as_one(keys)
    nodes = chain.whole()
    gone = chain.fallen(keys)
    lines = [line for key in keys for line in _title(chain.node(key))]
    for key in keys:
        lines += _also(chain, key)
    fallen = [nodes[k] for k in gone if k not in withdrawn]
    lines.append("")
    if not fallen:
        lines.append("Nothing rests on it.")
    for title, own in _sections(chain, fallen):
        lines.append(title)
        lines += _fallen_rows(own, gone)
        lines.append("")
    kept = _still(chain, nodes, gone, withdrawn)
    if kept:
        lines.append("Still follows without it")
        lines += _fallen_rows(kept, {})
        lines.append("")
    payload = {
        "withdrawn": [{"kind": k, "name": n} for k, n in sorted(withdrawn)],
        "falls": [
            {
                **_dict(node),
                "misses": [{"kind": k, "name": n} for k, n in sorted(gone[node.key])],
            }
            for node in fallen
        ],
        "still_holds": [_dict(node) for node in kept],
    }
    return payload, lines[:-1] if lines and not lines[-1] else lines


def _sections(chain: Chain, fallen: Sequence[Node]) -> Iterable[tuple[str, list[Node]]]:
    titles: Mapping[tuple[str, bool], str] = {
        ("assumption", True): "Assumptions that lose their source",
        ("result", True): "Results that no longer follow",
        ("result", False): "Results that are open already, and could need it",
        ("code", True): "Functions of which it is no longer shown what they give",
        ("code", False): "Functions of which that was not shown before either",
        ("function", True): "Functions whose values rest on it",
        ("claim", True): "Claims that are shown and have to be looked at again",
        ("claim", False): "Claims that are not shown yet",
        ("condition", True): "Conditions of methods",
        ("note", True): "Notes",
        ("note", False): "Notes that are not grounded anyway",
    }
    for (kind, holds), title in titles.items():
        own = [n for n in fallen if n.kind == kind and (n.state in ("holds", "given")) == holds]
        if own:
            by_key = {node.key: node for node in own}
            yield title, [by_key[key] for key in chain.ordered(by_key)]


def _fallen_rows(nodes: Sequence[Node], gone: Mapping[Key, frozenset[Key]]) -> list[str]:
    lines = []
    for node in nodes[:_MOST]:
        text = f"{node.name}: {node.says}" if node.says else node.name
        if node.kind == "code":
            text = f"{node.says}  [{node.name}]"
        missing = sorted(n for k, n in gone.get(node.key, ()) if k == "function")
        if node.kind == "function" and missing:
            text += f"  (calls {', '.join(missing[:3])}{' ...' if len(missing) > 3 else ''})"
        lines += _fold(text, "    ", "        ")
    if len(nodes) > _MOST:
        lines.append(f"    and {len(nodes) - _MOST} more (--json lists all)")
    return lines


def _still(
    chain: Chain,
    nodes: Mapping[Key, Node],
    gone: Mapping[Key, frozenset[Key]],
    withdrawn: Collection[Key],
) -> list[Node]:
    """The results and functions of the theories concerned that stand all the same."""
    theories = {name.partition(":")[0] for kind, name in withdrawn if kind == "assumption"}
    kept = [
        key
        for key, node in nodes.items()
        if key[0] in ("result", "code")
        and key not in gone
        and node.state == "holds"
        and key[1].partition(":")[0] in theories
    ]
    return [nodes[key] for key in chain.ordered(kept)]


def _dict(node: Node) -> dict[str, Any]:
    return {
        "kind": node.kind,
        "name": node.name,
        "says": node.says or None,
        "state": node.state,
        "stands": node.stands or None,
        "where": node.where or None,
        "ways": [[{"kind": k, "name": n} for k, n in sorted(way)] for way in node.ways],
    }
