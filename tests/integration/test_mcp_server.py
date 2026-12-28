"""``ykn mcp``: what an agent asks and what it hears (ADR-0053)."""

from __future__ import annotations

import io
import json
import os
import shutil
import subprocess
import sys
import threading
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import pytest

from ykn.cli import main
from ykn.commands.servers import ask
from ykn.servers import mcp
from ykn.servers.mcp import CURRENT, EARLIER, Answer, Server, Tool, serve
from ykn.servers.rpc import Lines
from ykn.servers.tools import INSTRUCTIONS, tools

EXAMPLE = Path(__file__).parents[2] / "examples" / "orbits"
VERSION = "io.modelcontextprotocol/protocolVersion"
INFO = "io.modelcontextprotocol/serverInfo"
MODERN = {VERSION: CURRENT, "io.modelcontextprotocol/clientCapabilities": {}}

Ask = Callable[..., dict[str, Any]]


@pytest.fixture(scope="module")
def project(tmp_path_factory: pytest.TempPathFactory) -> Iterator[Path]:
    """The example project with the records of one run."""
    root = tmp_path_factory.mktemp("agent") / "orbits"
    shutil.copytree(EXAMPLE, root, ignore=shutil.ignore_patterns(".science", "__pycache__"))
    here = Path.cwd()
    before = os.environ.get("PYTHONPATH")
    os.environ["PYTHONPATH"] = str(Path(__file__).parents[2] / "src")
    os.chdir(root)
    try:
        assert main(["test", "--json"]) == 0
        yield root
    finally:
        os.chdir(here)
        os.environ.pop("PYTHONPATH")
        if before is not None:
            os.environ["PYTHONPATH"] = before


@pytest.fixture
def server(project: Path) -> Server:
    return Server(tools(project), ask, version="1", instructions=INSTRUCTIONS)


def _request(method: str, params: dict[str, Any] | None = None, asked: Any = 1) -> dict[str, Any]:
    body = {} if params is None else {"params": params}
    return {"jsonrpc": "2.0", "id": asked, "method": method, **body}


@pytest.fixture
def call(server: Server) -> Ask:
    def answer(name: str, /, **arguments: Any) -> dict[str, Any]:
        said = server.answer(_request("tools/call", {"name": name, "arguments": arguments}))
        result: dict[str, Any] = said["result"]
        return result

    return answer


def _text(result: dict[str, Any]) -> str:
    (content,) = result["content"]
    assert content["type"] == "text"
    return str(content["text"])


# --- the protocol --------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("asked", "gets"), [*zip(EARLIER, EARLIER, strict=True), ("1999", EARLIER[0])]
)
def test_the_older_revisions_begin_with_a_handshake(server: Server, asked: str, gets: str) -> None:
    params = {"protocolVersion": asked, "capabilities": {}, "clientInfo": {"name": "x"}}
    result = server.answer(_request("initialize", params))["result"]
    assert result["protocolVersion"] == gets
    assert result["capabilities"] == {"tools": {}}
    assert result["serverInfo"]["name"] == "ykn"
    assert "never states more than the records show" in result["instructions"]
    assert server.answer({"jsonrpc": "2.0", "method": "notifications/initialized"}) is None
    listed = server.answer(_request("tools/list"))["result"]
    assert set(listed) == {"tools"}  # nothing that a later revision has


def test_the_newest_revision_agrees_on_nothing_before(server: Server) -> None:
    found = server.answer(_request("server/discover", {"_meta": MODERN}))["result"]
    assert found["supportedVersions"] == [CURRENT, *EARLIER]
    listed = server.answer(_request("tools/list", {"_meta": MODERN}))["result"]
    called = {"name": "why", "arguments": {"name": "orbits.kepler.period"}, "_meta": MODERN}
    said = server.answer(_request("tools/call", called))["result"]
    for result in (found, listed, said):
        assert result["resultType"] == "complete"
        assert result["_meta"][INFO]["name"] == "ykn"
    assert listed["cacheScope"] == "private"
    assert "ttlMs" not in said


def test_a_revision_that_is_not_known(server: Server) -> None:
    params = {"_meta": {**MODERN, VERSION: "2031-01-01"}}
    error = server.answer(_request("tools/list", params))["error"]
    assert error["code"] == -32022
    assert error["data"] == {"supported": [CURRENT], "requested": "2031-01-01"}


