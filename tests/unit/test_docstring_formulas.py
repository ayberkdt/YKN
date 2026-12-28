"""Formulas as people write them, and where a docstring has them (ADR-0055)."""

from __future__ import annotations

import pytest

from ykn.reading.books import Formula, NotRead, in_plain, readings
from ykn.reading.prose import described_in, returned_by, written_in
from ykn.theory.notation import written


def read(text: str, known: str = "", *, latex: bool = False, prose: bool = False) -> list[Formula]:
    """Each equation of a text, in its usual reading."""
    names = known.split()
    found = readings(text, latex=latex, known=lambda name: name in names, prose=prose)
    return [own[0] for own in found]


def said(formula: Formula) -> str:
    case = " and ".join(f"{written(a)} {relation} {written(b)}" for a, relation, b in formula.case)
    return in_plain(formula.right) + (f" for {case}" if case else "")


@pytest.mark.parametrize(
    ("text", "known", "expected"),
    [
        (r"T = 2\pi\sqrt{\frac{a^3}{\mu}}", "a mu", "2*pi*sqrt(a^3/mu)"),
        (r"E = mc^2", "m c", "m*c^2"),
        (r"x = \frac12 a t^2", "a t", "1/2*a*t^2"),
        (r"x = a^\frac{t+1}{2} + 1", "a t", "a^((t + 1)/2) + 1"),
        (r"C_D = \frac{F_d}{A\cdot\frac{1}{2}\rho V^2}", "A V rho", "F_d/(A*(1/2)*rho*V^2)"),
        (r"A = -2\log_{10}\left[\frac{\epsilon/D}{3.7}\right]", "", "-2*log10(epsilon/D/3.7)"),
        (r"f = (1.56\ln Re - 3)^{-2}", "Re", "1/(1.56*log(Re) - 3)^2"),
        (r"\gamma = 1/\sqrt{1 - v^2/c^2}", "v c", "1/sqrt(1 - v^2/c^2)"),
        (r"q = {KH}_{vap} \rho_g^{0.5}", "K H_vap", "K*H_vap*rho_g^0.5"),
        (r"h = 0.5 Pr^{1/3}_L \mu^{0.14}", "", "0.5*Pr_L^(1/3)*mu^0.14"),
        (r"P^{sat} = \exp\left(A - \frac{B}{T}\right)", "A B T", "exp(A - B/T)"),
        (r"P = 10^{A - \frac{B}{T+C}}", "A B C T", "10^(A - B/(T + C))"),
        (r"y = \cosh^{-1}\left(x\right) + \sin^2\theta", "x", "acosh(x) + sin(theta)^2"),
        (r"F = -\frac{\rho}{2}|V|V C_D", "V", "-rho/2*abs(V)*V*C_D"),
        (r"\Delta P = \rho g \Delta h", "g", "rho*g*Delta_h"),
        (r"\dot{m} = \rho \bar{v} A", "A", "rho*v_bar*A"),
        (r"Nu = 0.02 \bar Pr^{0.4}", "", "0.02*Pr_bar^0.4"),
        (r"B = B^{(0)} + \omega B^{(1)} + H^0", "", "B_0 + omega*B_1 + H_0"),
        (r"x &= y & + z", "", "y + z"),
        (r"a = x\,\text{max}(b, c)", "x b c", "x*max(b, c)"),
        (r"T^* = T + \frac{V^2}{2C_p}", "T V Cp", "T + V^2/(2*C_p)"),
        (r"C = C_{\infty} + K_\infty", "", "C_inf + K_inf"),
        (r"K = \sqrt{\alpha - 20^\circ}", "alpha", "sqrt(alpha - 20)"),
        (r"\left(\frac{\partial P}{\partial V}\right)_T = -\frac{R T}{V^2}", "R T V", "-R*T/V^2"),
        (r"\Delta H^\circ = H^{\circ} - H_1", "", "H_0 - H_1"),
        (r"P = p e^{-x} + e^2", "p x e", "p*e^(-x) + e^2"),
        # a side that is not read is passed over, and nothing is taken for it
        (r"W = \int p dV = R T\int dV = R T\ln V", "R T V", "R*T*log(V)"),
        (r"W = \int p dV, z = 2 V", "p V", ""),
        (r"W = R T \int dV", "R T", ""),
        (r"x = \infty", "", ""),
    ],
)
def test_latex(text: str, known: str, expected: str) -> None:
    if not expected:
        with pytest.raises(NotRead):
            read(text, known, latex=True)
        return
    (formula,) = read(text, known, latex=True)
    assert said(formula) == expected


