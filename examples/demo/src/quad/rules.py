"""Composite quadrature rules."""

from collections.abc import Callable

from ykn import scientific_method


@scientific_method(
    "quad.rules.trapezoid",
    operation="quad.integrate_1d",
    summary="composite trapezoid rule on [a, b] with n equal panels",
    inputs=[
        {"name": "f", "semantic": "quad.integrand", "shape": [], "unit": None},
        {"name": "a", "semantic": "quad.lower_bound", "shape": [], "unit": None},
        {"name": "b", "semantic": "quad.upper_bound", "shape": [], "unit": None},
        {"name": "n", "semantic": "quad.panels", "shape": [], "unit": None},
    ],
    outputs=[{"name": "integral", "semantic": "quad.integral", "shape": [], "unit": None}],
    conditions=[],
    capabilities={"deterministic": True, "pure": True},
    limitations=[
        "the error bound holds for f twice continuously differentiable on [a, b]",
        "the error bound needs a bound on |f''|",
    ],
    required_claims=[
        {
            "claim_id": "quad.rules.trapezoid#error_bound",
            "proposition": "|error| <= (b - a)^3 / (12 n^2) max |f''|",
            "requirement": {"kind": "code_test"},
        }
    ],
)
def trapezoid(f: Callable[[float], float], a: float, b: float, n: int) -> float:
    """Integrate ``f`` over ``[a, b]`` with ``n`` panels of width ``h``."""
    if n < 1:
        raise ValueError("n must be at least 1")
    h = (b - a) / n
    inner = sum(f(a + i * h) for i in range(1, n))
    return h * (0.5 * f(a) + inner + 0.5 * f(b))
