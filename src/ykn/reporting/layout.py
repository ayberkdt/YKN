"""Place a directed graph so that a person can follow it: left to right, with few crossings.

The passes are those of Gansner, Koutsofios, North and Vo (1993), cut down to what a picture of
some seventy nodes needs (ADR-0044):

1. the arcs of a cycle that point back are turned round for the layout (the greedy order of
   Eades, Lin and Smyth, 1993), and drawn with an arrow;
2. every node gets a column, one after all that lead to it, and moves within its slack towards
   the side that has more of its lines;
3. a line that passes a column gets a place of its own there, and the places are ordered by the
   median of their neighbours, with swaps of adjacent ones, which leaves few crossings: of the
   properties that Purchase (1997) measured, the one that matters most to a reader;
4. heights are the least squares of the slopes that keep the order and the distances, column by
   column (pool adjacent violators), so that long lines are straight.

The parts of a graph that are not connected follow each other in rows, the largest first. The same
graph gives the same picture: nothing is random, and ties go by the order of the nodes.
"""

from __future__ import annotations

import math
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from itertools import pairwise
from typing import Final

__all__ = ["Box", "Layout", "Line", "layout", "sequence"]

#: Between two columns, two nodes of a column, and two parts beside or below each other.
COLUMN_GAP: Final = 72.0
ROW_GAP: Final = 8.0
PART_GAP: Final = (110.0, 26.0)
#: How wide a row of parts may get, unless a single part is wider.
ROW_WIDTH: Final = 1000.0
_SWEEPS: Final = 24
_SETTLING: Final = 60
#: How much a line pulls, by how many of its two ends are bends and not nodes.
_PULL: Final = (1.0, 2.0, 8.0)

_Edge = tuple[int, int]


@dataclass(frozen=True, slots=True)
class Box:
    """Where a node is: its left edge, its middle height and its size."""

    x: float
    y: float
    width: float
    height: float


@dataclass(frozen=True, slots=True)
class Line:
    """One arc, from left to right.

    It leaves a node at the first point and runs level to the second; from there on it bends
    between two columns and runs level through the next one by turns, and ends at a node.
    """

    source: str
    target: str
    points: tuple[tuple[float, float], ...]
    back: bool = False  # it closes a cycle, and leads from right to left


@dataclass(frozen=True, slots=True)
class Layout:
    boxes: Mapping[str, Box]
    lines: tuple[Line, ...]
    width: float
    height: float


def sequence(count: int, weights: Mapping[_Edge, float]) -> list[int]:
    """The nodes in an order that little weight runs against.

    The greedy order of Eades, Lin and Smyth (1993) with weights; after it each node moves to its
    best place among the others, for as long as that helps.
    """
    out: list[dict[int, float]] = [{} for _ in range(count)]
    into: list[dict[int, float]] = [{} for _ in range(count)]
    for (a, b), weight in weights.items():
        out[a][b] = into[b][a] = weight
    left, first, last = set(range(count)), [], []

    def take(node: int) -> None:
        left.remove(node)
        for other in out[node]:
            del into[other][node]
        for other in into[node]:
            del out[other][node]

    while left:
        ends = [n for n in sorted(left) if not out[n]]
        for node in ends:
            last.append(node)
            take(node)
        starts = [n for n in sorted(left) if not into[n]]
        for node in starts:
            first.append(node)
            take(node)
        if not (ends or starts):
            node = max(sorted(left), key=lambda n: sum(out[n].values()) - sum(into[n].values()))
            first.append(node)
            take(node)
    order = [*first, *reversed(last)]

    def gain(node: int, passed: int) -> float:
        """What it saves that ``node`` comes to stand before ``passed``."""
        return weights.get((node, passed), 0.0) - weights.get((passed, node), 0.0)

    better = True
    while better:
        better = False
        for node in range(count):
            at = order.index(node)
            most, best = 0.0, at
            for step, sign in ((-1, 1), (1, -1)):
                saved, place = 0.0, at + step
                while 0 <= place < count:
                    saved += sign * gain(node, order[place])
                    if saved > most:
                        most, best = saved, place
                    place += step
            if best != at:
                order.insert(best, order.pop(at))
                better = True
    return order


