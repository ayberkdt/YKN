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
import functools
import hashlib
import json
import math
import re
import sys
from collections import Counter
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath
from typing import Any, Protocol

_DOC_FORMAT = "ykn-search-doc/1"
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


@functools.lru_cache(maxsize=1 << 16)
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


class DocCache(Protocol):
    """Where :func:`search` may keep the functions of a file between calls."""

    def get_doc(self, key: str) -> Any: ...

    def put_doc(self, key: str, body: Any) -> None: ...


@functools.cache
def _self_digest() -> str:
    """Digest of this module's source: a changed tokenizer or scorer invalidates the cache."""
    return hashlib.sha256(Path(__file__).read_bytes()).hexdigest()


_Function = tuple[str, str, dict[str, int], bool]  # symbol, location, terms, private


def _file_functions(path: str, root: str, data: bytes) -> list[_Function]:
    """Every function and method of one file, with its weighted terms."""
    try:
        tree = ast.parse(data)
    except (SyntaxError, ValueError, RecursionError):
        return []
    module = _module(path, root)
    found: list[_Function] = []

    def visit(body: Sequence[ast.stmt], prefix: str) -> None:
        for node in body:
            if isinstance(node, ast.ClassDef):
                visit(node.body, f"{prefix}{node.name}.")
            elif isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
                symbol = f"{module}.{prefix}{node.name}" if module else prefix + node.name
                doc = _Doc("code", symbol, f"{path}:{node.lineno}")
                doc.add(node.name, 3)
                doc.add(prefix.rstrip("."), 1)
                doc.add(ast.get_docstring(node), 1)
                private = node.name.startswith("_") or "._" in symbol
                found.append((symbol, doc.location, dict(doc.terms), private))

    visit(tree.body, "")
    return found


def _cached_functions(body: Any) -> list[_Function] | None:
    """``body`` read back as :func:`_file_functions` returns it, or ``None``."""
    if not isinstance(body, list):
        return None
    out: list[_Function] = []
    for row in body:
        if not (isinstance(row, list) and len(row) == 4):
            return None
        symbol, location, terms, private = row
        if not (
            isinstance(symbol, str)
            and isinstance(location, str)
            and isinstance(private, bool)
            and isinstance(terms, dict)
            and all(isinstance(k, str) and type(v) is int for k, v in terms.items())
        ):
            return None
        out.append((symbol, location, terms, private))
    return out


def _code_docs(
    sources: Iterable[tuple[str, str, bytes]],
    catalogued: set[str],
    cache: DocCache | None = None,
) -> list[_Doc]:
    """Functions and methods of every readable source file, catalogued ones excluded."""
    docs = []
    for path, root, data in sources:
        functions = None
        key = ""
        if cache is not None:
            parser = f"{sys.implementation.name}-{sys.version_info[0]}.{sys.version_info[1]}"
            digest = hashlib.sha256(data).hexdigest()
            material = [_DOC_FORMAT, parser, _self_digest(), path, root, digest]
            key = hashlib.sha256(json.dumps(material).encode()).hexdigest()
            functions = _cached_functions(cache.get_doc(key))
        if functions is None:
            functions = _file_functions(path, root, data)
            if cache is not None:
                cache.put_doc(key, [list(f) for f in functions])
        for symbol, location, terms, private in functions:
            if symbol in catalogued:
                continue
            doc = _Doc("code", symbol, location, Counter(terms))
            doc.extra = {"private": private}
            docs.append(doc)
    return docs


def search(
    catalog: Mapping[str, Any],
    sources: Iterable[tuple[str, str, bytes]],
    query: str,
    *,
    limit: int = DEFAULT_RESULTS,
    cache: DocCache | None = None,
) -> dict[str, Any]:
    """Rank catalog records and uncatalogued functions for ``query``.

    ``cache`` keeps each file's functions under the digest of its bytes, path, root and this
    module's source; the result is the same with or without it.

    ``sources`` yields ``(path, root, bytes)`` for each Python file of the project. The result
    holds ``hits`` (best first), ``searched`` (how many of each kind) and ``terms``.
    """
    spelled: dict[str, str] = {}
    for raw in _WORD.findall(query):
        if raw.lower() not in _STOP:
            spelled.setdefault(stem(raw.lower()), raw)
    wanted = list(spelled)
    methods, catalogued = _method_docs(catalog)
    code = _code_docs(sources, catalogued, cache)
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
