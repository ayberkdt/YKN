"""Full-text search: tokens, match rule, score, order and pages (ROADMAP M2)."""

from __future__ import annotations

import json
import random
import shutil
from pathlib import Path
from typing import Any

import pytest

from ykn.memory import (
    MAX_LIMIT,
    Corpus,
    SearchError,
    SearchPage,
    build_index,
    file_digests,
    load_store,
    open_source,
    search,
    store_digest,
    tokens,
)
from ykn.memory.search import FIELD_WEIGHTS, MAX_QUERY_TERMS, TF_CAP, PostingSource

ROOT = Path(__file__).resolve().parents[2]
EXAMPLE = ROOT / "examples" / "notes"
P = "example.stats."
DIGEST = "sha256:" + "0" * 64


def write(root: Path, header: dict[str, Any], body: str = "") -> None:
    name = f"{header['id']}@{header['rev']}.md"
    (root / name).write_text(f"---\n{json.dumps(header)}\n---\n{body}", encoding="utf-8")


def corpus_of(root: Path) -> Corpus:
    return Corpus.from_store(load_store(root))


def ids(page: SearchPage) -> list[str]:
    return [f"{meta.id}@{meta.rev}" for meta, _ in page.matches]


@pytest.fixture(scope="module")
def example() -> Corpus:
    return corpus_of(EXAMPLE)


# --- tokens ------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("example.stats.mean_variance", ["example", "stats", "mean", "variance"]),
        ("Var[m] = sigma^2 / n.", ["var", "m", "sigma", "2", "n"]),
        ("İstanbul ISTANBUL istanbul", ["istanbul", "istanbul", "istanbul"]),
        (
            "Varyans\u0131 \u00f6l\u00e7\u00fcld\u00fc; da\u011f\u0131l\u0131m",
            ["varyansi", "olculdu", "dagilim"],
        ),
        ("\u03c3\u00b2 \u2264 \u03c4", ["\u03c32", "\u03c4"]),
        ("REF-JCGM-100-2008", ["ref", "jcgm", "100", "2008"]),
        ("", []),
        ("  -- ** ", []),
        ("x" * 100, ["x" * 64]),
    ],
)
def test_tokens(text: str, expected: list[str]) -> None:
    assert tokens(text) == expected


# --- match rule and score --------------------------------------------------------------


def test_scores_follow_the_documented_rule(example: Corpus) -> None:
    page = search(example, "mean", store_digest=DIGEST)
    scored = [(meta.id, score) for meta, score in page.matches]
    # sample_mean: exact token in id (8 x 2) and in the statement (4 x 2)
    # mean_unbiased, mean_variance: exact token in the id only
    # iid_sample: "with mean mu" in the statement
    assert scored == [
        (P + "sample_mean", 24),
        (P + "mean_unbiased", 16),
        (P + "mean_variance", 16),
        (P + "iid_sample", 8),
    ]
    assert FIELD_WEIGHTS["id"] == 8
    assert FIELD_WEIGHTS["statement"] == 4


def test_a_query_term_matches_as_a_prefix_and_an_exact_token_counts_double(tmp_path: Path) -> None:
    write(tmp_path, {"id": P + "a", "kind": "definition", "rev": 1, "statement": "variance"})
    write(tmp_path, {"id": P + "b", "kind": "definition", "rev": 1, "statement": "variances"})
    page = search(corpus_of(tmp_path), "varian", store_digest=DIGEST)
    assert [(m.id, s) for m, s in page.matches] == [(P + "a", 4), (P + "b", 4)]
    page = search(corpus_of(tmp_path), "variance", store_digest=DIGEST)
    assert [(m.id, s) for m, s in page.matches] == [(P + "a", 8), (P + "b", 4)]


