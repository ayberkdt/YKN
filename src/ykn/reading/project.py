"""The functions of a project, ready to be read by the name that a person gives."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, replace

from ykn._core.config import ProjectConfig
from ykn._core.text import alike
from ykn.catalog.build import Inputs, collect_inputs, guess_roots
from ykn.catalog.calls import CallIndex
from ykn.catalog.signatures import Function, functions, matching

__all__ = ["Sources"]


@dataclass(frozen=True, slots=True)
class Sources:
    """The source files of a project; a project without settings has its roots guessed."""

    config: ProjectConfig
    index: CallIndex
    functions: tuple[Function, ...]

    @classmethod
    def of(cls, config: ProjectConfig, inputs: Inputs | None = None) -> Sources:
        """``inputs``: what :func:`~ykn.catalog.build.collect_inputs` found, when it ran before."""
        config = config if config.roots else replace(config, roots=(*guess_roots(config.root),))
        inputs = inputs or collect_inputs(config)
        index = CallIndex(inputs.sources, decorator_modules=inputs.settings["decorator_modules"])
        return cls(config, index, tuple(functions(inputs.sources)))

    def find(self, text: str) -> str:
        """The function that ``text`` means; :class:`LookupError` names what it could mean.

        An import name also finds a function that is not public.
        """
        found = matching(self.functions, text)
        if len(found) == 1:
            return found[0].symbol
        definition = self.index.definition(text)
        if definition is not None and definition.kind in ("function", "method"):
            return definition.symbol
        if found:
            raise LookupError(f"{text!r} can mean {len(found)} functions: {_few(found)}; name one")
        near = alike(text.replace(":", "."), [f.symbol for f in self.functions])
        hint = f"; did you mean {' or '.join(near)}?" if near else ""
        roots = ", ".join(self.config.roots)
        raise LookupError(f"no function {text!r} in {roots}{hint}")


def _few(found: Sequence[Function], most: int = 8) -> str:
    said = ", ".join(f.symbol for f in found[:most])
    return said + (f" and {len(found) - most} more" if len(found) > most else "")
