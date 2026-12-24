"""The placing of a graph (ADR-0044): what every picture has to keep, on many random graphs."""

from __future__ import annotations

import itertools
import random
from collections.abc import Sequence

import pytest

from ykn.reporting.layout import (
    _PULL,
    COLUMN_GAP,
    PART_GAP,
    ROW_GAP,
    ROW_WIDTH,
    Layout,
    _columns,
    _crossings,
    _in_rows,
    _middle,
    _Part,
    layout,
    sequence,
)

Edges = list[tuple[str, str]]


def _random(seed: int) -> tuple[dict[str, tuple[float, float]], Edges]:
    rng = random.Random(seed)
    names = [f"n{i}" for i in range(rng.randint(1, 45))]
    sizes = {name: (float(rng.randint(20, 200)), rng.choice([24.0, 44.0])) for name in names}
    count = rng.randint(0, 2 * len(names))
    return sizes, [(rng.choice(names), rng.choice(names)) for _ in range(count)]


@pytest.mark.parametrize("seed", range(60))
def test_nodes_stand_apart_and_lines_lead_from_one_to_the_other(seed: int) -> None:
    sizes, edges = _random(seed)
    placed = layout(sizes, edges)
    assert layout(dict(sizes), list(edges)) == placed  # nothing is random
    boxes = placed.boxes
    assert {name: (box.width, box.height) for name, box in boxes.items()} == sizes
    for box in boxes.values():
        assert 0 <= box.x <= placed.width - box.width + 1e-9
        half = box.height / 2
        assert half - 1e-9 <= box.y <= placed.height - half + 1e-9
    for one, two in itertools.combinations(boxes.values(), 2):
        beside = one.x + one.width <= two.x or two.x + two.width <= one.x
        assert beside or abs(one.y - two.y) >= (one.height + two.height) / 2 + ROW_GAP - 1e-9
    asked = {edge for edge in edges if edge[0] != edge[1]}
    assert {(line.source, line.target) for line in placed.lines} == asked
    assert len(placed.lines) == len(asked)
    for line in placed.lines:
        left, right = (line.target, line.source) if line.back else (line.source, line.target)
        start, end = line.points[0], line.points[-1]
        assert start == (boxes[left].x + boxes[left].width, boxes[left].y)
        assert end == (boxes[right].x, boxes[right].y)
        across = [x for x, _ in line.points]
        assert across == sorted(across)
        assert boxes[left].x + boxes[left].width < boxes[right].x
        # level through a column, so the bends lie between two
        for (x1, y1), (x2, y2) in zip(line.points[:-1:2], line.points[1:-1:2], strict=True):
            assert (y1, x1 <= x2) == (y2, True)


def _passes(placed: Layout, line: int) -> list[str]:
    """The nodes that a line runs through: none may be on its way."""
    found = []
    drawn = placed.lines[line]
    for (x1, y), (x2, _) in zip(drawn.points[2:-1:2], drawn.points[3:-1:2], strict=True):
        for name, box in placed.boxes.items():
            if name not in (drawn.source, drawn.target) and (
                box.x < x2 and x1 < box.x + box.width and abs(box.y - y) < box.height / 2
            ):
                found.append(name)
    return found


@pytest.mark.parametrize("seed", range(60))
def test_no_line_runs_through_a_node(seed: int) -> None:
    placed = layout(*_random(seed))
    assert [_passes(placed, i) for i in range(len(placed.lines))] == [[]] * len(placed.lines)


def test_what_rests_on_nothing_circular_leads_to_the_right() -> None:
    rng = random.Random(5)
    for _ in range(40):
        names = [f"n{i}" for i in range(rng.randint(2, 25))]
        pairs = [(a, b) for a, b in itertools.combinations(names, 2) if rng.random() < 0.15]
        rng.shuffle(pairs)
        shuffled = names[:]
        rng.shuffle(shuffled)
        placed = layout(dict.fromkeys(shuffled, (50.0, 24.0)), pairs)
        assert not any(line.back for line in placed.lines)


def test_a_cycle_has_one_line_that_leads_back() -> None:
    placed = layout(dict.fromkeys("abcd", (50.0, 24.0)), [("a", "b"), ("b", "c"), ("c", "a")])
    assert [line.back for line in placed.lines].count(True) == 1
    both = layout(dict.fromkeys("ab", (50.0, 24.0)), [("a", "b"), ("b", "a")])
    assert sorted(line.back for line in both.lines) == [False, True]


def test_a_node_that_calls_itself_has_no_line() -> None:
    assert layout({"a": (50.0, 24.0)}, [("a", "a")]).lines == ()
    empty = layout({}, [])
    assert (dict(empty.boxes), empty.lines, empty.width, empty.height) == ({}, (), 0.0, 0.0)


