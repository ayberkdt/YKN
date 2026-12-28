"""Places where code contradicts itself (ADR-0057): what is asked about, and what is not.

Each sample was written by hand after something that stands, or stood, in published code: the
ones in ``ASKED`` after a slip that was corrected there or that still is one, those in ``FINE``
after code that is as it should be and that an earlier form of the rules asked about.
"""

from __future__ import annotations

import ast
import textwrap
from pathlib import Path

import pytest

from ykn._core.config import ProjectConfig
from ykn.reading.project import Sources
from ykn.slips.calls import Calls
from ykn.slips.rules import RULES, Slip, slips_in
from ykn.slips.units import DEGREES, RADIANS, angles_in, unit_of
from ykn.slips.words import leaves, parts, same_shape


def slips(code: str) -> list[Slip]:
    return slips_in(ast.parse(textwrap.dedent(code)), "sample.py", "sample")


#: The rule, the code, and a part of the question.
ASKED: list[tuple[str, str, str]] = [
    # --- the same thing twice
    ("same-twice", "ok = x.has_bounds() != x.has_bounds()", "x.has_bounds() stands twice"),
    ("same-twice", "depth = min(top[iz] - d, top[iz] - d)", "top[iz] - d stands twice"),
    ("same-twice", "dx = p.x - p.x", "p.x stands twice"),
    ("same-twice", "if a is None or b is None or a is None: pass", "a is None stands twice"),
    ("same-twice", "phi = np.arctan2(v, v)", "v stands twice"),
    ("same-twice", "ratio = (a + b) / (a + b)", "a + b stands twice"),
    ("same-twice", "x0 = low + 2 / 3 * (high - high)", "high stands twice"),
    ("same-twice", "steps = int(round(window / window))", "window stands twice"),
    # --- branches
    ("same-branch", "f = min if name == 'min' else min", "both ways give the same"),
    (
        "same-branch",
        """
        if scaled:
            y = x * 2
        else:
            y = x * 2
        """,
        "both ways do the same",
    ),
    (
        "same-branch",
        """
        if kind == 1:
            y = f(x)
        elif kind == 2:
            y = f(x)
        else:
            y = f(x)
        """,
        "all ways do the same",
    ),
    ("same-branch", "n = 1 if a else 1 if b else 1", "all ways give the same"),
    (
        "same-branch",
        """
        if kind == 1:
            y = f(x)
        else:
            if scaled:
                y = 2 * x
            else:
                y = 2 * x
        """,
        "both ways do the same",
    ),
    (
        "asked-twice",
        """
        if kind == 1:
            y = a
        elif kind == 2:
            y = b
        elif kind == 1:
            y = c
        """,
        "here the answer is always no",
    ),
    # --- two names with the value of each other
    ("crossed", "row = {'mean': stats['std'], 'std': stats['mean']}", "mean gets what is called"),
    ("crossed", "axis(low=1, mean=row.std, std=row.mean)", "mean gets what is called std"),
    (
        "crossed",
        "lat_grid = resample(field.lon, step)\nlon_grid = resample(field.lat, step)",
        "lat_grid gets what is called lon",
    ),
    # --- a name that was forgotten
    (
        "left-over",
        """
        rate1 = rxn1.rate(T, P)
        rate2 = rxn1.rate(T, P)
        print(rate1, rxn2)
        """,
        "rxn1 stands in both, and there is rxn2",
    ),
    (
        "left-over",
        """
        def reflection(n0, n1, theta0, theta1):
            above = n0 * np.cos(theta1) - n1 * np.cos(theta0)
            return above / (n1 * np.cos(theta1) + n1 * np.cos(theta0))
        """,
        "n1 stands in both, and there is n0",
    ),
    (
        "left-over",
        """
        lats, lons = columns
        lats = lats * d2r
        lons = lats * d2r
        """,
        "lats stands in both, and there is lons",
    ),
    (
        "left-over",
        """
        def total(R_s, R_p, T_s, T_p):
            R = (R_s + R_p) / 2
            T = (R_s + R_p) / 2
            return R, T, T_s, T_p
        """,
        "R_s stands in both, and there is T_s",
    ),
    (
        "left-over",
        """
        def without(x, y, repeated):
            x = np.delete(x, repeated)
            y = np.delete(x, repeated)
            return x, y
        """,
        "x stands in both, and there is y",
    ),
    (
        "left-over",
        """
        def speeds(r1, r2, a, mu):
            v1 = math.sqrt(mu * (2 / r1 - 1 / a))
            v2 = math.sqrt(mu * (2 / r1 - 1 / a))
            return v1, v2
        """,
        "r1 stands in both, and there is r2",
    ),
    # --- the variable of another loop
    (
        "old-loop",
        """
        def balanced(reactants, products):
            for reactant in reactants:
                check(reactant)
            for product in products:
                if not product.ok:
                    raise ValueError(f"{reactant} is wrong")
        """,
        "reactant belongs to the loop at line 3, which is over",
    ),
    (
        "old-loop",
        """
        def traces(parts, targets):
            for i_k in range(len(targets)):
                shift(targets[i_k])
            for part in parts:
                for k in range(len(targets)):
                    out[part][i_k] = trace(targets[k])
        """,
        "i_k belongs to the loop at line 3, which is over",
    ),
    # --- angles and units
    ("half-plane", "phase = np.arctan(coef_sin[k] / coef_cos[k])", "arctan2 has the half plane"),
    ("half-plane", "phi = math.atan(y / x)", "atan2 has the half plane"),
    ("two-units", "day = (microsecond + second + minute * 60) / 86400", "are counted differently"),
    ("two-units", "late = t_ms > limit_sec", "t_ms and limit_sec are counted differently"),
    ("no-radians", "z = np.sin(lat_deg)", "lat_deg is in degrees, as its name says"),
    ("no-radians", "z = np.cos(90 - lat_deg)", "lat_deg is in degrees"),
    ("no-radians", "z = np.deg2rad(phase_rad)", "phase_rad is in radians"),
    (
        "no-radians",
        '''
        def height(lat):
            """Height of the pole.

            Parameters
            ----------
            lat : float
                Latitude in degrees.
            """
            return np.sin(2 * lat)
        ''',
        "lat is in degrees, says the docstring",
    ),
    (
        "no-radians",
        '''
        def turned(theta):
            """:param theta: angle [rad]"""
            return np.radians(theta)
        ''',
        "theta is in radians, says the docstring",
    ),
]

