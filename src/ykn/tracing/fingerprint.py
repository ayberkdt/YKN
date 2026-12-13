"""Value fingerprints: a digest of what a value holds, for mutation checks and records.

A trace never stores raw values by default (provenance/05_tracing.md); it
stores the type name and a digest. The digest is computed from an
unambiguous, length-prefixed encoding of the value, so two values have the
same digest exactly when they encode the same (up to SHA-256 collisions).

Encodable values:

* ``None``, ``bool``, ``int``, ``float`` (by its IEEE 754 bits, so ``0.0``
  and ``-0.0`` differ and NaN payloads are kept), ``complex``, ``str``,
  ``bytes``, ``bytearray``;
* ``list``, ``tuple`` (told apart), ``dict`` with string keys, ``set`` and
  ``frozenset`` (order-free), of encodable values;
* ``random.Random`` by its ``getstate()``, so a draw that advances a
  generator passed as an input is seen as an in-place update;
* array-like objects with ``dtype``, ``shape`` and a ``tobytes()`` method
  (NumPy arrays among them, without importing NumPy): dtype text, shape and
  the raw bytes;
* dataclass instances whose every attribute is a declared field: the
  qualified class name and each field by name. An instance with any other
  attribute (set in ``__post_init__`` or later, or an extra ``__slots__``
  entry) has no fingerprint, since two values differing only there would
  otherwise get the same digest.

Anything else has no fingerprint (``None``): its digest is unknown and an
in-place update of it cannot be seen. Encoding stops after
:data:`MAX_NODES` nodes or :data:`MAX_BYTES` bytes and gives ``None`` too.
"""

from __future__ import annotations

import dataclasses
import hashlib
import random
import struct
from types import ModuleType
from typing import Any, Final

__all__ = [
    "MAX_BYTES",
    "MAX_NODES",
    "MAX_SHARE_NODES",
    "fingerprint",
    "is_immutable",
    "mutable_parts",
    "type_name",
]

#: Most container nodes visited for one fingerprint.
MAX_NODES: Final = 200_000
#: Most bytes hashed for one fingerprint.
MAX_BYTES: Final = 256 * 1024 * 1024
#: Most objects visited by :func:`mutable_parts` for one value.
MAX_SHARE_NODES: Final = 10_000


_DOUBLE: Final = struct.Struct("<d")


class _TooLarge(Exception):
    pass


class _Opaque(Exception):
    pass


class _Encoder:
    """Collects the length-prefixed encoding; hashed once at the end."""

    def __init__(self) -> None:
        self.parts: list[bytes] = []
        self.nodes = 0
        self.size = 0

    def put(self, tag: bytes, payload: bytes = b"") -> None:
        self.size += len(payload) + 12
        if self.size > MAX_BYTES:
            raise _TooLarge
        self.parts.append(tag + str(len(payload)).encode("ascii") + b":" + payload)

    def value(self, value: Any, depth: int) -> None:
        self.nodes += 1
        if self.nodes > MAX_NODES or depth > 200:
            raise _TooLarge
        kind = type(value)
        if value is None:
            self.put(b"N")
        elif kind is bool:
            self.put(b"T" if value else b"F")
        elif kind is float:
            self.put(b"D", _DOUBLE.pack(value))
        elif isinstance(value, bool):
            self.put(b"T" if value else b"F")
        elif isinstance(value, int):
            self.put(b"I", str(int(value)).encode("ascii"))
        elif isinstance(value, float):
            self.put(b"D", _DOUBLE.pack(value))
        elif isinstance(value, complex):
            self.put(b"C", _DOUBLE.pack(value.real) + _DOUBLE.pack(value.imag))
        elif isinstance(value, str):
            self.put(b"S", value.encode("utf-8", "surrogatepass"))
        elif isinstance(value, bytes | bytearray):
            self.put(b"Y" if isinstance(value, bytes) else b"y", bytes(value))
        elif isinstance(value, list | tuple):
            tag = b"L" if isinstance(value, list) else b"U"
            if value and all(type(item) is float for item in value):
                # A flat sequence of floats, packed in one block (same bits as one by one).
                self.nodes += len(value)
                if self.nodes > MAX_NODES:
                    raise _TooLarge
                self.put(tag + b"f", struct.pack(f"<{len(value)}d", *value))
                return
            self.put(tag, str(len(value)).encode())
            for item in value:
                self.value(item, depth + 1)
        elif isinstance(value, dict):
            if not all(isinstance(key, str) for key in value):
                raise _Opaque
            self.put(b"M", str(len(value)).encode())
            for key in sorted(value):
                self.put(b"K", key.encode("utf-8", "surrogatepass"))
                self.value(value[key], depth + 1)
        elif isinstance(value, set | frozenset):
            parts = sorted(_digest_of(item, depth + 1) for item in value)
            self.put(b"Z" if isinstance(value, frozenset) else b"z", "".join(parts).encode())
        elif isinstance(value, random.Random):
            self.put(b"R", type(value).__qualname__.encode())
            self.value(value.getstate(), depth + 1)
        elif _array_like(value):
            self.put(b"A", str(value.dtype).encode("utf-8"))
            self.value(tuple(int(n) for n in value.shape), depth + 1)
            self.put(b"a", value.tobytes())
        elif (names := _dataclass_fields(value)) is not None:
            self.put(b"O", f"{kind.__module__}.{kind.__qualname__}".encode())
            self.put(b"o", str(len(names)).encode())
            for name in names:
                self.put(b"K", name.encode("utf-8", "surrogatepass"))
                self.value(getattr(value, name), depth + 1)
        else:
            raise _Opaque

    def hexdigest(self) -> str:
        return hashlib.sha256(b"".join(self.parts)).hexdigest()