def _columns(count: int, edges: Sequence[_Edge]) -> list[int]:
    """The column of every node, for edges that hold no cycle."""
    out: list[list[int]] = [[] for _ in range(count)]
    into: list[list[int]] = [[] for _ in range(count)]
    for a, b in edges:
        out[a].append(b)
        into[b].append(a)
    column = [0] * count
    order, waiting = [], [len(before) for before in into]
    ready = [n for n in range(count) if not waiting[n]]
    while ready:
        node = ready.pop(0)
        order.append(node)
        for after in out[node]:
            column[after] = max(column[after], column[node] + 1)
            waiting[after] -= 1
            if not waiting[after]:
                ready.append(after)
    for node in reversed(order):
        if len(out[node]) > len(into[node]):  # the others stay close to what leads to them
            column[node] = min(column[n] for n in out[node]) - 1
    return column


def _crossings(
    above: Sequence[int], place: Mapping[int, int], links: Mapping[int, Sequence[int]]
) -> int:
    """How often the lines between two columns cross: the pairs that are in another order."""
    ends = [end for node in above for end in sorted(place[n] for n in links[node])]
    count = 0
    seen: list[int] = []
    for end in ends:
        low, high = 0, len(seen)
        while low < high:
            middle = (low + high) // 2
            low, high = (middle + 1, high) if seen[middle] <= end else (low, middle)
        count += len(seen) - low
        seen.insert(low, end)
    return count


def _middle(places: Sequence[int]) -> float:
    """The median of ordered places; between two, nearer to the side where they lie closer."""
    half = len(places) // 2
    if len(places) % 2:
        return places[half]
    low, high = places[half - 1] - places[0], places[-1] - places[half]
    if not low + high:
        return (places[half - 1] + places[half]) / 2
    return (places[half - 1] * high + places[half] * low) / (low + high)