@pytest.mark.parametrize(
    ("message", "code"),
    [
        (3, -32600),
        ([], -32600),
        ({"id": 1}, -32600),
        ({"id": 1, "method": 3}, -32600),
        ({"id": None, "method": "ping"}, -32600),
        ({"id": 1.5, "method": "ping"}, -32600),
        (_request("ping", 3), -32602),  # type: ignore[arg-type]
        (_request("prompts/list"), -32601),
        (_request("tools/call", {"name": "rm"}), -32602),
        (_request("tools/call", {"name": "why", "arguments": []}), -32602),
    ],
)
def test_what_is_no_request_gets_an_error(server: Server, message: Any, code: int) -> None:
    assert server.answer(message)["error"]["code"] == code


def test_several_requests_at_once(server: Server) -> None:
    several = [_request("ping", asked=1), {"method": "notifications/x"}, _request("ping", asked=2)]
    assert [answer["id"] for answer in server.answer(several)] == [1, 2]
    assert server.answer([{"method": "notifications/x"}]) is None
    assert server.answer({"jsonrpc": "2.0", "id": 9, "result": {}}) is None


def _talk(server: Server, *lines: Any) -> list[dict[str, Any]]:
    data = b"".join(
        line if isinstance(line, bytes) else json.dumps(line).encode() + b"\n" for line in lines
    )
    out = io.BytesIO()
    serve(Lines(io.BytesIO(data), out), server)
    return [json.loads(line) for line in out.getvalue().splitlines()]


def _slow(started: threading.Event, go_on: threading.Event, seen: list[str]) -> Server:
    def answer(argv: list[str]) -> Answer:
        seen.append(argv[0])
        started.set()
        assert go_on.wait(10)
        return Answer(["done"], 0)

    name = {"type": "string", "description": "a name"}
    tool = Tool("work", "Work", "Works.", {"name": name}, (), lambda given: [given["name"]])
    return Server([tool], answer, version="1", instructions="")


def test_a_ping_is_answered_while_a_tool_works() -> None:
    started, go_on = threading.Event(), threading.Event()
    seen: list[str] = []
    server = _slow(started, go_on, seen)
    reading, writing = os.pipe()
    out = io.BytesIO()
    with os.fdopen(reading, "rb") as incoming, os.fdopen(writing, "wb", buffering=0) as agent:
        serving = threading.Thread(target=serve, args=(Lines(incoming, out), server))
        serving.start()

        def say(message: dict[str, Any]) -> None:
            agent.write(json.dumps(message).encode() + b"\n")

        for k, name in enumerate(("first", "second", "third"), start=1):
            say(_request("tools/call", {"name": "work", "arguments": {"name": name}}, k))
        assert started.wait(10)
        say(_request("ping", asked="now"))
        # the second one is withdrawn before anybody worked on it; the first one is too late
        for k in (1, 2):
            say({"method": "notifications/cancelled", "params": {"requestId": k}})
        say(_request("ping", asked="then"))
        for _ in range(1000):
            if out.getvalue().count(b"\n") >= 2:
                break
            threading.Event().wait(0.01)
        assert [json.loads(line)["id"] for line in out.getvalue().splitlines()] == ["now", "then"]
        go_on.set()
        agent.close()
        serving.join(10)
    ids = [json.loads(line)["id"] for line in out.getvalue().splitlines()]
    assert ids == ["now", "then", 1, 3]
    assert seen == ["first", "third"]


def test_a_failure_inside_is_an_answer(capsys: pytest.CaptureFixture[str]) -> None:
    def fail(argv: list[str]) -> Answer:
        raise RuntimeError("a secret path")

    tool = Tool("work", "Work", "Works.", {}, (), lambda _: ["x"])
    server = Server([tool], fail, version="1", instructions="")
    (answer,) = _talk(server, _request("tools/call", {"name": "work"}))
    assert answer["error"] == {"code": -32603, "message": "ykn mcp failed; see its log"}
    assert "a secret path" in capsys.readouterr().err