def _dataclass_fields(value: Any) -> tuple[str, ...] | None:
    """The field names of a dataclass instance holding nothing else, else ``None``."""
    if isinstance(value, type) or not dataclasses.is_dataclass(value):
        return None
    names = tuple(f.name for f in dataclasses.fields(value))
    declared = set(names)
    extra = getattr(value, "__dict__", {})
    if not isinstance(extra, dict) or not set(extra) <= declared:
        return None
    cls: type[Any] = type(value)
    for klass in cls.__mro__:
        slots = klass.__dict__.get("__slots__", ())
        slots = (slots,) if isinstance(slots, str) else tuple(slots)
        if not set(slots) - {"__dict__", "__weakref__"} <= declared:
            return None
    return names


def _array_like(value: Any) -> bool:
    return (
        hasattr(value, "dtype")
        and hasattr(value, "shape")
        and callable(getattr(value, "tobytes", None))
        and isinstance(getattr(value, "shape", None), tuple)
    )


def _digest_of(value: Any, depth: int) -> str:
    encoder = _Encoder()
    encoder.value(value, depth)
    return encoder.hexdigest()


def fingerprint(value: Any) -> str | None:
    """``sha256:<hex>`` of the encoding of ``value``, or ``None`` (module notes)."""
    try:
        return "sha256:" + _digest_of(value, 0)
    except (_TooLarge, _Opaque, RecursionError):
        return None
    except Exception:  # a hostile __getattr__, tobytes or getstate: no fingerprint
        return None


_IMMUTABLE_SCALARS: Final = (type(None), bool, int, float, complex, str, bytes, frozenset)


def is_immutable(value: Any) -> bool:
    """Whether ``value`` is a plain immutable value (scalars, tuples and frozensets of them).

    Sharing an immutable object between an input and an output is not an
    alias that can carry a later in-place update, so it is not recorded.
    """
    if isinstance(value, tuple | frozenset):
        # A tuple or frozenset may hold a mutable object (a frozenset by identity hash).
        return all(is_immutable(item) for item in value)
    return isinstance(value, _IMMUTABLE_SCALARS)


_LEAVES: Final = (type(None), bool, int, float, complex, str, bytes)
_SEQUENCES: Final = (list, tuple, set, frozenset)
#: Built-in containers whose instances have no attributes to walk.
_PLAIN: Final = frozenset({list, tuple, set, frozenset, dict, bytearray})


def _attributes(item: Any, kind: type) -> list[Any]:
    """The attribute values of an instance: its ``__dict__`` and its filled ``__slots__``."""
    found: list[Any] = []
    try:
        attributes = object.__getattribute__(item, "__dict__")
    except AttributeError:
        attributes = None
    if type(attributes) is dict:
        found.extend(attributes.values())
    for cls in kind.__mro__:
        slots = cls.__dict__.get("__slots__", ())
        for name in (slots,) if isinstance(slots, str) else slots:
            if not isinstance(name, str) or name in ("__dict__", "__weakref__"):
                continue
            if name.startswith("__") and not name.endswith("__"):
                name = f"_{cls.__name__.lstrip('_')}{name}"
            try:
                found.append(object.__getattribute__(item, name))
            except AttributeError:
                continue  # an empty slot
    return found


def mutable_parts(value: Any, limit: int = MAX_SHARE_NODES) -> tuple[set[int], bool]:
    """The ``id`` of every mutable object reachable from ``value``, and whether all were seen.

    Two values that reach the same mutable object share it: an update
    through one changes the other (a containment alias). The walk follows
    lists, tuples, dicts (keys and values), sets, frozensets and the
    attributes (``__dict__`` and ``__slots__``) of other objects; array-like
    objects, classes and modules are counted but not entered. Plain
    scalars, strings, bytes, tuples and frozensets are not mutable
    themselves (their subclasses, which may carry attributes, are). The
    walk stops after ``limit`` objects, or when an object refuses to be
    walked, and then reports ``False``: the caller must assume that a
    shared object may have been missed. References held only inside native
    objects (closures, C extension types) are not seen.
    """
    found: set[int] = set()
    seen: set[int] = set()
    alive: list[Any] = []  # keeps every visited object alive, so no id is reused
    stack: list[Any] = [value]
    try:
        while stack:
            item = stack.pop()
            if id(item) in seen:
                continue
            seen.add(id(item))
            alive.append(item)
            if len(seen) > limit:
                return found, False
            kind = type(item)
            if kind in _LEAVES:
                continue
            if kind is not tuple and kind is not frozenset:
                found.add(id(item))
            if issubclass(kind, _SEQUENCES):
                stack.extend(item)
            elif issubclass(kind, dict):
                stack.extend(dict.keys(item))
                stack.extend(dict.values(item))
            elif issubclass(kind, type | ModuleType) or _array_like(item):
                continue
            if kind not in _PLAIN:
                stack.extend(_attributes(item, kind))
    except Exception:  # a hostile __iter__, __hash__ or descriptor: not walked to the end
        return found, False
    return found, True


def type_name(value: Any) -> str:
    """The qualified type name of ``value``, at most 200 characters."""
    kind = type(value)
    module = kind.__module__
    name = kind.__qualname__ if module == "builtins" else f"{module}.{kind.__qualname__}"
    return name[:200]
