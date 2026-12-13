"""The agent skill names only commands that exist (agents/skills/ykn/SKILL.md)."""

from __future__ import annotations

import argparse
import re
from pathlib import Path

from ykn.cli import build_parser

ROOT = Path(__file__).resolve().parents[2]
SKILL = ROOT / "agents" / "skills" / "ykn" / "SKILL.md"
NATIVE_CLI = ROOT / "native" / "python" / "ykn_workspace" / "cli.py"


def _commands(parser: argparse.ArgumentParser) -> dict[str, argparse.ArgumentParser]:
    for action in parser._actions:
        if isinstance(action, argparse._SubParsersAction):
            return dict(action.choices)
    return {}


def _native_ops() -> set[str]:
    text = NATIVE_CLI.read_text(encoding="utf-8")
    block = text[text.index("for name in [") : text.index("]:", text.index("for name in ["))]
    return set(re.findall(r'"([a-z-]+)"', block))


def _mentions() -> list[list[str]]:
    text = SKILL.read_text(encoding="utf-8")
    found = []
    for snippet in re.findall(r"`(ykn [^`]+)`", text):
        if "--help" in snippet.split():  # `ykn --help`, `ykn memory --help`
            continue
        words = []
        for word in snippet.split()[1:]:
            if not re.fullmatch(r"[a-z][a-z-]*", word):
                break
            words.append(word)
        found.append(words)
    return found


def test_the_skill_has_front_matter_with_name_and_description() -> None:
    head = SKILL.read_text(encoding="utf-8").split("---")[1]
    assert re.search(r"^name: ykn$", head, re.MULTILINE)
    assert re.search(r"^description: .{40,}", head, re.MULTILINE)


def test_every_command_in_the_skill_exists() -> None:
    top = _commands(build_parser())
    native = _native_ops()
    mentions = _mentions()
    assert len(mentions) >= 20
    for words in mentions:
        assert words, "a `ykn ...` mention without a command"
        if words[0] == "memory":
            assert len(words) > 1, words
            assert words[1] in native, words
            continue
        assert words[0] in top, words
        sub = _commands(top[words[0]])
        if sub and len(words) > 1:
            assert words[1] in sub, words


def test_the_skill_never_tells_the_agent_to_accept() -> None:
    text = SKILL.read_text(encoding="utf-8")
    for line in text.splitlines():
        if "--action accept" in line:
            assert "Do not run it" in line or "person" in line, line
