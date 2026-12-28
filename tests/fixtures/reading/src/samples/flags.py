"""Conditions on what another package has under a name. Nobody can tell from here what that is.

``elsewhere`` is not in the project. Its names can stand for False, for None or for a text, and a
reader that takes them for something, as any function or type is, chooses a way in silence.
"""

import elsewhere
import numpy as np
from elsewhere import LEVEL, MODE


def flag(x):
    if elsewhere.DEBUG:
        return 3 * x
    return 4 * x


def no_flag(x):
    if not elsewhere.DEBUG:
        return 3 * x
    return 4 * x


def in_one_line(x):
    return 3 * x if elsewhere.DEBUG else 4 * x


def flag_and_sign(x):
    if elsewhere.DEBUG and x > 0:
        return 3 * x
    return 4 * x


def as_bool(x):
    if bool(elsewhere.DEBUG):
        return 3 * x
    return 4 * x


def any_of(x):
    if any([elsewhere.DEBUG, False]):
        return 3 * x
    return 4 * x


def mode(x):
    if MODE == "fast":
        return 3 * x
    return 4 * x


def not_mode(x):
    if MODE != "fast":
        return 3 * x
    return 4 * x


def by_match(x):
    match MODE:
        case "fast":
            return 3 * x
    return 4 * x


def nothing(x):
    if elsewhere.OPTION is None:
        return 3 * x
    return 4 * x


def two_of_them(x):
    if elsewhere.OPTION == elsewhere.FAST:
        return 3 * x
    return 4 * x


def the_same_object(x):
    if elsewhere.OPTION is elsewhere.FAST:
        return 3 * x
    return 4 * x


def level(x):
    if LEVEL > 3:
        return 3 * x
    return 4 * x


def can_be_called(x):
    if callable(elsewhere.thing):
        return 3 * x
    return 4 * x


def scaled(x):
    return x * elsewhere.SCALE


def by_default(x, how=elsewhere.FAST):
    if how is elsewhere.FAST:
        return 3 * x
    return 4 * x


def of_numpy(x, dtype=np.float64):
    if dtype == np.float32:
        return 3 * x
    return 4 * x


def of_a_class(x, kind=elsewhere.DataFrame):
    if kind == "table":
        return 3 * x
    return 4 * x


def of_truth(x):
    if np.True_ and not np.False_:
        return 3 * x
    return 4 * x