@pytest.mark.parametrize(
    ("text", "known", "expected"),
    [
        ("T = 2 pi sqrt(r^3 / mu)", "r mu", "2*pi*sqrt(r^3/mu)"),
        ("T = 2*pi*sqrt(a**3/mu)", "a mu", "2*pi*sqrt(a^3/mu)"),
        ("d = sqrt 2 arccosh(1 + x)", "x", "sqrt(2)*acosh(1 + x)"),
        ("E = 1/2 m v^2 + mgh", "m g h v", "1/2*m*v^2 + m*(g*h)"),
        ("Var = e^{-lambda} (1 - e^{-lambda})", "", "exp(-lambda)*(1 - exp(-lambda))"),
        ("e2 = 1 - e^2", "e", "1 - e^2"),
        ("p = Phi((x - mu)/sigma)", "x", "Phi((x - mu)/sigma)"),
        ("\u03c3 = \u221a(x\u00b2 + \u03bc\u00b2)", "", "sqrt(x^2 + mu^2)"),
        ("x\u0304 = \u00bd (a \u2212 b)", "", "1/2*(a - b)"),
        ("RPN = S x O x D", "", "S*O*D"),
        ("y = x**2", "x", "x^2"),
        ("E = m c^2 for v < 100", "m c", "m*c^2 for v < 100"),
        ("s = sum_(i=1)^n a_i", "a n", "sum_i(a_i)"),
        ("r = x[0] + y[i]", "", "x[0] + y[i]"),
        ("b = 10_000 x / 2", "x", "10000*x/2"),
        ("v = GM(2/r - 1/a)", "r a", "GM*(2/r - 1/a)"),
        ("b = beta log10(e)", "beta", "beta*log10(exp(1))"),
        ("K = exp(\u0394G/RT)", "", "exp(DeltaG/RT)"),
        ("T = 243.5 log(e/6.112)", "", "243.5*log(e/6.112)"),
        ("c = u.v / u.w", "u v", "u*v/u.w"),
        ("N = N\u2080 exp(-\u03bbt)", "", "N_0*exp(-lambda*t)"),
        ("p = \u03c1gh", "", "rho*(g*h)"),
        ("P V = nRT", "P V n R", "n*(R*T)"),
    ],
)
def test_plain_text(text: str, known: str, expected: str) -> None:
    (formula,) = read(text, known)
    assert said(formula) == expected


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        # letters that the code does not have, and no words around them
        ("Density of air: rho = P/(R T).", "P/(R*T)"),
        ("The speed is v = sqrt(2 E / m).", "sqrt(2*E/m)"),
        ("The power P = rho g Q H of a dam", "rho*g*Q*H"),
        ("Drag, F = 1/2 rho v^2 C_d A.", "1/2*rho*v^2*C_d*A"),
        ("The force F = m a where a is given", "m*a"),
        ("It is q = h (T_s - T_inf) A for a wall", "h*(T_s - T_inf)*A"),
        ("Then F1 = 2 PR / (P + R) of both", "2*PR/(P + R)"),
        ("with v^2 = 2 g h in the end", "2*g*h"),
        # a word, an article and a unit are none
        ("so r = b c is known", "b*c"),
        ("where C = 3 I think", "3"),
        ("the sum x = 2 a number of times", "2"),
        ("a length of L = 2 m between them", "2"),
        ("at p = 14.7 psi on the ground", "14.7"),
        ("while R = 287.05 J/(kg K) is a constant", "287.05"),
        ("where R = 8.314 J/(mol K) (the gas constant)", "8.314"),
        ("nu = 1.004e-06 m^2/s -- White, Fluid Mechanics", "1.004e-06"),
        ("(at a speed of v = 3 m/s)", "3"),
        ("so y = 2 m (v + w) follows", "2*m*(v + w)"),
        # nor is a remark in brackets a factor
        ("the period T = 2 pi sqrt(q^3/mu) (Kepler's third law)", "2*pi*sqrt(q^3/mu)"),
        ("P = C - S + K exp(-r T) (put-call parity)", "C - S + K*exp(-r*T)"),
        ("q = h (T_s - T_inf) A (in W/m^2)", "h*(T_s - T_inf)*A"),
        ("the work W = F (d - 1) of it", "F*(d - 1)"),
        # a word with a sign behind it belongs to the formula
        ("the sum F = m accel + drag of both", "m*accel + drag"),
        ("the rest F = m accel - 2 D of both", "m*accel - 2*D"),
        ("the force F = m g friction - see below", "m*g"),
    ],
)
def test_a_formula_between_words(text: str, expected: str) -> None:
    """The code has none of the letters."""
    (written,) = written_in(text)
    assert written.prose
    ((usual, *_),) = readings(written.text, latex=written.latex, prose=True)
    assert in_plain(usual.right) == expected