FINE: list[str] = [
    # x is no number, or it is the only one that is not equal to itself
    "bad = x != x or float(x) != float(x)",
    "one = units.metre**3 / units.metre**3",
    "pairs = [rng.normal() - rng.normal(), next(it) - next(it)]",
    "zero = 2.0 - 2.0",
    # arrays of ones and zeros
    "ones = 2 * (t / t)\nzeros = t - t\nflat = t - t + t.mean()",
    "zero = rm[0, 0, 0] - rm[0, 0, 0]\none = v[0] / v[0]",
    # a sum of numbers is no number if one of them is none, and f is asked whether it is steady
    "bad = x.sum() != x.sum()\nnan = arb(0) / arb(0)\nok = f('a', 1) == f('a', 1)",
    "if ready():\n    pass\nelse:\n    pass",
    # the second question can have another answer
    "if reader.read():\n    a = 1\nelif reader.read():\n    a = 2",
    # a case that is known, and the default beside it
    """
    if shell == "notebook":
        return True
    elif shell == "terminal":
        return False
    else:
        return False
    """,
    "n = 1 if text else 3 if listed else 3",
    "if a:\n    y = f(x)\nelif b:\n    y = f(x)",
    # things of one kind that change places
    "s = old_k\nk = old_s",
    "back(r_species=rxn.p_species, p_species=rxn.r_species)",
    "u_num = grad(-psi_th, x)\nu_th = grad(-psi_num, x)",
    # more than one thing was changed, and the rest is meant to stay
    "m1_vec = xyz[m1] - c1\nm2_vec = xyz[m2] - c1\nprint(c2)",
    "l_max = most(state.l).to(s_l.units)\nw_max = most(state.w).to(s_l.units)\nprint(s_w)",
    # both begin as the same thing
    "r1 = np.copy(s1)\nr2 = np.copy(s1)\nprint(s2)",
    "index = self._cursor\n_cursor = self._cursor\nprint(index)",
    # the name says degrees, and the value is in radians
    "az_deg = np.deg2rad(az)\neast = np.sin(az_deg)",
    "lat_deg = lat * math.pi / 180\nz = np.sin(lat_deg)",
    "late = now - WAIT_SECONDS - MINUTE",
    # opposites that are meant so
    "back = {'x': y, 'y': x}",
    "move(source=target, target=source)",
    "reverse = {'reactants': r.products, 'products': r.reactants}",
    "k_new = q.transpose()\nq_new = k.transpose()",
    "attend(q=k, k=q)",
    "cos_c = np.sin(lat)\nsin_c = np.cos(lat)",
    "ymin = tmp_ymax\nymax = tmp_ymin",
    "outputs = self._inputs\ninputs = self._outputs",
    "turn_y = a_z * b_x - a_x * b_z\nturn_z = a_x * b_y - a_y * b_x",
    "d_u = X / m - q * w + r * v\nd_v = Y / m - r * u + p * w",
    "plot(xlabel=ylabel, ylabel=xlabel)",
    """
    class Scale:
        def inverse(self):
            return Scale(sx=self.sy / self.area, sy=self.sx / self.area)
    """,
    # one value under two names
    "m0 = opt.m0\nm_proxy = opt.m0\nm_proxy = prox(m_proxy)",
    "self.name = name\nself.description = name\nprint(description)",
    "import pkg\n\nupdate = pkg.proc.update\nnew = pkg.proc.update\nprint(pkg.proc.new)",
    # the second one goes on with what the first one made
    "source = clean(source)\nrecords = split(source)\nprint(records)",
    """
    def records(source):
        return source

    def clean(source):
        source = opened(source)
        records = opened(source)
        return records
    """,
    "order = areas.argsort()\nparts = parts[order]\nareas = areas[order]",
    "area = a * b + a * a",
    # every corner has each name twice
    """
    def corners(x1, y1, x2, y2):
        p1 = turned(x1, y1)
        p2 = turned(x2, y1)
        p3 = turned(x2, y2)
        p4 = turned(x1, y2)
        return p1, p2, p3, p4
    """,
    """
    n1c1, n1c2 = 1, 2
    n1c1 = dot(mag1, rr1)
    n1c2 = dot(mag1, rr2)
    n2c1 = dot(mag2, rr1)
    n2c2 = dot(mag2, rr2)
    """,
    "new_left = l_left**right\nnew_right = l_right**right\nprint(left)",
    "count = np.zeros(n_count)\nfirst = np.zeros(n_count)\nprint(n_first)",
    # it is taken away from both
    "a = trig_start - int(s.start_time)\nb = trig_end - int(s.start_time)\nc = s.end_time",
    "first = (start - start0) / span\nlast = (end - start0) / span\nprint(end0)",
    # one shape for two arrays
    "x = make(shape=(n_x,), size=n_x)\ny = make(shape=(n_x,), size=n_y)",
    # the loop was left with break, and its variable is what was found
    """
    for column in columns:
        if column.fits:
            break
    for row in rows:
        row.put(column)
    """,
    # the name has got another value in between
    """
    for a in one:
        use(a)
    match other:
        case [a, b]:
            pass
    for c in two:
        use(a, c)
    """,
    "slope = math.atan(rise / run)",
    "a = math.atan(s / c) if c > 0 else math.atan(s / c) + math.pi",
    # units of the same thing, a text, a number of something and a length of time
    "t_ms = t0_ms + dt_ms",
    "stamp = year + '-' + month + '-' + day",
    "if start_minute <= minute_of_day < end_minute:\n    pass",
    "limit = two_days + one_hour",
    "late = time_seconds > u.hour",
    "stamp = year + day + hours + minutes",
    "z = np.sin(np.radians(lat_deg)) + np.sin(lat_deg * np.pi / 180) + np.sin(lat)",
    '''
    def either(angle):
        """:param angle: in degrees, or in radians if ``rad``"""
        return np.sin(angle)
    ''',
    '''
    def turned_first(lat):
        """:param lat: latitude in degrees"""
        lat = np.radians(lat)
        return np.sin(lat)
    ''',
    '''
    def heat(T, n):
        """
        :param T: temperature in degrees Celsius
        :param n: degrees of freedom
        """
        return np.sin(T) * np.cos(n)
    ''',
]


