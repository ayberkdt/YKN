"""Classes that say what an operator does with their objects, and functions that use them."""

import math
from dataclasses import dataclass
from typing import NamedTuple

MU = 2.0
SCALE = 3.0


WEIGHTS = {}
WEIGHTS.update(a=2.0, b=3.0)
POWERS = [1, 2]
USED = []


def set_mu(x):
    global MU
    MU = x


def with_mu(x):
    """Another function can change what this one works with."""
    return MU * x


def with_scale(x):
    return SCALE * x


def with_weights(x):
    """The dictionary is empty where it is made, and nowhere else."""
    return WEIGHTS["a"] * x if "a" in WEIGHTS else x


def with_powers(x):
    return sum(x**n for n in POWERS)


def with_what_was_used(x):
    """Every call changes the list, and the next one sees it."""
    USED.append(x)
    return len(USED) * x


class Law:
    """Its objects share a table that one of its methods fills."""

    table = {}
    fixed = {"a": 2.0}

    def learn(self, name, value):
        self.table[name] = value

    def known(self, x):
        return x if "a" in self.table else 2 * x

    def from_the_start(self, x):
        return self.fixed["a"] * x


@dataclass
class Odd:
    """Everything is a little different from what one expects."""

    x: float
    y: float

    def __add__(self, other):
        if not isinstance(other, Odd):
            return NotImplemented
        return Odd(self.x + 2 * other.x, self.y + other.y)

    def __radd__(self, other):
        return Odd(self.x + 5 * other, self.y)

    def __sub__(self, other):
        return self.x - other.y

    def __mul__(self, k):
        return Odd(self.x * k, self.y * k)

    def __rmul__(self, k):
        return Odd(self.x * k + 1, self.y * k)

    def __truediv__(self, k):
        return Odd(self.x / k, self.y)

    def __pow__(self, n):
        return self.x**n + 1

    def __matmul__(self, other):
        return self.x * other.x + self.y * other.y

    def __neg__(self):
        return Odd(-self.x + 1, -self.y)

    def __pos__(self):
        return self.x + self.y

    def __abs__(self):
        return math.hypot(self.x, self.y)

    def __float__(self):
        return self.x * 1.5

    def __lt__(self, other):
        return self.x < other.x

    def __eq__(self, other):
        return self.x == other.x

    def __getitem__(self, k):
        return (self.y, self.x)[k]

    def __call__(self, t):
        return self.x * t

    def __iter__(self):
        return iter((self.y, self.x))

    def __len__(self):
        return 7

    def __contains__(self, k):
        return k == 3

    def __bool__(self):
        return self.y > 100


@dataclass(frozen=True)
class Plain:
    """A data class compares its fields and can do nothing else."""

    a: float
    b: float = 2.0


class Pair(NamedTuple):
    """A tuple with names."""

    first: float
    second: float


def added(p: Odd, q: Odd):
    return (p + q).x


def added_from_the_right(p: Odd, k):
    return (k + p).x


def taken_away(p: Odd, q: Odd):
    return p - q


def scaled(p: Odd, k):
    return (p * k).x + 10 * (k * p).x


def divided(p: Odd, k):
    return (p / k).x


def raised(p: Odd):
    return p**2


def product(p: Odd, q: Odd):
    return p @ q


def negated(p: Odd):
    return (-p).x


def as_it_is(p: Odd):
    return +p


def size(p: Odd):
    return abs(p)


def as_float(p: Odd):
    return float(p) + math.sqrt(p)


def smaller(p: Odd, q: Odd):
    return 1.0 if p < q else 2.0


def larger(p: Odd, q: Odd):
    """The class has no ``__gt__``, so Python asks the other side."""
    return 1.0 if p > q else 2.0


def alike(p: Odd, q: Odd):
    return 1.0 if p == q else 2.0


def unlike(p: Odd, q: Odd):
    return 1.0 if p != q else 2.0


def first(p: Odd):
    return p[0]


def evaluated(p: Odd, k):
    return p(k)


def taken_apart(p: Odd):
    u, v = p
    return u - 2 * v


def gone_through(p: Odd):
    return sum(k * part for k, part in enumerate(p))


def counted(p: Odd):
    return len(p) * p.x


def inside(p: Odd):
    return p.x if 3 in p else p.y


def there(p: Odd):
    return p.x if p else p.y


def added_up(p: Odd, q: Odd):
    p += q
    return p.x


def made_here(k):
    """The same with objects that the function makes itself."""
    p, q = Odd(k, 1.0), Odd(2.0, k)
    total = (p + q).x + p[0] + len(p) + abs(q) + (3 * q).x
    u, v = p
    return total + u - v + (p @ q)


def same_fields(k):
    return 1.0 if Plain(k) == Plain(k, 2.0) else 2.0


def other_fields(k):
    return 1.0 if Plain(k) == Plain(k, 3.0) else 2.0


def of_a_pair(pair: Pair):
    first, second = pair
    return first - second + pair[1] * len(pair)


def of_a_pair_made_here(k):
    pair = Pair(k, 3.0)
    first, second = pair
    return first - second + pair[0] * len(pair)


def with_what_it_was_given(p: Plain, k):
    return {"twice": 2 * k, "of": p, "by": math.sin, "sure": True}


def plain_as_number(p: Plain):
    return p + 1


def plain_as_sequence(p: Plain):
    return p[0]


def plain_as_function(p: Plain):
    return p(1)


def the_same_plain(p: Plain, q: Plain):
    return 1.0 if p == q else 2.0


def largest(p: Odd, k):
    return max(p, k)


BASE = [1.0, 2.0]


def through_another_name(x):
    """The list of the module is changed, although its name is nowhere near the change."""
    own = BASE
    own[0] = x
    return own[0] + own[1]


def with_a_copy(x):
    own = list(BASE)
    own[0] = x
    return own[0] + own[1]


def twice_through_a_zip(x):
    """The second sum is empty: a zip can be gone through once."""
    pairs = zip((x, 2 * x), (3.0, 4.0))
    first = sum(a * b for a, b in pairs)
    return first + sum(a for a, _ in pairs)


def twice_through_a_generator(x):
    squares = (k * x for k in (1, 2, 3))
    return max(squares) - min(squares)


def twice_through_a_list(x):
    squares = [k * x for k in (1, 2, 3)]
    return sum(squares) - squares[0]


def pairs_of_one_iterator(x):
    """Two and two elements, because both sides take them from the same iterator."""
    one = iter((x, 2 * x, 3 * x, 5 * x))
    return sum(a * b for a, b in zip(one, one))


def the_next_ones(x):
    rest = iter((x, 2 * x, 3 * x))
    first = next(rest)
    return first + 10 * sum(rest) + next(iter(()), 7.0)


def a_list_is_no_tuple(x):
    return x if [1, 2] == (1, 2) else 2 * x


def an_iterator_is_true(x):
    return x if (k for k in ()) else 2 * x