@pytest.mark.parametrize(
    ("text", "unclear"),
    [
        ("The force F = m a where a is the acceleration.", False),
        ("The force F = m a, with a in m/s^2.", False),
        ("The force F = m a for a body that slides.", True),
        ("The force F = m a, valid at low speed.", True),
        ("The sum x = 3 y times 2.", True),
        ("The force F = m a. For others see below.", False),
    ],
)
def test_words_that_say_when_a_formula_is_meant(text: str, unclear: bool) -> None:
    (written,) = written_in(text)
    ((usual, *_),) = readings(written.text, latex=written.latex, prose=True)
    assert usual.unclear is unclear


def test_e_and_p_are_quantities_unless_a_bracket_stands_behind_them() -> None:
    assert [said(own) for own in read("P = 2*E/t", "t")] == ["2*E/t"]
    for text in ("y = E[X]", "y = 1 - P(A)"):
        with pytest.raises(NotRead, match="is not read"):
            read(text)
    assert said(read("E = 2 k", "k")[0]) == "2*k"


@pytest.mark.parametrize(
    ("text", "latex", "reason"),
    [
        (r"F = \int_0^1 x dx", True, "an integral"),
        (r"y = \begin{bmatrix}1\end{bmatrix}", True, "a matrix"),
        (r"y = \frac{\partial f}{\partial x}", True, "a derivative"),
        (r"x \approx 3", True, "it is an approximation"),
        (r"x = 3 \approx y", True, "it is an approximation"),
        (r"x = 1 + \cdots", True, "three dots"),
        ("y = f(x)", False, r"f\(\.\.\.\) is not known"),
        ("x_k = F^-1(p_k)", False, "the inverse of F"),
        ("c += 0.11*b", False, "it changes a value"),
        ("k = 0..n", False, "it is a range"),
        ("h = log det Sigma", False, "det is not read"),
        ("y = x + ...", False, "three dots"),
        ("just words", False, "there is no equation in it"),
        ("y = (x + 1", False, "is missing"),
        ("y = " + "(" * 80 + "x" + ")" * 80, False, "nests more than"),
        ("y = " + "x + " * 2000 + "x", False, "at most 4000 characters"),
    ],
)
def test_what_is_no_formula_is_refused(text: str, latex: bool, reason: str) -> None:
    with pytest.raises(NotRead, match=reason):
        read(text, latex=latex)


def test_every_way_to_read_a_text_the_usual_one_first() -> None:
    def ways(text: str, known: str, *, latex: bool = False) -> list[str]:
        names = known.split()
        (own,) = readings(text, latex=latex, known=lambda name: name in names)
        assert [formula.usual for formula in own] == [True] + [False] * (len(own) - 1)
        return [in_plain(formula.right) for formula in own]

    assert ways("y = a/2b", "a b") == ["a/2*b", "a/(2*b)"]
    assert ways("L = 20 log(x)", "x") == ["20*log(x)", "20*log10(x)"]
    assert ways("x = m ± s", "m s") == ["m + s", "m - s"]
    assert ways("m = sum(x)/n", "x n") == ["sum(x)/n", "sum(x/n)"]
    assert ways("q = e^x", "x") == ["exp(x)", "e^x"]
    # the letters of a word are taken apart only if the code has them
    assert ways("E = mgh", "m g h") == ["m*(g*h)"]
    assert ways("E = mgh", "mgh") == ["mgh"]
    assert ways(r"P = zRT", "", latex=True) == ["zRT", "z*(R*T)"]


