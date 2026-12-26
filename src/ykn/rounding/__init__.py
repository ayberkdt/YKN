"""How far the result of a computation in floats can be from the exact one.

The question is asked about a :class:`~ykn.rounding.program.Program`, a list of operations, and a
box of inputs. :func:`~ykn.rounding.search.prove` answers with a number that no input of the box
exceeds. The proof uses what IEEE 754 says about ``+ - * /`` and the square root, and one
assumption that has a name: how accurate the C library is (:data:`~ykn.rounding.bound.ACCURACY`).

Needs only the standard library and runs nothing of the project.
"""

from ykn.rounding.bound import ACCURACY, Bounder, Local
from ykn.rounding.intervals import Interval, Undecided
from ykn.rounding.program import Builder, Program, Step, Test, exactly, run
from ykn.rounding.search import BOXES, Bound, Open, prove, unreachable

__all__ = [
    "ACCURACY",
    "BOXES",
    "Bound",
    "Bounder",
    "Builder",
    "Interval",
    "Local",
    "Open",
    "Program",
    "Step",
    "Test",
    "Undecided",
    "exactly",
    "prove",
    "run",
    "unreachable",
]
