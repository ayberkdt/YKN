"""How long one question may take, on every system and in every thread.

A signal could end the work anywhere, but Windows has none for this and a thread gets none. So the
loops that can take long look at the clock themselves: :func:`go_on` raises :class:`TooLong` once
the time is up that :func:`patience` gave. Without that there is no limit, and nothing is raised.

What is counted in steps ends at the same place on every machine, and those limits come first.
This one is for what nobody thought of.
"""

from __future__ import annotations

import time
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from typing import Final

__all__ = ["TooLong", "go_on", "patience"]


class TooLong(Exception):
    """The time that was given for a question is up."""

    def __init__(self, seconds: float) -> None:
        super().__init__(f"it takes longer than {seconds:g} seconds")
        self.seconds = seconds


#: When the time is up, and how much of it there was.
_UNTIL: Final[ContextVar[tuple[float, float] | None]] = ContextVar("until", default=None)


@contextmanager
def patience(seconds: float | None) -> Iterator[None]:
    """Give what is done inside so many seconds, and never more than it has already."""
    before = _UNTIL.get()
    until = before if seconds is None else (time.monotonic() + seconds, seconds)
    if before is not None and until is not None and before[0] < until[0]:
        until = before
    token = _UNTIL.set(until)
    try:
        yield
    finally:
        _UNTIL.reset(token)


def go_on() -> None:
    """Raise :class:`TooLong` if the time is up."""
    until = _UNTIL.get()
    if until is not None and time.monotonic() > until[0]:
        raise TooLong(until[1])