def test_a_tree_is_drawn_without_a_crossing() -> None:
    rng = random.Random(8)
    for _ in range(30):
        names = [f"n{i}" for i in range(rng.randint(2, 40))]
        edges = [(names[rng.randrange(i)], names[i]) for i in range(1, len(names))]
        rng.shuffle(edges)
        placed = layout(dict.fromkeys(names, (60.0, 24.0)), edges)
        for one, two in itertools.combinations(placed.lines, 2):
            if one.points[1][0] == two.points[1][0]:  # both leave the same column
                order = (one.points[0][1] - two.points[0][1], one.points[2][1] - two.points[2][1])
                assert order[0] * order[1] >= 0


def test_a_chain_is_straight_and_its_columns_are_apart() -> None:
    placed = layout(
        {"a": (90.0, 24.0), "b": (30.0, 24.0), "c": (50.0, 24.0)}, [("a", "b"), ("b", "c")]
    )
    assert len({box.y for box in placed.boxes.values()}) == 1
    assert placed.boxes["b"].x == 90.0 + COLUMN_GAP
    assert placed.boxes["c"].x == 90.0 + COLUMN_GAP + 30.0 + COLUMN_GAP


def test_crossings_are_counted_as_pairs_in_another_order() -> None:
    rng = random.Random(3)
    for _ in range(50):
        above, below = list(range(rng.randint(1, 7))), list(range(10, 10 + rng.randint(1, 7)))
        links = {a: [b for b in below if rng.random() < 0.5] for a in above}
        rng.shuffle(above)
        rng.shuffle(below)
        place = {b: i for i, b in enumerate(below)}
        lines = [(i, place[b]) for i, a in enumerate(above) for b in links[a]]
        slow = sum((p[0] - q[0]) * (p[1] - q[1]) < 0 for p, q in itertools.combinations(lines, 2))
        assert _crossings(above, place, links) == slow


def _against(order: list[int], weights: dict[tuple[int, int], float]) -> float:
    rank = {node: i for i, node in enumerate(order)}
    return sum(weight for (a, b), weight in weights.items() if rank[a] > rank[b])


def test_the_order_has_little_against_it() -> None:
    """Never more than half of the weight, and close to the least that any order leaves."""
    rng = random.Random(11)
    excess = []
    for _ in range(60):
        count = rng.randint(2, 6)
        pairs = [(a, b) for a in range(count) for b in range(count) if a != b]
        weights = {pair: float(rng.randint(1, 9)) for pair in pairs if rng.random() < 0.6}
        order = sequence(count, weights)
        assert sorted(order) == list(range(count))
        found = _against(order, weights)
        least = min(_against(list(p), weights) for p in itertools.permutations(range(count)))
        assert found <= sum(weights.values()) / 2
        excess.append(found - least)
    assert sum(extra == 0 for extra in excess) >= 55


def test_no_node_has_a_better_place_in_the_order() -> None:
    rng = random.Random(12)
    for _ in range(60):
        count = rng.randint(8, 14)
        pairs = [(a, b) for a in range(count) for b in range(count) if a != b]
        weights = {pair: float(rng.randint(1, 9)) for pair in pairs if rng.random() < 0.5}
        order = sequence(count, weights)
        least = _against(order, weights)
        for node in order:
            others = [n for n in order if n != node]
            for place in range(count):
                assert _against([*others[:place], node, *others[place:]], weights) >= least


def test_the_same_parts_stand_beside_each_other() -> None:
    """Small parts follow each other like words, until a row is full."""
    pairs = [(f"a{i}", f"b{i}") for i in range(12)]
    placed = layout(dict.fromkeys(itertools.chain(*pairs), (100.0, 24.0)), pairs)
    rows = {placed.boxes[a].y for a, _ in pairs}
    assert 1 < len(rows) < 12
    assert placed.width <= 1000.0


# --- how good a picture is ---------------------------------------------------------------------


def _acyclic(rng: random.Random, count: int, share: float) -> list[tuple[int, int]]:
    return [pair for pair in itertools.combinations(range(count), 2) if rng.random() < share]


def test_no_node_could_move_to_make_the_lines_shorter() -> None:
    rng = random.Random(21)
    for _ in range(200):
        count = rng.randint(1, 14)
        edges = _acyclic(rng, count, 0.25)
        column = _columns(count, edges)
        assert min(column) == 0
        assert all(column[a] < column[b] for a, b in edges)
        for node in range(count):
            before = [column[a] for a, b in edges if b == node]
            after = [column[b] for a, b in edges if a == node]
            if len(after) > len(before):
                assert column[node] == min(after) - 1
            elif len(before) > len(after):
                assert column[node] == max(before) + 1


def test_the_median_of_the_places_beside_a_node() -> None:
    assert _middle([3]) == 3
    assert _middle([1, 4]) == 2.5
    assert _middle([0, 1, 5]) == 1
    assert _middle([0, 1, 2, 9]) == (1 * 7 + 2 * 1) / 8  # near the two that lie together
    assert _middle([0, 7, 8, 9]) == (7 * 1 + 8 * 7) / 8
    assert _middle([2, 2, 5, 5]) == 3.5


