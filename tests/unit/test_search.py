"""Hybrid search over catalog records and source code (``ykn.catalog.search``)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from ykn.catalog.cache import FileScanCache
from ykn.catalog.search import search, stem, tokens

CATALOG: dict[str, Any] = {
    "methods": [
        {
            "method_id": "pkg.quad.trapezoid",
            "symbol": "pkg.quad.trapezoid",
            "exports": ["pkg.quad.trapezoid"],
            "location": "src/pkg/quad.py:10",
            "complete": True,
            "spec": {
                "operation": "quad.integrate_1d",
                "summary": "composite trapezoid rule",
                "limitations": ["needs a bound on the second derivative"],
                "implementations": [{"backend": "python", "symbol": "pkg.quad.trapezoid"}],
            },
        },
        {
            "method_id": "pkg.uq.gauss_hermite",
            "symbol": "pkg.uq.gauss_hermite",
            "location": "src/pkg/uq.py:5",
            "complete": True,
            "spec": {"operation": "uq.cubature", "summary": "Gauss-Hermite cubature"},
        },
    ]
}
SOURCE = b'''
def trapezoid(f, a, b, n):
    """Catalogued: must not be listed twice."""


def simpson(f, a, b, n):
    """Composite Simpson integration."""


class Grid:
    def _panel_width(self):
        pass
'''
SOURCES = [("src/pkg/quad.py", "src", SOURCE), ("src/pkg/broken.py", "src", b"def (:")]


def test_identifiers_and_inflections_share_tokens() -> None:
    # one-letter words are dropped; stems are the same on both sides of a match
    assert tokens("gaussHermite_rule.v2") == ["gauss", "hermit", "rule", "2"]
    assert stem("integration") == stem("integrate") == stem("integral") == "integr"
    assert stem("class") == "class"
    assert tokens("the rule of a") == ["rule"]


def test_a_catalogued_function_is_one_hit_not_two() -> None:
    found = search(CATALOG, SOURCES, "trapezoid")
    assert [(h["origin"], h["id"]) for h in found["hits"]] == [("catalog", "pkg.quad.trapezoid")]
    assert found["hits"][0]["operation"] == "quad.integrate_1d"
    assert found["searched"] == {"catalog": 2, "code": 2}


def test_uncatalogued_code_is_found_and_marked() -> None:
    found = search(CATALOG, SOURCES, "composite integration")
    ids = {h["id"]: h for h in found["hits"]}
    assert ids["pkg.quad.simpson"]["origin"] == "code"
    assert ids["pkg.quad.simpson"]["private"] is False
    assert ids["pkg.quad.trapezoid"]["origin"] == "catalog"
    # the words are reported as typed, not as stems
    assert ids["pkg.quad.trapezoid"]["matched"] == ["composite", "integration"]
    private = search(CATALOG, SOURCES, "panel width")["hits"][0]
    assert private["id"] == "pkg.quad.Grid._panel_width"
    assert private["private"] is True


def test_an_unknown_topic_matches_nothing() -> None:
    found = search(CATALOG, SOURCES, "kalman filter")
    assert found["hits"] == []
    assert found["total"] == 0
    assert found["terms"] == ["kalman", "filter"]


def test_ranking_is_deterministic_and_limited() -> None:
    first = search(CATALOG, SOURCES, "rule cubature integration", limit=1)
    again = search(CATALOG, list(reversed(SOURCES)), "rule cubature integration", limit=1)
    assert first == again
    assert len(first["hits"]) == 1
    assert first["total"] >= 2


def test_a_cached_search_gives_the_same_answer(tmp_path: Path) -> None:
    cache = FileScanCache(tmp_path)
    plain = search(CATALOG, SOURCES, "integration rule")
    assert search(CATALOG, SOURCES, "integration rule", cache=cache) == plain
    entries = list(tmp_path.rglob("*.json"))
    assert len(entries) == len(SOURCES)
    assert search(CATALOG, SOURCES, "integration rule", cache=cache) == plain
    # a damaged or foreign entry is not trusted: the file is read again
    for entry in entries:
        entry.write_text(
            '{"format": "ykn-search-doc/1", "body": [["x", "y", {"z": 1.5}, 0]]}', "utf-8"
        )
    assert search(CATALOG, SOURCES, "integration rule", cache=cache) == plain