def test_the_cases_of_a_formula() -> None:
    brace = r"""C = \begin{cases} \frac{24}{Re}, & Re < 0.2 \\
        0.44 & \text{if } Re \ge 1000 \\ 1 & \text{in winter} \end{cases}"""
    one, two, three = read(brace, "Re", latex=True)
    assert [said(one), said(two)] == ["24/Re for Re < 0.2", "0.44 for Re >= 1000"]
    assert (one.unclear, two.unclear, three.unclear) == (False, False, True)
    first, last = read(
        r"y = \begin{cases} x & x > a \\ 0 & \text{otherwise} \end{cases}", latex=True
    )
    assert [said(first), said(last)] == ["x for x > a", "0 for x <= a"]
    assert [said(f) for f in read("x = a if a > 0 else b")] == ["a for a > 0", "b for a <= 0"]
    (low,) = read(r"V = \frac{h}{3},\; 0 \le h < a", "h a", latex=True)
    assert said(low) == "h/3 for 0 <= h and h < a"


def test_several_equations_in_one_text() -> None:
    found = read("v = v0 + a*t, x = x0 + v*t", "v0 a t x0 v")
    assert [(f.name, said(f)) for f in found] == [("v", "v0 + a*t"), ("x", "x0 + v*t")]
    chain = read(r"Nu = \frac{h D}{k} = 0.3 Re", "D k Re", latex=True)
    # it says something of h as well
    assert [(f.name, f.left and written(f.left), said(f)) for f in chain] == [
        ("Nu", "Nu", "h*D/k"),
        ("Nu", "Nu", "0.3*Re"),
        ("Nu", "h*D/k", "0.3*Re"),
    ]


def test_a_function_on_the_left_is_only_a_name() -> None:
    (own,) = read("q(d) = d^2", "d")
    assert (own.left, own.name) == (None, "q(d)")
    (own,) = read(r"H(T) - H^{0} = A T", "A T", latex=True)
    assert (own.left, own.name) == (None, "H(T) - H^{0}")
    (own,) = read("s(T) = 2*T", "s T")  # the code has an s
    assert own.left is not None
    assert written(own.left) == "s"


@pytest.mark.parametrize(
    ("text", "name"),
    [
        (r"\frac{\partial^2 P}{\partial T^2} = 2 x", "d2P_dT2"),
        (r"\frac{dT}{dz} = 2 x", "dT_dz"),
        (r"\frac{d \ln P}{d T} = 2 x", "dlnP_dT"),
        (r"\left(\frac{\partial P}{\partial V}\right)_T = 2 x", ""),
    ],
)
def test_a_derivative_has_the_name_that_programs_have_for_it(text: str, name: str) -> None:
    (own,) = read(text, "x", latex=True)
    assert own.left is None
    assert own.name == name or not name


def test_e_is_the_number_or_what_the_code_calls_so() -> None:
    (own,) = readings("P = p e^{-x}", latex=True, known=lambda name: name in ("p", "x", "e"))
    assert [in_plain(formula.right) for formula in own] == ["p*e^(-x)", "p*exp(-x)"]
    (own,) = readings("b = a (1 - e^2)", latex=True, known=lambda name: name in ("a", "e"))
    assert [in_plain(formula.right) for formula in own] == ["a*(1 - e^2)"]


DOCSTRING = r"""Return the period, ``T = 2 pi sqrt(a^3/mu)``, of an ellipse.

    .. math::
        n = \frac{2\pi}{T}

        v = \sqrt{\frac{\mu}{a}}

    The mean anomaly is M = n t where t is the time. Here :math:`b = a\sqrt{1 - e^2}`, and
    with $c = a e$ also::

        p = a*(1 - e**2)    # the parameter
        if e < 1:
            q = a*(1 - e)

    Parameters
    ----------
    a : float
        Semimajor axis :math:`a_0` [km]
    ecc : float, optional
        Eccentricity $e$
    nu : float
        Angle between `x` and `y`

    Returns
    -------
    T, v : float
        Period and speed
    M
        Mean anomaly

    Examples
    --------
    >>> x = period(1.0)
    y = 3
    """