@pytest.mark.parametrize(("rule", "code", "asks"), ASKED)
def test_a_slip_is_asked_about(rule: str, code: str, asks: str) -> None:
    found = slips(code)
    assert [slip.rule for slip in found] == [rule]
    assert asks in found[0].why
    assert found[0].text


@pytest.mark.parametrize("code", FINE)
def test_nothing_is_asked_about_what_is_as_it_should_be(code: str) -> None:
    assert slips(code) == []


def test_every_rule_has_a_sample() -> None:
    assert {rule for rule, *_ in ASKED} | {"swapped"} == RULES.keys()


def test_the_function_and_the_line_are_named() -> None:
    found = slips("""
        class A:
            def b(self):
                def c():
                    return self.x - self.x
    """)
    assert [(slip.symbol, slip.line, slip.text) for slip in found] == [
        ("sample.A.b.c", 5, "self.x - self.x")
    ]


# --- calls ---------------------------------------------------------------------------------------

CALLED = """
def power(pitch, tsr, *, scale=1):
    return pitch * tsr * scale


class Rotor:
    def torque(self, pitch, tsr, scale=1):
        return scale * power(pitch, tsr)

    @staticmethod
    def thrust(pitch, tsr):
        return pitch

    @classmethod
    def of_another(cls, tsr, pitch, other):
        return cls.torque(tsr, pitch, other)  # the first one is self


class Wind:
    def __init__(self, speed, density):
        self.speed = speed


def span(start, end):
    return end - start


def similar(target, oper):
    return similar(oper, target) if oper is None else 1
"""