def test_an_answer_that_nobody_would_read_is_cut(monkeypatch: pytest.MonkeyPatch) -> None:
    lines = [f"line {k}" for k in range(20_000)]
    tool = Tool("work", "Work", "Works.", {}, (), lambda _: ["x"])
    server = Server([tool], lambda _: Answer(lines, 1), version="1", instructions="")
    text = _text(server.answer(_request("tools/call", {"name": "work"}))["result"])
    assert len(text) <= mcp.MOST_TEXT
    assert text.startswith("$ ykn x\nline 0\n")
    assert text.endswith("line 19999\nexit code 1")
    left = int(text.partition("\n... ")[2].partition(" lines are left out")[0])
    kept = [line for line in text.split("\n") if line.startswith("line ")]
    assert left + len(kept) == 20_000


# --- the tools -----------------------------------------------------------------------------------


def test_every_tool_says_what_it_takes_and_that_it_only_reads(server: Server) -> None:
    listed = server.answer(_request("tools/list"))["result"]["tools"]
    assert [tool["name"] for tool in listed] == list(server.tools)
    for tool in listed:
        assert tool["annotations"]["readOnlyHint"] is True
        assert tool["annotations"]["openWorldHint"] is False
        schema = tool["inputSchema"]
        assert schema["additionalProperties"] is False
        assert set(schema["required"]) <= set(schema["properties"])
        assert all(p["description"] for p in schema["properties"].values())


CALLS: list[tuple[str, dict[str, Any], str, int]] = [
    ("what_is_shown", {}, "Shown (2)", 0),
    ("may_i_say", {"claim": "orbits.kepler.period#main"}, "established", 0),
    (
        "may_i_say",
        {"claim": "orbits.kepler.period#main", "at": {"a": "4", "mu": "1"}},
        "established",
        0,
    ),
    ("may_i_say", {"claim": "orbits.kepler.position#main"}, "not established", 1),
    ("read_function", {"function": "period"}, "period = 2*pi*sqrt(a^3/mu)", 0),
    (
        "read_function",
        {"function": "period", "formula": "2*pi*sqrt(a^2/mu)", "where": ["a > 0", "mu > 0"]},
        "not the same as 2*pi*sqrt(a^2/mu)",
        1,
    ),
    (
        "read_function",
        {"function": "position", "formula": "a*(cos(angle) - e)", "part": "[0]"},
        "the same as a*(cos(angle) - e), by exact algebra",
        0,
    ),
    (
        "read_function",
        {"function": "period", "ranges": {"a": "6500..42000", "mu": "398600.4418"}},
        "never farther from the formula than",
        0,
    ),
    (
        "read_function",
        {"function": "mean_motion", "keep": ["period"], "with": {"mu": "1"}},
        "mean_motion = 2*pi/period(a, 1)",
        0,
    ),
    ("read_function", {"function": "period", "free": ["mu"]}, "period = 2*pi*sqrt(a^3/mu)", 0),
    ("read_function", {"function": "period", "in_part": True}, "period = 2*pi*sqrt(a^3/mu)", 0),
    ("check_docstrings", {}, "3  what the code computes", 0),
    ("check_docstrings", {"names": ["speed"]}, "r is distance", 0),
    ("check_docstrings", {"names": ["period"]}, "has no formula in its docstring", 3),
    ("find_slips", {}, "contradicts itself in a way that is looked for", 0),
    ("find_slips", {"names": ["speed"]}, "no place in orbits.ground.speed contradicts", 0),
    ("why", {"name": "orbits.ground.speed"}, "third_law", 0),
    ("impact", {"name": "kepler:closed", "also": ["kepler:along"]}, "kepler:radius", 0),
    ("graph", {}, "What rests on what", 0),
    ("graph", {"about": "speed"}, "speed", 0),
    ("find_code", {"words": "orbital period"}, "orbits.kepler.period", 0),
    ("check_theory", {"file": "theories/kepler.theory.toml"}, "follows: radius", 0),
    (
        "check_theory",
        {"file": "theories/kepler.theory.toml", "result": "radius"},
        "needed: along (law)",
        0,
    ),
    ("check_code_against_theory", {}, "follows: code.period", 3),
    (
        "draft_claim",
        {
            "function": "mean_motion",
            "says": "n = sqrt(mu/a^3)",
            "values": {"a": "6500..42000"},
            "within": "1e-14",
            "name": "every_orbit",
        },
        "would write tests/test_mean_motion_every_orbit_claim.py",
        0,
    ),
]


