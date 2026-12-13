"""Arm A of experiment E1: ordinary repository search, no YKN records.

The agent in arm A sees what a careful lexical search over the checked-out
repository returns: source, tests, documentation and proofs, ranked by BM25
over the words of the question, the operation and the facet names. It gets the
same context budget as the YKN arm (``max_tokens`` under the same
``ceil(bytes / 3)`` estimate used by ``ykn_workspace.research``), so the
comparison is between retrieval methods, not between context sizes.

Usage: python repository_context.py SNAPSHOT OPERATION FACETS QUESTION [MAX_TOKENS]
Prints one JSON array of ``{"path", "line", "text"}`` chunks.
"""

from __future__ import annotations

import json
import math
import re
import sys
from collections import Counter
from collections.abc import Iterable
from pathlib import Path

SUFFIXES = frozenset({".py", ".md", ".rst", ".txt", ".lean", ".toml", ".cfg", ".tex"})
SKIP_DIRS = frozenset({".git", ".ykn", ".science", "__pycache__", ".venv", "build", "dist"})
MAX_FILE_BYTES = 512 * 1024
CHUNK_LINES = 40
DEFAULT_MAX_TOKENS = 3200
_WORD = re.compile(r"[A-Za-z][A-Za-z0-9]+")
_SPLIT = re.compile(r"(?<=[a-z0-9])(?=[A-Z])|_|\.")


def tokens(text: str) -> list[str]:
    """Lower-case word pieces; identifiers are split at case changes, dots and underscores."""
    out: list[str] = []
    for word in _WORD.findall(text):
        out.extend(p.lower() for p in _SPLIT.split(word) if len(p) > 1)
    return out


def estimate(text: str) -> int:
    """The estimate the YKN arm uses: ``ceil(utf8_bytes / 3)``."""
    return (len(text.encode("utf-8")) + 2) // 3


def files(root: Path) -> Iterable[Path]:
    """Text files under root in a fixed order, without following links out of the tree."""
    base = root.resolve(strict=True)
    for path in sorted(base.rglob("*")):
        if any(part in SKIP_DIRS for part in path.relative_to(base).parts):
            continue
        if path.suffix.lower() not in SUFFIXES or path.is_symlink() or not path.is_file():
            continue
        if not path.resolve().is_relative_to(base) or path.stat().st_size > MAX_FILE_BYTES:
            continue
        yield path


def chunks(root: Path) -> list[tuple[str, int, str]]:
    """Fixed-size line windows of every text file: (relative path, first line, text)."""
    base = root.resolve(strict=True)
    out: list[tuple[str, int, str]] = []
    for path in files(base):
        lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
        rel = path.relative_to(base).as_posix()
        for start in range(0, len(lines), CHUNK_LINES):
            text = "\n".join(lines[start : start + CHUNK_LINES]).strip()
            if text:
                out.append((rel, start + 1, text))
    return out


def rank(corpus: list[tuple[str, int, str]], query: str) -> list[int]:
    """BM25 (k1=1.2, b=0.75) order of chunk indices; ties broken by path and line."""
    terms = set(tokens(query))
    docs = [Counter(tokens(text)) for _, _, text in corpus]
    if not docs or not terms:
        return []
    avg = sum(sum(d.values()) for d in docs) / len(docs)
    df = Counter(t for d in docs for t in terms if t in d)
    n = len(docs)
    scores = []
    for i, d in enumerate(docs):
        length = sum(d.values())
        score = 0.0
        for t in terms:
            f = d.get(t, 0)
            if f:
                idf = math.log(1 + (n - df[t] + 0.5) / (df[t] + 0.5))
                score += idf * f * 2.2 / (f + 1.2 * (0.25 + 0.75 * length / avg))
        if score > 0:
            scores.append((-score, corpus[i][0], corpus[i][1], i))
    return [i for *_, i in sorted(scores)]


def select(root: Path, query: str, max_tokens: int = DEFAULT_MAX_TOKENS) -> list[dict[str, object]]:
    """Highest-ranked chunks whose JSON encoding fits the budget, in rank order."""
    corpus = chunks(root)
    picked: list[dict[str, object]] = []
    size = 2  # bytes of "[]"; json.dumps joins items with ", "
    limit = max_tokens * 3
    for i in rank(corpus, query):
        path, line, text = corpus[i]
        item = {"path": path, "line": line, "text": text}
        extra = len(json.dumps(item, ensure_ascii=False).encode("utf-8")) + (2 if picked else 0)
        if size + extra > limit:
            continue
        picked.append(item)
        size += extra
    assert estimate(json.dumps(picked, ensure_ascii=False)) <= max_tokens
    return picked


def main(argv: list[str]) -> int:
    if len(argv) not in (5, 6):
        print(__doc__, file=sys.stderr)
        return 2
    snapshot, operation, facets, question = Path(argv[1]), argv[2], argv[3], argv[4]
    budget = int(argv[5]) if len(argv) == 6 else DEFAULT_MAX_TOKENS
    picked = select(snapshot, " ".join((question, operation, facets)), budget)
    if not picked:
        print("no matching repository text", file=sys.stderr)
        return 1
    sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[union-attr]
    print(json.dumps(picked, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