class _Part:
    """One connected part, with a bend for every column that a line passes."""

    def __init__(self, sizes: Sequence[tuple[float, float]], edges: Sequence[_Edge]) -> None:
        self.count = len(sizes)
        self.sizes = list(sizes)
        order = sequence(self.count, dict.fromkeys(edges, 1.0))
        rank = {node: place for place, node in enumerate(order)}
        forward = [(a, b) if rank[a] < rank[b] else (b, a) for a, b in edges]
        self.column = _columns(self.count, forward)
        self.paths: list[list[int]] = []
        for a, b in forward:
            path = [a]
            for passed in range(self.column[a] + 1, self.column[b]):
                self.sizes.append((0.0, 0.0))
                self.column.append(passed)
                path.append(len(self.column) - 1)
            self.paths.append([*path, b])
        nodes = range(len(self.sizes))
        self.after: dict[int, list[int]] = {n: [] for n in nodes}
        self.before: dict[int, list[int]] = {n: [] for n in nodes}
        for a, b in dict.fromkeys(step for path in self.paths for step in pairwise(path)):
            self.after[a].append(b)
            self.before[b].append(a)
        self.rows = self._ordered()
        self.spans: list[tuple[float, float]] = []  # where a column begins and ends
        for row in self.rows:
            left = self.spans[-1][1] + COLUMN_GAP if self.spans else 0.0
            self.spans.append((left, left + max(self.sizes[n][0] for n in row)))
        middles = self._heights()
        half = [height / 2 for _, height in self.sizes]
        top = min(y - h for y, h in zip(middles, half, strict=True))
        self.y = [y - top for y in middles]
        #: How wide and how high the part is.
        self.extent = (
            self.spans[-1][1],
            max(y + h for y, h in zip(self.y, half, strict=True)),
        )

    def _ordered(self) -> list[list[int]]:
        """The order in every column with the fewest crossings that the sweeps have found.

        They start twice: with the lines followed from the left, and followed from the right.
        """
        best: list[list[int]] = []
        least = math.inf
        for ahead, behind in ((self.after, self.before), (self.before, self.after)):
            rows = self._followed(ahead, behind)
            for sweep in range(_SWEEPS + 1):
                self._swapped(rows)
                if (crossed := self._crossed(rows)) < least:
                    best, least = [row[:] for row in rows], crossed
                if not least or sweep == _SWEEPS:
                    break
                self._sweep(rows, sweep)
        return best

    def _followed(
        self, ahead: Mapping[int, Sequence[int]], behind: Mapping[int, Sequence[int]]
    ) -> list[list[int]]:
        """An order to start from: a line is followed to its end before the next begins."""
        rows: list[list[int]] = [[] for _ in range(max(self.column) + 1)]
        seen: set[int] = set()
        stack = [node for node in reversed(range(len(self.sizes))) if not behind[node]]
        while stack:
            node = stack.pop()
            if node not in seen:
                seen.add(node)
                rows[self.column[node]].append(node)
                stack += reversed(ahead[node])
        return rows

    def _sweep(self, rows: list[list[int]], sweep: int) -> None:
        """Order each column by the one beside it, to the right and to the left by turns.

        Nodes that belong at the same place change their order in every other pair of sweeps:
        that leads out of an order that no exchange of two neighbours makes better.
        """
        turned = sweep // 2 % 2 == 1
        if sweep % 2 == 0:
            for index in range(1, len(rows)):
                self._by_median(rows, index, self.before, index - 1, turned)
        else:
            for index in range(len(rows) - 2, -1, -1):
                self._by_median(rows, index, self.after, index + 1, turned)

    def _crossed(self, rows: Sequence[Sequence[int]]) -> int:
        total = 0
        for left, right in pairwise(rows):
            total += _crossings(left, {n: i for i, n in enumerate(right)}, self.after)
        return total

    def _by_median(
        self,
        rows: list[list[int]],
        index: int,
        links: Mapping[int, Sequence[int]],
        fixed: int,
        turned: bool,
    ) -> None:
        """Order one column by the medians of the places beside it; who has none stays put."""
        place = {node: i for i, node in enumerate(rows[fixed])}
        middles = {n: _middle(sorted(place[o] for o in links[n])) for n in rows[index] if links[n]}
        moved = [n for n in rows[index] if n in middles][:: -1 if turned else 1]
        placed = iter(sorted(moved, key=middles.__getitem__))
        rows[index] = [next(placed) if n in middles else n for n in rows[index]]

    def _swapped(self, rows: list[list[int]]) -> None:
        """Exchange neighbours of a column as long as that removes a crossing."""
        better = True
        while better:
            better = False
            for index, row in enumerate(rows):
                beside = [
                    ({n: i for i, n in enumerate(rows[other])}, links)
                    for other, links in ((index - 1, self.before), (index + 1, self.after))
                    if 0 <= other < len(rows)
                ]
                for i in range(len(row) - 1):
                    pair = row[i : i + 2]
                    now = sum(_crossings(pair, place, links) for place, links in beside)
                    then = sum(_crossings(pair[::-1], place, links) for place, links in beside)
                    if then < now:
                        row[i : i + 2] = pair[::-1]
                        better = True

    def _apart(self, upper: int, lower: int) -> float:
        """The least distance between the middles of two neighbours in a column."""
        return (self.sizes[upper][1] + self.sizes[lower][1]) / 2 + ROW_GAP

    def _heights(self) -> list[float]:
        y = [0.0] * len(self.sizes)
        for row in self.rows:
            for above, node in pairwise(row):
                y[node] = y[above] + self._apart(above, node)
        for sweep in range(_SETTLING):
            rows = self.rows if sweep % 2 == 0 else self.rows[::-1]
            for row in rows:
                self._settle(row, y)
        return y

    def _settle(self, row: Sequence[int], y: list[float]) -> None:
        """Move one column to where its lines pull it, in its order and with its distances."""
        shift = [0.0]
        for above, node in pairwise(row):
            shift.append(shift[-1] + self._apart(above, node))
        blocks: list[tuple[float, float, int]] = []  # the pull, its weight and how many it moves
        for node, down in zip(row, shift, strict=True):
            total = weight = 0.0
            for other in (*self.before[node], *self.after[node]):
                pull = _PULL[(node >= self.count) + (other >= self.count)]
                total += pull * (y[other] - down)
                weight += pull
            if not weight:
                total, weight = y[node] - down, 1.0
            blocks.append((total, weight, 1))
            while len(blocks) > 1 and blocks[-2][0] / blocks[-2][1] > blocks[-1][0] / blocks[-1][1]:
                one, two = blocks.pop(), blocks.pop()
                blocks.append((one[0] + two[0], one[1] + two[1], one[2] + two[2]))
        index = 0
        for total, weight, size in blocks:
            for _ in range(size):
                y[row[index]] = total / weight + shift[index]
                index += 1


