"""What an editor shows of a name in a theory."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from typing import Any, cast

import pytest

from ykn.servers.view import View, about_theory

EXAMPLES = Path(__file__).resolve().parents[2] / "examples" / "theories"


@pytest.mark.parametrize(
    ("theory", "word", "said"),
    [
        ("satellite", "mu", "**mu**: gravitational parameter of the planet\n\n"
         "in km^3/s^2, positive, constant"),
        ("satellite", "h", "**h**: angular momentum of each kilogram\n\n"
         "in km^2/s, a vector with 3 components, varies"),
        ("satellite", "h.z", "**h.z**: angular momentum of each kilogram, along z\n\n"
         "in km^2/s, varies"),
        ("satellite", "plane", "**plane**: `h' = 0`"),
        ("maxwell", "E", "**E**: electric field\n\n"
         "in V/m, a vector with 3 components, depends on the place, varies"),
        ("maxwell", "E.x_y", "**E.x_y**: `d(E.x, y)`, how E.x changes with the place\n\n"
         "**E.x**: electric field, along x\n\nin V/m, depends on the place, varies"),
        ("maxwell", "gauss", "**gauss** (law): `div(E) = rho/eps`\n\n"
         "electric fields begin and end at charges"),
        ("maxwell", "curl", None),
        ("solitary_wave", "u_xxx", "**u_xxx**: `d(u, x, x, x)`, how u changes with the place\n\n"
         "**u**: height of the water above its level at rest\n\ndepends on the place, varies"),
        ("solitary_wave", "x", "**x**: place along the channel\n\na place"),
        ("solitary_wave", "t", "**t**: time\n\ntime"),
    ],
)  # fmt: skip
def test_what_a_name_means(theory: str, word: str, said: str | None) -> None:
    path = EXAMPLES / f"{theory}.theory.toml"
    view = cast(View, SimpleNamespace(checked={}))
    text: Any = path.read_text(encoding="utf-8")
    assert about_theory(view, path.name, text, 'says = "..."', word) == said