def _crossed(one: Sequence[int], two: Sequence[int], links: dict[int, list[int]]) -> int:
    return _crossings(one, {node: i for i, node in enumerate(two)}, links)


def test_few_lines_cross_that_would_not_have_to() -> None:
    """On three columns the least number of crossings is found by trying every order."""
    rng = random.Random(4)
    extra = least_of_all = 0
    for _ in range(80):
        left, middle, right = (range(a, a + rng.randint(2, 4)) for a in (0, 10, 20))
        links: dict[int, list[int]] = {n: [] for n in (*left, *middle, *right)}
        for one, two in ((left, middle), (middle, right)):
            for a in one:
                links[a] = sorted(rng.sample(list(two), rng.randint(1, len(two))))
            for b in two:  # every node has a line to the left, so that it stays in its column
                if not any(b in links[a] for a in one):
                    links[rng.choice(list(one))].append(b)
        number = {node: i for i, node in enumerate(links)}
        edges = [(number[a], number[b]) for a, ends in links.items() for b in ends]
        part = _Part([(50.0, 24.0)] * len(number), edges)
        assert [len(row) for row in part.rows] == [len(left), len(middle), len(right)]
        least = min(
            min(_crossed(p, order, links) for p in itertools.permutations(left))
            + min(_crossed(order, p, links) for p in itertools.permutations(right))
            for order in itertools.permutations(middle)
        )
        found = part._crossed(part.rows)
        assert found >= least
        extra += found - least
        least_of_all += least
    assert least_of_all > 200
    assert extra <= 0.02 * least_of_all


def test_no_exchange_of_two_neighbours_would_remove_a_crossing() -> None:
    rng = random.Random(9)
    for _ in range(200):
        count = rng.randint(3, 22)
        edges = {(rng.randrange(i), i) for i in range(1, count)}  # in one piece
        edges |= {(a, b) for a, b in _acyclic(rng, count, 0.1)}
        part = _Part([(50.0, 24.0)] * count, sorted(edges))
        least = part._crossed(part.rows)
        for index, row in enumerate(part.rows):
            for i in range(len(row) - 1):
                other = [*row[:i], row[i + 1], row[i], *row[i + 2 :]]
                rows = [*part.rows[:index], other, *part.rows[index + 1 :]]
                assert part._crossed(rows) >= least


def test_no_part_of_a_column_is_drawn_to_another_height() -> None:
    """The heights are the ones of least squares: along a run of nodes that touch, the lines pull
    the upper ones down and the lower ones up, and all of them together nowhere."""
    rng = random.Random(6)
    for _ in range(60):
        count = rng.randint(2, 16)
        edges = [(rng.randrange(i), i) for i in range(1, count)]
        edges += [e for e in _acyclic(rng, count, 0.08) if e not in edges]
        sizes = [(50.0, rng.choice([24.0, 44.0])) for _ in range(count)]
        part = _Part(sizes, edges)
        for row in part.rows:
            total = 0.0
            for i, node in enumerate(row):
                for other in (*part.before[node], *part.after[node]):
                    weight = _PULL[(node >= count) + (other >= count)]
                    total += weight * (part.y[other] - part.y[node])
                assert total > -1.0  # the upper ones are not drawn up
                if i + 1 == len(row) or _room(part, node, row[i + 1]) > 0.01:
                    assert abs(total) < 1.0
                    total = 0.0


def _room(part: _Part, upper: int, lower: int) -> float:
    """What is free between two nodes beyond the least distance."""
    apart = (part.sizes[upper][1] + part.sizes[lower][1]) / 2 + ROW_GAP
    return part.y[lower] - part.y[upper] - apart


@pytest.mark.parametrize("seed", range(20))
def test_the_picture_is_as_large_as_what_is_in_it(seed: int) -> None:
    placed = layout(*_random(seed))
    boxes = placed.boxes.values()
    points = [point for line in placed.lines for point in line.points]
    left, right = [box.x for box in boxes], [box.x + box.width for box in boxes]
    assert (min(left), max(right)) == (0, placed.width)
    # a line may pass above or below every name
    top = [*(box.y - box.height / 2 for box in boxes), *(y for _, y in points)]
    bottom = [*(box.y + box.height / 2 for box in boxes), *(y for _, y in points)]
    assert min(top) == pytest.approx(0, abs=1e-9)
    assert max(bottom) == pytest.approx(placed.height, abs=1e-9)


def test_parts_fill_a_row_before_the_next_begins() -> None:
    across, down = PART_GAP
    rest = ROW_WIDTH - 400 - across
    assert _in_rows([(400, 30), (rest, 50), (10, 5)]) == [(0, 0), (400 + across, 0), (0, 50 + down)]
    assert _in_rows([(400, 30), (rest + 1, 50)]) == [(0, 0), (0, 30 + down)]
    # one wide part makes room for the others below it
    assert _in_rows([(3000, 30), (1000, 9), (1000, 8)])[1:] == [(0, 56), (1000 + across, 56)]