def test_where_a_docstring_has_formulas() -> None:
    found = written_in(DOCSTRING)
    places = [(own.text.split(" =")[0], own.latex, own.line) for own in found]
    assert sorted(places, key=lambda own: own[2]) == places
    assert sorted(places, key=lambda own: (own[2], own[0])) == [
        ("T", False, 0),
        ("n", True, 3),
        ("v", True, 5),
        ("M", False, 7),
        ("b", True, 7),
        ("c", True, 8),
        ("p", False, 10),
        ("q", False, 12),
    ]
    by = {own.text[0]: own for own in found}
    assert by["p"].text == "p = a * (1 - e ** 2)"
    assert by["q"].text == "q = a * (1 - e) for e < 1"
    # "The mean anomaly is" does not say that it is returned; what stands by itself says nothing
    assert (by["T"].beside, by["M"].beside, by["n"].beside) == (False, True, None)
    beside = [written_in(text)[0].beside for text in (
        "F = m a, in newtons.",
        "Newton's second law: F = m a.",
        "The force on a body is F = m a.",
        "The force.\n\nF = m a",
        "The force.\n\nIts law:\n    F = m a",
        "The force.\n\nThe other one is F = m a.",
    )]  # fmt: skip
    assert beside == [None, None, False, None, None, True]
    assert returned_by(DOCSTRING) == ["T", "v", "M"]
    assert described_in(DOCSTRING) == {"a_0": "a", "e": "ecc"}


CODE = """
.. code-block:: python

    first = 1/x
    if a < 1:
        K = 2*a
    elif a <= b and x > 0:
        K = 3*a
    else:
        K = 4*a
    for i in range(3):
        K = K/2
    if name == 'one':
        K = a
    if not (a < 1 or x < 2):
        K = 5*a
"""


def test_the_names_of_what_is_returned() -> None:
    google = """What it does.

    Returns:
        beta: The most likely one.
        T (float): A period.
        float: A number.
        Tensor: Some numbers.

    beta: is none of them here.
    """
    assert returned_by(google) == ["beta", "T"]
    assert returned_by("Returns:\n    The product of both: a number.\n") == []
    assert returned_by("Returns the product: y = a b.") == []


def test_a_formula_that_goes_on_in_the_next_line() -> None:
    text = """The moment.

    N = m a + d r
        - k (r - s)

    It has a list:

    F = m a
    - and other things
    """
    first, second = written_in(text)
    assert first.text == "N = m a + d r - k (r - s)"
    assert second.text == "F = m a"


def test_code_with_conditions() -> None:
    """Each assignment has the case for which it is made, or it says that nobody knows it."""
    assert [(own.text, own.line, own.under) for own in written_in(CODE)] == [
        ("first = 1 / x", 3, False),
        ("K = 2 * a for a < 1", 5, False),
        ("K = 3 * a for a >= 1 and a <= b and x > 0", 7, False),
        ("K = 4 * a", 9, True),
        ("K = K / 2", 11, True),
        ("K = a", 13, True),
        ("K = 5 * a for a >= 1 and x >= 2", 15, False),
    ]


def test_what_an_argument_is_called() -> None:
    google = """Return the rate.

    Args:
        sigma_rate: Standard deviation of ``X'``. With a density ``S`` it is a root.
        threshold (float): Barrier level ``b`` (finite), as the
            standard has it.
        slope: Barrier slope ``b'``.
        n: Number of draws, ``N``.
        size: Number of them, ``N``.

    Returns:
        The rate ``r``.
    """
    # two arguments are called N, so nobody knows
    assert described_in(google) == {"b": "threshold", "b_prime": "slope"}
    assert described_in(":param rho: the density $\\rho_f$\n:param float x: position") == {
        "rho_f": "rho"
    }
    assert described_in("No arguments.") == {}


@pytest.mark.parametrize(
    ("text", "parts"),
    [
        (r"y = a x", [""]),
        (r"Nu = h D/k = 0.3 Re", ["Nu = h D/k", "Nu = 0.3 Re", "h D/k = 0.3 Re"]),
        (r"f = \frac{A}{B} = 3 A,\; B > 2", [r"f = \frac{A}{B}, B > 2", "f = 3 A, B > 2"]),
    ],
)
def test_each_two_sides_of_a_chain_are_shown_by_themselves(text: str, parts: list[str]) -> None:
    found = [own[0].part for own in readings(text, latex=True, known=lambda name: True)]
    assert found[: len(parts)] == parts
    assert all(own[0].text.startswith(text[:9]) for own in readings(text, latex=True))