CALLS = """
from sample import Rotor, Wind, power, similar, span
import sample


class Taller(Rotor):
    def plot(self, tsr_, pitch_):
        return self.torque(tsr_, pitch_)  # asked


def one(tsr, pitch, rotor):
    a = power(tsr, pitch)  # asked
    b = sample.power(self.tsr, self.pitch, scale=2)  # asked
    c = Rotor.thrust(tsr, pitch)  # asked
    d = rotor.torque(tsr, pitch)  # asked
    return a, b, c, d


def two(density, speed, start, end, tsr, pitch, n):
    a = Wind(density, speed)  # asked
    b = span(end, start)
    c = -power(tsr, pitch)
    d = rotor.power(tsr, pitch)
    return a, b, c, d, power(tsr, n)


def both_ways(tsr, pitch):
    return power(pitch, tsr) + power(tsr, pitch)


def local(power, tsr, pitch):
    return power(tsr, pitch)
"""


def test_swapped_arguments(tmp_path: Path) -> None:
    (tmp_path / "sample.py").write_text(CALLED, encoding="utf-8")
    (tmp_path / "calls.py").write_text(CALLS, encoding="utf-8")
    sources = Sources.of(ProjectConfig(root=tmp_path))
    calls = Calls(sources.index, sources.functions)
    found = slips_in(ast.parse(CALLS), "calls.py", "calls", calls)
    asked = [k for k, line in enumerate(CALLS.splitlines(), 1) if line.endswith("# asked")]
    assert [(slip.rule, slip.line) for slip in found] == [("swapped", line) for line in asked]
    assert found[0].why == "pitch gets what is called tsr, and tsr what is called pitch"
    assert slips_in(ast.parse(CALLED), "sample.py", "sample", calls) == []


# --- words and units -----------------------------------------------------------------------------


def test_names_are_made_of_words() -> None:
    assert parts("n_col2") == ("n", "col", "2")
    assert parts("getHTTPResponse") == ("get", "HTTP", "Response")
    assert parts("größe_üst") == ("größe", "üst")


def test_two_pieces_of_code_side_by_side() -> None:
    one, two = (ast.parse(text, mode="eval").body for text in ("f(a.x, 1)", "f(b.x, 2)"))
    pairs = same_shape(one, two)
    assert pairs is not None
    assert [(a.text, b.text) for a, b in pairs] == [("f", "f"), ("a", "b"), ("x", "x"), ("1", "2")]
    assert same_shape(one, ast.parse("f(a.x)", mode="eval").body) is None
    assert [leaf.text for leaf in leaves(one)] == ["f", "a", "x", "1"]


@pytest.mark.parametrize(
    ("name", "unit"),
    [
        ("lat_deg", ("angle", "deg")),
        ("thetaRad", ("angle", "rad")),
        ("dt_ms", ("time", "ms")),
        ("minute", ("time", "min")),
        ("minute_of_day", ("time", "min")),
        ("n_days", ("time", "d")),
        ("lat", None),
        ("deg", None),
        ("one_hour", None),
        ("km_per_hour", None),
        ("deg_to_rad", None),
        ("degree2", None),
        ("", None),
    ],
)
def test_what_unit_a_name_says(name: str, unit: tuple[str, str] | None) -> None:
    assert unit_of(name) == unit


def test_what_unit_a_docstring_says() -> None:
    said = angles_in(
        """Three styles.

        Args:
            lat (float): Latitude in decimal degrees.
            phase (float, rad): what is left

        :param float tilt: slope [°]
        :param rate: turns in degrees per second

        Parameters
        ----------
        az, el : float
            Angles in radians.
        T : float
            In degrees Celsius.
        """
    )
    assert said == {
        "lat": DEGREES,
        "phase": RADIANS,
        "tilt": DEGREES,
        "az": RADIANS,
        "el": RADIANS,
    }