def _parts(count: int, edges: Iterable[_Edge]) -> list[list[int]]:
    """The connected parts, the largest first."""
    whole = list(range(count))

    def root(node: int) -> int:
        while whole[node] != node:
            whole[node] = whole[whole[node]]
            node = whole[node]
        return node

    for a, b in edges:
        low, high = sorted((root(a), root(b)))
        whole[high] = low
    found: dict[int, list[int]] = {}
    for node in range(count):
        found.setdefault(root(node), []).append(node)
    return sorted(found.values(), key=len, reverse=True)


def _in_rows(sizes: Sequence[tuple[float, float]]) -> list[tuple[float, float]]:
    """The left upper corners of rectangles that follow each other like words."""
    most = max([ROW_WIDTH, *(width for width, _ in sizes)])
    corners = []
    x = y = tall = 0.0
    for width, height in sizes:
        if x and x + width > most:
            x, y, tall = 0.0, y + tall + PART_GAP[1], 0.0
        corners.append((x, y))
        x, tall = x + width + PART_GAP[0], max(tall, height)
    return corners


def layout(sizes: Mapping[str, tuple[float, float]], edges: Iterable[tuple[str, str]]) -> Layout:
    """Place the nodes of ``sizes`` (width and height) and the lines of ``edges``."""
    names = list(sizes)
    number = {name: i for i, name in enumerate(names)}
    asked = [(number[a], number[b]) for a, b in dict.fromkeys(edges) if a != b]
    boxes: dict[str, Box] = {}
    lines: dict[_Edge, Line] = {}
    parts = []
    for part in _parts(len(names), asked):
        inside = {node: i for i, node in enumerate(part)}
        own = [(a, b) for a, b in asked if a in inside]
        placed = _Part([sizes[names[n]] for n in part], [(inside[a], inside[b]) for a, b in own])
        parts.append((inside, own, placed))
    corners = _in_rows([placed.extent for _, _, placed in parts])
    for (inside, own, placed), (across, down) in zip(parts, corners, strict=True):
        for node, inner in inside.items():
            left = placed.spans[placed.column[inner]][0]
            boxes[names[node]] = Box(left + across, placed.y[inner] + down, *sizes[names[node]])
        for (a, b), path in zip(own, placed.paths, strict=True):
            points = [
                (x + across, placed.y[inner] + down)
                for inner in path
                for x in placed.spans[placed.column[inner]]
            ][1:-1]
            first = boxes[names[a] if path[0] == inside[a] else names[b]]
            lines[a, b] = Line(
                names[a],
                names[b],
                ((first.x + first.width, first.y), *points),
                back=path[0] != inside[a],
            )
    ends = [
        (across + placed.extent[0], down + placed.extent[1])
        for (_, _, placed), (across, down) in zip(parts, corners, strict=True)
    ]
    return Layout(
        boxes,
        tuple(lines[e] for e in asked),
        width=max((right for right, _ in ends), default=0.0),
        height=max((bottom for _, bottom in ends), default=0.0),
    )
