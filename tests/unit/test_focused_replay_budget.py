"""The old focused replay calls each arm's context script with the arguments it takes.

External review, 13 Dec 2026: after 98a3b7f made the budget a required argument of
focused_context.py, focused_replay.py still called it with four and exited 1.
"""

from __future__ import annotations

import ast
import sys
from pathlib import Path

BENCH = Path(__file__).resolve().parents[2] / "benchmarks"
sys.path.insert(0, str(BENCH))

import focused_replay  # noqa: E402


def _arity(script: Path) -> int:
    """Positional ``sys.argv`` items the script's ``__main__`` block reads."""
    tree = ast.parse(script.read_text(encoding="utf-8"))
    indices = [
        n.slice.value
        for n in ast.walk(tree)
        if isinstance(n, ast.Subscript)
        and isinstance(n.value, ast.Attribute)
        and n.value.attr == "argv"
        and isinstance(n.slice, ast.Constant)
    ]
    if indices:
        return max(indices)
    # ``a, b, c, d = sys.argv[1:]``
    for node in ast.walk(tree):
        if isinstance(node, ast.Assign) and isinstance(node.value, ast.Subscript):
            value = node.value
            if isinstance(value.value, ast.Attribute) and value.value.attr == "argv":
                target = node.targets[0]
                assert isinstance(target, ast.Tuple)
                return len(target.elts)
    raise AssertionError(f"{script.name} reads no sys.argv")


def test_each_arm_gets_the_arguments_its_context_script_reads() -> None:
    row = ("01", "op.name", "conditions", "question?")
    for index, script in enumerate(focused_replay.CONTEXTS):
        command = focused_replay.context_command(index, Path("snap"), row)
        assert Path(command[0]) == script
        assert len(command) - 1 == _arity(script)


def test_the_focused_arm_gets_the_budget_the_study_ran_with() -> None:
    row = ("01", "op.name", "conditions", "question?")
    focused = focused_replay.context_command(focused_replay.ARMS.index("focused"), Path("s"), row)
    assert focused[-1] == "3200"
    previous = focused_replay.context_command(focused_replay.ARMS.index("previous"), Path("s"), row)
    assert "3200" not in previous
