"""Full-text search over note files: the approximate path (memory/03_store_and_retrieval.md).

A search ranks candidates; it never says that a note supports anything. A
candidate becomes a dependency only when someone writes it into ``uses``.

Everything that decides an answer lives in this module and is pure Python:
the tokenizer, the match rule, the score and the order. The SQLite index
(:mod:`ykn.memory.index`) only stores the postings this module derives, so a
query answered from the index and the same query answered from the files give
the same result on every installation, whether or not SQLite was built with
FTS5.

Rules (M2):

* **Tokens.** Text is case-folded, decomposed (NFKD) and stripped of combining
  marks, and dotless i (U+0131) is read as ``i``; a token is a maximal run of
  letters and digits, cut at :data:`MAX_TOKEN_CHARS`. So ``İstanbul`` and
  ``istanbul`` match, ``mean_variance`` is ``mean`` and ``variance``.
* **Fields.** Each note revision is indexed under ``id``, ``method_id``,
  ``statement``, ``gaps``, ``sources`` and ``body`` with the integer weights of
  :data:`FIELD_WEIGHTS`.
* **Match.** A query term matches a token that starts with it. A note matches
  when every query term matches somewhere in it.
* **Score.** For every matching token: field weight times the token's count in
  that field (at most :data:`TF_CAP`), doubled when the token equals the query
  term. Integers only, so no platform's floating point changes an order.
* **Order.** Score descending, then id, then revision. Only current revisions
  are searched.
* **Pages.** At most :data:`MAX_LIMIT` matches per response. A cursor names the
  offset and is bound to the store digest and the query, so it continues the
  same ordered list or is refused.
"""

from __future__ import annotations

import bisect
import hashlib
import re
import unicodedata
from collections import Counter
from collections.abc import Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass
from typing import Any, Final, Protocol

from ykn.memory.files import LoadedStore
from ykn.memory.notes import Key

__all__ = [
    "DEFAULT_LIMIT",
    "FIELD_WEIGHTS",
    "MAX_LIMIT",
    "MAX_QUERY_TERMS",
    "MAX_TOKEN_CHARS",
    "TF_CAP",
    "TOKENIZER_VERSION",
    "Corpus",
    "DocMeta",
    "Posting",
    "PostingSource",
    "SearchError",
    "SearchPage",
    "normalize",
    "query_terms",
    "search",
    "tokens",
]

#: Bumped whenever tokens, fields or weights change; an index built with
#: another version is not used.
TOKENIZER_VERSION: Final = 1
#: Longest token kept, in characters.
MAX_TOKEN_CHARS: Final = 64
#: Most distinct terms in one query.
MAX_QUERY_TERMS: Final = 16
#: Count of one token in one field that still adds to the score.
TF_CAP: Final = 3
#: Matches per page unless ``--limit`` says otherwise, and the largest page.
DEFAULT_LIMIT: Final = 10
MAX_LIMIT: Final = 25
#: Integer weight of each indexed field.
FIELD_WEIGHTS: Final = {
    "id": 8,
    "method_id": 8,
    "statement": 4,
    "gaps": 2,
    "sources": 2,
    "body": 1,
}

_CURSOR: Final = re.compile(r"c1\.([1-9][0-9]{0,8})\.([0-9a-f]{16})")


class SearchError(ValueError):
    """A query that cannot be answered as given; ``kind`` names the reason for ``--json``."""

    def __init__(self, message: str, *, kind: str) -> None:
        super().__init__(message)
        self.message = message
        self.kind = kind


# --- tokens -------------------------------------------------------------------------


def normalize(text: str) -> str:
    """Case-fold, decompose and drop combining marks; read dotless i (U+0131) as ``i``."""
    decomposed = unicodedata.normalize("NFKD", text.casefold())
    kept = "".join(ch for ch in decomposed if not unicodedata.combining(ch))
    return kept.replace("\u0131", "i")


def tokens(text: str) -> list[str]:
    """Maximal runs of letters and digits of the normalized text, in order."""
    out: list[str] = []
    run: list[str] = []
    for ch in normalize(text):
        if ch.isalnum():
            run.append(ch)
        elif run:
            out.append("".join(run)[:MAX_TOKEN_CHARS])
            run = []
    if run:
        out.append("".join(run)[:MAX_TOKEN_CHARS])
    return out


def query_terms(query: str) -> list[str]:
    """Distinct tokens of a query, in their first order; too many is a usage error."""
    terms = list(dict.fromkeys(tokens(query)))
    if len(terms) > MAX_QUERY_TERMS:
        raise SearchError(
            f"a query has at most {MAX_QUERY_TERMS} distinct terms, not {len(terms)}",
            kind="bad_query",
        )
    return terms


# --- the corpus a search reads ------------------------------------------------------


@dataclass(frozen=True, slots=True)
class DocMeta:
    """What a search reports about one note revision."""

    id: str
    rev: int
    kind: str
    current: bool
    method_id: str | None
    path: str
    statement: str

    @property
    def namespace(self) -> str:
        return self.id.split(".", 1)[0]


#: ``(term, (id, rev), field, count)``.
Posting = tuple[str, Key, str, int]