def _files(root: Path) -> dict[str, bytes]:
    return {str(p.relative_to(root)): p.read_bytes() for p in root.rglob("*") if p.is_file()}


def test_the_tools_answer_and_write_nothing(project: Path, call: Ask) -> None:
    before = _files(project)
    for name, given, says, code in CALLS:
        result = call(name, **given)
        text = _text(result)
        assert result["isError"] is False, text
        assert text.startswith("$ ykn "), text
        assert says in text, text
        assert text.endswith(f"\nexit code {code}"), text
    assert _files(project) == before
    assert {name for name, *_ in CALLS} == {tool.name for tool in tools(project)}


@pytest.mark.parametrize(
    ("name", "given", "says"),
    [
        ("why", {}, "why needs name: a name, such as"),
        ("why", {"name": 3}, "name has to be a text"),
        ("why", {"nme": "x"}, "why takes name, not 'nme'"),
        ("why", {"name": "a\0b"}, "name has to be a text"),
        ("what_is_shown", {"all": True}, "what_is_shown takes nothing, not 'all'"),
        ("impact", {"name": "x", "also": "y"}, "also has to be a list of texts"),
        ("may_i_say", {"claim": "x", "at": {"a": 1}}, "at has to be a table of texts"),
        ("read_function", {"function": "period", "in_part": "yes"}, "in_part has to be true or fa"),
        (
            "read_function",
            {"function": "period", "in_part": True, "formula": "a"},
            "--is needs all of a function, not a part of it",
        ),
        ("why", {"name": "speed"}, "name one in full"),
        ("why", {"name": "--store=/etc"}, "nothing in the project is called '--store=/etc'"),
        ("read_function", {"function": "--json"}, "no function '--json'"),
        (
            "read_function",
            {"function": "period", "lengths": {"a": "3"}},
            "math.sqrt takes numbers, and this is an array: Python raises an error here",
        ),
        ("find_code", {"words": "--config=/etc/passwd"}, "no match for config etc passwd"),
        ("graph", {"about": "nothing_like_it"}, "nothing_like_it"),
        ("check_theory", {"file": "../other.theory.toml"}, "is no file of this project"),
        ("check_theory", {"file": "/etc/passwd"}, "/etc/passwd is no file of this project"),
        ("check_theory", {"file": "theories"}, "theories is no file of this project"),
    ],
)
def test_a_mistake_is_told_to_the_agent(
    call: Ask, name: str, given: dict[str, Any], says: str
) -> None:
    result = call(name, **given)
    assert says in _text(result)
    assert result["isError"] is (name != "find_code")


def test_the_guide_shows_what_an_agent_hears(call: Ask) -> None:
    guide = (Path(__file__).parents[2] / "adoption" / "04_connections.md").read_text("utf-8")
    shown = _text(call("may_i_say", claim="orbits.kepler.period#main"))
    assert f"```text\n{shown}\n```" in guide
    settings = json.loads(guide.partition("```json\n")[2].partition("```")[0])
    assert settings["mcpServers"]["ykn"] == {"type": "stdio", "command": "ykn", "args": ["mcp"]}


def test_as_a_process(project: Path) -> None:
    """Nothing but messages goes to standard output, and the end of the input ends the server."""
    said = [
        _request("initialize", {"protocolVersion": EARLIER[0]}, "a"),
        {"jsonrpc": "2.0", "method": "notifications/initialized"},
        _request("tools/call", {"name": "graph", "arguments": {}}, "b"),
        _request("tools/call", {"name": "find_code", "arguments": {"words": "period"}}, "c"),
    ]
    lines = "".join(json.dumps(message) + "\n" for message in said) + "no json\n"
    done = subprocess.run(
        [sys.executable, "-m", "ykn", "mcp", "--project", str(project)],
        input=lines.encode(),
        capture_output=True,
        timeout=120,
        check=False,
    )
    assert done.returncode == 0, done.stderr.decode()
    answers = [json.loads(line) for line in done.stdout.splitlines()]
    assert sorted(str(answer["id"]) for answer in answers) == ["None", "a", "b", "c"]


def test_a_project_that_cannot_be_read(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    (tmp_path / "pyproject.toml").write_text("[tool.ykn]\nroots = 3\n", encoding="utf-8")
    assert main(["mcp"]) == 2
    assert "ykn mcp: error:" in capsys.readouterr().err