def test_every_term_must_match_and_counts_are_capped(tmp_path: Path) -> None:
    write(tmp_path, {"id": P + "a", "kind": "definition", "rev": 1, "statement": "alpha"})
    write(tmp_path, {"id": P + "b", "kind": "definition", "rev": 1, "statement": "alpha beta"})
    write(
        tmp_path,
        {"id": P + "c", "kind": "definition", "rev": 1, "statement": "s"},
        body="beta " * 50 + "alpha",
    )
    corpus = corpus_of(tmp_path)
    assert ids(search(corpus, "alpha beta", store_digest=DIGEST)) == [P + "b@1", P + "c@1"]
    (_, c_score) = next(
        x for x in search(corpus, "beta", store_digest=DIGEST).matches if x[0].id == P + "c"
    )
    assert c_score == FIELD_WEIGHTS["body"] * TF_CAP * 2
    assert search(corpus, "alpha gamma", store_digest=DIGEST).total == 0


def test_body_gaps_and_sources_are_searched(tmp_path: Path) -> None:
    write(
        tmp_path,
        {
            "id": P + "a",
            "kind": "axiom",
            "rev": 1,
            "basis": "source",
            "sources": ["REF-JCGM-100-2008"],
            "statement": "s",
        },
    )
    write(
        tmp_path,
        {"id": P + "b", "kind": "conjecture", "rev": 1, "statement": "s", "gaps": ["bootstrap"]},
        body="Derivation sketched by hand.",
    )
    corpus = corpus_of(tmp_path)
    assert ids(search(corpus, "jcgm", store_digest=DIGEST)) == [P + "a@1"]
    assert ids(search(corpus, "bootstrap", store_digest=DIGEST)) == [P + "b@1"]
    assert ids(search(corpus, "derivation", store_digest=DIGEST)) == [P + "b@1"]


def test_only_current_revisions_are_searched(tmp_path: Path) -> None:
    old = {"id": P + "a", "kind": "definition", "rev": 1, "statement": "oldword"}
    write(tmp_path, old)
    write(tmp_path, {**old, "rev": 2, "statement": "newword"})
    corpus = corpus_of(tmp_path)
    assert search(corpus, "oldword", store_digest=DIGEST).total == 0
    assert ids(search(corpus, "newword", store_digest=DIGEST)) == [P + "a@2"]
    assert len(corpus.docs) == 2, "the index keeps every revision"


def test_filters(example: Corpus) -> None:
    assert ids(search(example, "mean", store_digest=DIGEST, kind="definition")) == [
        P + "sample_mean@1"
    ]
    assert search(example, "mean", store_digest=DIGEST, namespace="other").total == 0
    assert search(example, "mean", store_digest=DIGEST, namespace="example").total == 4


def test_method_id_is_an_exact_filter(tmp_path: Path) -> None:
    shutil.copytree(EXAMPLE, tmp_path, dirs_exist_ok=True)
    method = {
        "id": P + "mean_estimator",
        "kind": "method",
        "rev": 1,
        "statement": "Computes the sample mean of a finite array.",
        "uses": [P + "sample_mean@1"],
        "method_id": "example.stats.sample_mean_impl",
    }
    write(tmp_path, method)
    corpus = corpus_of(tmp_path)
    page = search(corpus, "", store_digest=DIGEST, method_id="example.stats.sample_mean_impl")
    assert [(m.id, m.method_id, s) for m, s in page.matches] == [
        (P + "mean_estimator", "example.stats.sample_mean_impl", 0)
    ]
    assert search(corpus, "", store_digest=DIGEST, method_id="example.stats.sample").total == 0
    page = search(corpus, "impl", store_digest=DIGEST)
    assert ids(page) == [P + "mean_estimator@1"], "method_id is also a searched field"


@pytest.mark.parametrize(
    ("query", "options", "kind"),
    [
        ("", {}, "bad_query"),
        ("  ++ ", {}, "bad_query"),
        (" ".join(f"w{i}" for i in range(MAX_QUERY_TERMS + 1)), {}, "bad_query"),
        ("mean", {"limit": 0}, "bad_query"),
        ("mean", {"limit": MAX_LIMIT + 1}, "bad_query"),
        ("mean", {"cursor": "nonsense"}, "bad_cursor"),
        ("mean", {"cursor": "c1.0.0000000000000000"}, "bad_cursor"),
        ("mean", {"cursor": "c1.2.0000000000000000"}, "bad_cursor"),
    ],
)
def test_unanswerable_queries(
    example: Corpus, query: str, options: dict[str, Any], kind: str
) -> None:
    with pytest.raises(SearchError) as caught:
        search(example, query, store_digest=DIGEST, **options)
    assert caught.value.kind == kind