class PostingSource(Protocol):
    """Where a search reads from: the files (:class:`Corpus`) or the SQLite index."""

    def documents(self) -> Mapping[Key, DocMeta]:
        """Every indexed revision."""
        ...

    def prefix_postings(self, prefix: str) -> Iterable[Posting]:
        """Every posting whose term starts with ``prefix``."""
        ...


def _field_texts(header: Mapping[str, Any], body: str) -> Iterator[tuple[str, str]]:
    yield "id", header["id"]
    if isinstance(header.get("method_id"), str):
        yield "method_id", header["method_id"]
    yield "statement", header["statement"]
    for gap in header.get("gaps", []):
        yield "gaps", gap
    for source in header.get("sources", []):
        yield "sources", source
    yield "body", body


@dataclass(frozen=True)
class Corpus:
    """Documents and postings derived from a defect-free store; the content of the index."""

    docs: Mapping[Key, DocMeta]
    postings: Sequence[Posting]

    @classmethod
    def from_store(cls, loaded: LoadedStore) -> Corpus:
        """Derive the corpus; the store must have no defects."""
        notes = loaded.store()  # raises SchemaError on a store with defects
        docs: dict[Key, DocMeta] = {}
        postings: list[Posting] = []
        for note_file in loaded.files:
            header = note_file.header
            key: Key = (header["id"], header["rev"])
            docs[key] = DocMeta(
                id=key[0],
                rev=key[1],
                kind=header["kind"],
                current=notes.current_rev(key[0]) == key[1],
                method_id=header.get("method_id"),
                path=note_file.path,
                statement=header["statement"],
            )
            counts: Counter[tuple[str, str]] = Counter()
            for field, text in _field_texts(header, note_file.body):
                counts.update((term, field) for term in tokens(text))
            postings += [(term, key, field, n) for (term, field), n in counts.items()]
        postings.sort()
        return cls(dict(sorted(docs.items())), tuple(postings))

    def documents(self) -> Mapping[Key, DocMeta]:
        return self.docs

    def prefix_postings(self, prefix: str) -> Iterable[Posting]:
        start = bisect.bisect_left(self.postings, (prefix,))
        for posting in self.postings[start:]:
            if not posting[0].startswith(prefix):
                break
            yield posting


# --- the search ---------------------------------------------------------------------


@dataclass(frozen=True)
class SearchPage:
    """One page of an ordered result list."""

    terms: tuple[str, ...]
    total: int
    matches: tuple[tuple[DocMeta, int], ...]
    next_cursor: str | None


def _binding(store_digest: str, terms: Sequence[str], filters: Mapping[str, str | None]) -> str:
    text = repr((store_digest, tuple(terms), sorted(filters.items())))
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


def _offset(cursor: str | None, binding: str) -> int:
    if cursor is None:
        return 0
    match = _CURSOR.fullmatch(cursor)
    if match is None:
        raise SearchError(f"not a search cursor: {cursor!r}", kind="bad_cursor")
    if match.group(2) != binding:
        raise SearchError(
            "the cursor belongs to another query, or the notes changed since it was issued; "
            "search again without --cursor",
            kind="bad_cursor",
        )
    return int(match.group(1))


def search(
    source: PostingSource,
    query: str,
    *,
    store_digest: str,
    kind: str | None = None,
    namespace: str | None = None,
    method_id: str | None = None,
    limit: int = DEFAULT_LIMIT,
    cursor: str | None = None,
) -> SearchPage:
    """Rank the current revisions that match every query term and the filters.

    ``method_id`` is an exact filter; with it the query may be empty, and
    then every filtered revision matches with score 0.
    """
    if not 1 <= limit <= MAX_LIMIT:
        raise SearchError(f"limit is between 1 and {MAX_LIMIT}", kind="bad_query")
    terms = query_terms(query)
    if not terms and method_id is None:
        raise SearchError("the query has no letters or digits to search for", kind="bad_query")
    filters = {"kind": kind, "namespace": namespace, "method_id": method_id}
    binding = _binding(store_digest, terms, filters)
    offset = _offset(cursor, binding)

    docs = source.documents()
    scores: dict[Key, int] | None = None
    for term in terms:
        found: dict[Key, int] = {}
        for token, key, field, count in source.prefix_postings(term):
            factor = 2 if token == term else 1
            found[key] = found.get(key, 0) + FIELD_WEIGHTS[field] * min(count, TF_CAP) * factor
        if scores is None:
            scores = found
        else:
            scores = {k: s + found[k] for k, s in scores.items() if k in found}
    if scores is None:
        scores = dict.fromkeys(docs, 0)

    ranked: list[tuple[DocMeta, int]] = []
    for key, score in scores.items():
        meta = docs[key]
        if (
            meta.current
            and (kind is None or meta.kind == kind)
            and (namespace is None or meta.namespace == namespace)
            and (method_id is None or meta.method_id == method_id)
        ):
            ranked.append((meta, score))
    ranked.sort(key=lambda item: (-item[1], item[0].id, item[0].rev))
    page = ranked[offset : offset + limit]
    end = offset + len(page)
    following = f"c1.{end}.{binding}" if end < len(ranked) else None
    return SearchPage(tuple(terms), len(ranked), tuple(page), following)
