"""Hybrid search: catalogued methods and the source code they live in, ranked together.

``method find`` answers "which methods perform this operation?" and needs the operation's exact
name. Before writing code, an agent usually has only words ("trapezoid integral", "gaussian
cubature"). This module ranks two kinds of hit for those words in one list:

* **catalog**: a method record, matched on its identifier, operation, summary, limitations,
  conditions and claims. The implementing function is attached, not listed twice.
* **code**: a function in the source roots that no method record names. It has no contract and
  no evidence; it is listed so that an existing implementation is found before a new one is
  written (SSS-AGT-002), not as a recommendation.

Ranking is BM25 over field-weighted tokens; it is deterministic and offline. A rank is a text
match: it says nothing about correctness, scope or evidence. Nothing is imported or run.
"""

from __future__ import annotations

import ast
import math
import re
from collections import Counter
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import PurePosixPath
from typing import Any

MAX_RESULTS = 50
DEFAULT_RESULTS = 10
_K1 = 1.2
_B = 0.75
_STOP = frozenset(
    {"a", "an", "and", "are", "as", "at", "be", "by", "for", "from", "in", "into", "is", "it"}
    | {"of", "on", "or", "the", "to", "with", "without"}
)
# Suffixes removed, longest first, when at least four letters remain: "integrate",
# "integration" and "integral" share the stem "integr". A crude rule, but the same on both sides.
_SUFFIXES = (
    "ations",
    "ation",
    "ating",
    "ated",
    "ate",
    "ings",
    "ing",
    "ed",
    "als",
    "al",
    "es",
    "s",
    "e",
)
_WORD = re.compile(r"[A-Za-z][a-z]+|[A-Z]+(?![a-z])|[0-9]+")


def tokens(text: str) -> list[str]:
    """Lower-case word stems: identifiers are split at ``_``, ``.`` and camel case."""
    found = []
    for raw in _WORD.findall(text):
        word = raw.lower()
        if word in _STOP:
            continue
        found.append(stem(word))
    return found


def stem(word: str) -> str:
    """Drop one common English suffix (see ``_SUFFIXES``); "ss" endings are kept."""
    if word.endswith("ss"):
        return word
    for suffix in _SUFFIXES:
        if word.endswith(suffix) and len(word) - len(suffix) >= 4:
            return word[: -len(suffix)]
    return word


@dataclass
class _Doc:
    origin: str  # "catalog" or "code"
    key: str  # method_id or symbol
    location: str
    terms: Counter[str] = field(default_factory=Counter)
    extra: dict[str, Any] = field(default_factory=dict)

    def add(self, text: str | None, weight: int) -> None:
        if text:
            for word in tokens(text):
                self.terms[word] += weight


def _texts(value: Any) -> Iterable[str]:
    if isinstance(value, str):
        yield value
    elif isinstance(value, Mapping):
        for item in value.values():
            yield from _texts(item)
    elif isinstance(value, list | tuple):
        for item in value:
            yield from _texts(item)


def _method_docs(document: Mapping[str, Any]) -> tuple[list[_Doc], set[str]]:
    docs = []
    symbols: set[str] = set()
    for entry in document.get("methods", []):
        spec = entry.get("spec") or {}
        method_id = entry.get("method_id") or spec.get("method_id")
        if not isinstance(method_id, str):
            continue
        doc = _Doc("catalog", method_id, str(entry.get("location") or ""))
        doc.add(method_id, 3)
        doc.add(spec.get("operation") or entry.get("operation"), 3)
        doc.add(spec.get("summary"), 2)
        for name in ("limitations", "conditions", "required_claims", "inputs", "outputs"):
            for text in _texts(spec.get(name)):
                doc.add(text, 1)
        names = {s for s in [entry.get("symbol"), *entry.get("exports", [])] if isinstance(s, str)}
        for impl in spec.get("implementations", []) or []:
            if isinstance(impl, Mapping) and isinstance(impl.get("symbol"), str):
                names.add(impl["symbol"])
        symbols |= names
        doc.extra = {
            "operation": spec.get("operation") or entry.get("operation"),
            "symbol": entry.get("symbol"),
            "summary": spec.get("summary"),
            "complete": bool(entry.get("complete")),
        }
        docs.append(doc)
    return docs, symbols


