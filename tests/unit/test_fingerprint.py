"""Value fingerprints used by trace records and in-place update checks (P4.1)."""

from __future__ import annotations

import dataclasses
import random
from typing import Any

from ykn.tracing.fingerprint import fingerprint, is_immutable, mutable_parts, type_name


class FakeArray:
    """Duck-typed array: dtype, shape and tobytes, without NumPy."""

    def __init__(self, data: bytes, shape: tuple[int, ...], dtype: str = "float64") -> None:
        self.data, self.shape, self.dtype = data, shape, dtype

    def tobytes(self) -> bytes:
        return self.data


def test_types_are_told_apart() -> None:
    values: list[Any] = [
        None,
        True,
        1,
        1.0,
        -0.0,
        0.0,
        "1",
        b"1",
        bytearray(b"1"),
        [1],
        (1,),
        {1},
        frozenset({1}),
        {"a": 1},
        1 + 0j,
    ]
    digests = [fingerprint(v) for v in values]
    assert None not in digests
    assert len(set(digests)) == len(values)


def test_equal_values_give_equal_digests_and_order_matters_where_it_should() -> None:
    assert fingerprint({"a": 1, "b": [2, 3]}) == fingerprint({"b": [2, 3], "a": 1})
    assert fingerprint({3, 1, 2}) == fingerprint({1, 2, 3})
    assert fingerprint([1, 2]) != fingerprint([2, 1])
    assert fingerprint(["ab", "c"]) != fingerprint(["a", "bc"])  # length-prefixed


def test_nan_payloads_and_generators() -> None:
    nan = float("nan")
    assert fingerprint(nan) == fingerprint(float("nan"))
    rng = random.Random(3)
    before = fingerprint(rng)
    rng.random()
    assert fingerprint(rng) != before
    assert fingerprint(random.Random(3)) == before


def test_array_like_objects() -> None:
    a = FakeArray(b"\x00" * 16, (2,))
    assert fingerprint(a) == fingerprint(FakeArray(b"\x00" * 16, (2,)))
    assert fingerprint(a) != fingerprint(FakeArray(b"\x00" * 16, (2,), "int64"))
    assert fingerprint(a) != fingerprint(FakeArray(b"\x00" * 16, (1, 2)))


def test_unknown_or_hostile_objects_have_no_fingerprint() -> None:
    class Hostile:
        dtype = "x"
        shape = (1,)

        def tobytes(self) -> bytes:
            raise RuntimeError("no")

    assert fingerprint(object()) is None
    assert fingerprint({1: "non-string key"}) is None
    assert fingerprint([object()]) is None
    assert fingerprint(Hostile()) is None
    deep: list[Any] = []
    for _ in range(300):
        deep = [deep]
    assert fingerprint(deep) is None


@dataclasses.dataclass(frozen=True)
class Moments:
    mean: tuple[float, ...]
    points: int


@dataclasses.dataclass(frozen=True)
class Renamed:  # same fields, another class: another digest
    mean: tuple[float, ...]
    points: int


@dataclasses.dataclass(slots=True)
class SlottedMoments:
    mean: list[float]
    points: int


def test_dataclasses_are_encoded_by_class_and_fields() -> None:
    a = fingerprint(Moments((1.0, 2.0), 3))
    assert a is not None
    assert fingerprint(Moments((1.0, 2.0), 3)) == a
    assert fingerprint(Moments((1.0, 2.5), 3)) != a
    assert fingerprint(Moments((1.0, 2.0), 4)) != a
    assert fingerprint(Renamed((1.0, 2.0), 3)) != a
    assert fingerprint((1.0, 2.0)) != a
    mutable = SlottedMoments([1.0], 1)
    before = fingerprint(mutable)
    assert before is not None
    mutable.mean.append(2.0)  # an in-place update is seen
    assert fingerprint(mutable) != before
    assert fingerprint(Moments) is None  # the class itself is not a value
    assert fingerprint(Moments((object(),), 1)) is None  # type: ignore[arg-type]


def test_a_dataclass_holding_more_than_its_fields_has_no_fingerprint() -> None:
    @dataclasses.dataclass
    class Cached:
        x: float

        def __post_init__(self) -> None:
            self.cache = self.x * 2  # not a field: two values could differ only here

    assert fingerprint(Cached(1.0)) is None

    class ExtraSlot(SlottedMoments):
        __slots__ = ("hidden",)

    assert fingerprint(ExtraSlot([1.0], 1)) is None


class Slotted:
    __slots__ = ("__hidden", "empty", "public")

    def __init__(self, hidden: Any = None, public: Any = None) -> None:
        self.__hidden = hidden
        self.public = public


def test_mutable_parts_follow_containers_attributes_and_slots() -> None:
    shared = [1, 2]
    parts, complete = mutable_parts({"k": (shared, 3), "s": frozenset({4})})
    assert complete
    assert id(shared) in parts
    assert mutable_parts((1, "a", frozenset({2.0}))) == (set(), True)
    hidden, public = [0], {"x": 1}
    parts, complete = mutable_parts(Slotted(hidden, public))  # an empty slot is skipped
    assert complete
    assert {id(hidden), id(public)} <= parts
    holder = FakeArray(b"", ())
    holder.extra = shared  # type: ignore[attr-defined]
    parts, _ = mutable_parts([holder])
    assert id(holder) in parts
    assert id(shared) not in parts  # an array is not entered


def test_mutable_parts_stop_at_the_limit_or_a_hostile_object() -> None:
    parts, complete = mutable_parts([[i] for i in range(50)], limit=10)
    assert complete is False
    assert len(parts) <= 10

    class Hostile(list[int]):
        def __iter__(self) -> Any:
            raise RuntimeError("no")

    assert mutable_parts(Hostile())[1] is False


def test_immutability_and_type_names() -> None:
    assert is_immutable((1, "a", (2.0, None)))
    assert not is_immutable((1, [2]))
    assert is_immutable(frozenset({1, "a"}))
    assert not is_immutable(frozenset({Slotted()}))  # held by identity hash, still mutable
    assert not is_immutable([1])
    assert type_name([]) == "list"
    assert type_name(FakeArray(b"", ())).endswith("FakeArray")