# --- determinism and pages -----------------------------------------------------------


def test_ranking_does_not_depend_on_file_order(tmp_path: Path, example: Corpus) -> None:
    files = sorted(EXAMPLE.glob("*.md"))
    for seed in range(3):
        target = tmp_path / f"shuffled{seed}"
        target.mkdir()
        order = files[:]
        random.Random(seed).shuffle(order)
        for path in order:
            shutil.copyfile(path, target / path.name)
        again = corpus_of(target)
        assert again == example
        for query in ["mean", "example", "n", "interval normal", "sigma"]:
            assert search(again, query, store_digest=DIGEST) == search(
                example, query, store_digest=DIGEST
            )


def test_ties_are_broken_by_id_and_scores_are_integers(example: Corpus) -> None:
    page = search(example, "example", store_digest=DIGEST, limit=MAX_LIMIT)
    assert page.total == 7
    pairs = [(score, meta.id) for meta, score in page.matches]
    assert pairs == sorted(pairs, key=lambda p: (-p[0], p[1]))
    assert len({score for score, _ in pairs}) < len(pairs), "the example has ties"
    assert all(type(score) is int for score, _ in pairs)


def test_pages_concatenate_to_the_whole_list_and_repeat(example: Corpus) -> None:
    whole = search(example, "example", store_digest=DIGEST, limit=MAX_LIMIT)
    assert whole.next_cursor is None
    seen: list[str] = []
    cursor: str | None = None
    pages = 0
    while True:
        page = search(example, "example", store_digest=DIGEST, limit=2, cursor=cursor)
        assert page == search(example, "example", store_digest=DIGEST, limit=2, cursor=cursor)
        assert page.total == whole.total
        seen += ids(page)
        pages += 1
        if page.next_cursor is None:
            break
        cursor = page.next_cursor
    assert pages == 4
    assert seen == ids(whole)
    # a cursor continues the same list whatever the page size
    first = search(example, "example", store_digest=DIGEST, limit=3)
    assert first.next_cursor is not None
    rest = search(example, "example", store_digest=DIGEST, limit=25, cursor=first.next_cursor)
    assert ids(first) + ids(rest) == ids(whole)


def test_a_cursor_is_bound_to_the_query_filters_and_store(example: Corpus) -> None:
    cursor = search(example, "example", store_digest=DIGEST, limit=2).next_cursor
    assert cursor is not None
    assert len(cursor) <= 200
    for options in [
        {"query": "examples"},
        {"query": "example", "kind": "result"},
        {"query": "example", "store_digest": "sha256:" + "1" * 64},
    ]:
        merged: dict[str, Any] = {"query": "example", "store_digest": DIGEST, **options}
        with pytest.raises(SearchError, match="another query"):
            search(example, merged.pop("query"), cursor=cursor, limit=2, **merged)


# --- the index answers exactly as the files ----------------------------------------------

QUERIES: list[tuple[str, dict[str, Any]]] = [
    ("mean", {}),
    ("mean", {"limit": 1}),
    ("example", {"limit": 2}),
    ("example", {"kind": "result"}),
    ("example", {"namespace": "example"}),
    ("n", {}),
    ("sig", {}),
    ("interval normal", {}),
    ("simulation", {}),
    ("nothingmatches", {}),
]


def answers(source: PostingSource, digest: str) -> list[SearchPage]:
    out = []
    for query, options in QUERIES:
        page = search(source, query, store_digest=digest, **options)
        out.append(page)
        cursor = page.next_cursor
        while cursor is not None:  # every following page too
            following = search(source, query, store_digest=digest, cursor=cursor, **options)
            out.append(following)
            cursor = following.next_cursor
    return out


def test_the_sqlite_index_answers_exactly_as_the_files(tmp_path: Path, example: Corpus) -> None:
    store = tmp_path / "notes"
    shutil.copytree(EXAMPLE, store)
    build_index(store)
    digest = store_digest(file_digests(store))
    with open_source(store) as (state, source):
        assert state.state == "fresh"
        assert source is not None
        assert dict(source.documents()) == dict(example.docs)
        assert answers(source, digest) == answers(example, digest)