def _module(path: str, root: str) -> str:
    rel = PurePosixPath(path)
    base = PurePosixPath(root)
    if str(base) not in ("", ".") and rel.is_relative_to(base):
        rel = rel.relative_to(base)
    parts = list(rel.with_suffix("").parts)
    if parts and parts[-1] == "__init__":
        parts.pop()
    return ".".join(parts)


def _code_docs(sources: Iterable[tuple[str, str, bytes]], catalogued: set[str]) -> list[_Doc]:
    """Functions and methods of every readable source file, catalogued ones excluded."""
    docs = []
    for path, root, data in sources:
        try:
            tree = ast.parse(data)
        except (SyntaxError, ValueError, RecursionError):
            continue
        module = _module(path, root)

        def visit(
            body: Sequence[ast.stmt], prefix: str, module: str = module, path: str = path
        ) -> None:
            for node in body:
                if isinstance(node, ast.ClassDef):
                    visit(node.body, f"{prefix}{node.name}.")
                elif isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
                    symbol = f"{module}.{prefix}{node.name}" if module else prefix + node.name
                    if symbol in catalogued:
                        continue
                    doc = _Doc("code", symbol, f"{path}:{node.lineno}")
                    doc.add(node.name, 3)
                    doc.add(prefix.rstrip("."), 1)
                    doc.add(ast.get_docstring(node), 1)
                    doc.extra = {"private": node.name.startswith("_") or "._" in symbol}
                    docs.append(doc)

        visit(tree.body, "")
    return docs


def search(
    catalog: Mapping[str, Any],
    sources: Iterable[tuple[str, str, bytes]],
    query: str,
    *,
    limit: int = DEFAULT_RESULTS,
) -> dict[str, Any]:
    """Rank catalog records and uncatalogued functions for ``query``.

    ``sources`` yields ``(path, root, bytes)`` for each Python file of the project. The result
    holds ``hits`` (best first), ``searched`` (how many of each kind) and ``terms``.
    """
    spelled: dict[str, str] = {}
    for raw in _WORD.findall(query):
        if raw.lower() not in _STOP:
            spelled.setdefault(stem(raw.lower()), raw)
    wanted = list(spelled)
    methods, catalogued = _method_docs(catalog)
    code = _code_docs(sources, catalogued)
    docs = [*methods, *code]
    searched = {"catalog": len(methods), "code": len(code)}
    if not wanted or not docs:
        return {"terms": [spelled[w] for w in wanted], "hits": [], "searched": searched, "total": 0}
    lengths = [sum(d.terms.values()) for d in docs]
    average = sum(lengths) / len(docs) or 1.0
    frequency = {w: sum(1 for d in docs if w in d.terms) for w in wanted}
    scored = []
    for doc, length in zip(docs, lengths, strict=True):
        score = 0.0
        matched = []
        for word in wanted:
            count = doc.terms.get(word, 0)
            if not count:
                continue
            matched.append(word)
            idf = math.log(1 + (len(docs) - frequency[word] + 0.5) / (frequency[word] + 0.5))
            score += idf * count * (_K1 + 1) / (count + _K1 * (1 - _B + _B * length / average))
        if matched:
            scored.append((score, len(matched), doc, matched))
    scored.sort(key=lambda s: (-s[0], -s[1], s[2].origin != "catalog", s[2].key))
    hits = []
    for score, _, doc, matched in scored[: max(1, min(limit, MAX_RESULTS))]:
        hit: dict[str, Any] = {
            "origin": doc.origin,
            "id": doc.key,
            "location": doc.location,
            "score": round(score, 3),
            "matched": [spelled[w] for w in matched],
            "missing": [spelled[w] for w in wanted if w not in matched],
        }
        hit.update(doc.extra)
        hits.append(hit)
    terms = [spelled[w] for w in wanted]
    return {"terms": terms, "hits": hits, "searched": searched, "total": len(scored)}
