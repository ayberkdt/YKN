"""The two servers with the clients that others wrote for these protocols (ADR-0053).

``mcp`` is the library of the protocol's authors; its client speaks both the revision without a
handshake and an older one. ``pygls`` is a language server library whose client side is used here.
Neither is a dependency of ykn: without them the tests are skipped, and CI installs them in one
job that refuses a skipped comparison.
"""

from __future__ import annotations

import asyncio
import os
import shutil
import sys
from pathlib import Path
from typing import Any

import pytest

from ykn.servers.mcp import CURRENT, EARLIER

pytestmark = pytest.mark.usefixtures("child_finds_ykn")
EXAMPLE = Path(__file__).parents[2] / "examples" / "orbits"


@pytest.fixture
def project(tmp_path: Path) -> Path:
    root = tmp_path / "orbits"
    shutil.copytree(EXAMPLE, root, ignore=shutil.ignore_patterns(".science", "__pycache__"))
    (root / "theories" / "kepler.theory.toml").unlink()  # its proofs are tested elsewhere
    return root


@pytest.mark.parametrize("handshake", [True, False])
def test_an_agent_with_the_official_library(project: Path, handshake: bool) -> None:
    pytest.importorskip("mcp")
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.client import Client
    from mcp.client.stdio import stdio_client

    asked = StdioServerParameters(
        command=sys.executable,
        args=["-m", "ykn", "mcp", "--project", str(project)],
        env=dict(os.environ),
    )

    async def ask(session: Any) -> None:
        listed = await session.list_tools()
        assert {"what_is_shown", "read_function", "may_i_say"} <= {t.name for t in listed.tools}
        given = {"function": "period", "formula": "2*pi*sqrt(a^2/mu)"}
        said = await session.call_tool("read_function", given)
        assert said.is_error is False
        assert "not the same as 2*pi*sqrt(a^2/mu)" in said.content[0].text
        wrong = await session.call_tool("read_function", {"function": 3})
        assert wrong.is_error is True
        assert wrong.content[0].text == "function has to be a text"
        said = await session.call_tool("may_i_say", {"claim": "orbits.kepler.period#main"})
        assert "not established" in said.content[0].text  # nothing is recorded in this copy

    async def with_handshake() -> None:
        async with stdio_client(asked) as pipes, ClientSession(*pipes) as session:
            begun = await session.initialize()
            assert begun.protocol_version in EARLIER
            assert begun.server_info.name == "ykn"
            await session.send_ping()
            await ask(session)

    async def without() -> None:
        async with Client(stdio_client(asked)) as client:
            assert client.session.protocol_version == CURRENT
            await ask(client)

    asyncio.run(asyncio.wait_for(with_handshake() if handshake else without(), 60))


def test_an_editor_with_another_library(project: Path) -> None:
    pytest.importorskip("pygls")
    from lsprotocol import types
    from pygls.lsp.client import LanguageClient

    code = project / "src" / "orbits" / "kepler.py"
    theory = project / "theories" / "round.theory.toml"
    good = (
        'schema = "ykn-theory/1"\ntitle = "A circle"\n[quantities]\nr = { sign = "positive" }\n'
        'S = {}\n[assumptions.disk]\nsays = "S = pi*r^2"\nbasis = "law"\n[results.less]\n'
        'says = "S < 4*r^2"\n'
    )
    theory.write_text(good, encoding="utf-8")

    async def edit() -> None:
        client: Any = LanguageClient("an editor", "1")
        looked, told = asyncio.Event(), dict[str, list[str]]()

        @client.feature(types.WORKSPACE_CODE_LENS_REFRESH)
        def refreshed(*_: Any) -> None:
            looked.set()

        @client.feature(types.TEXT_DOCUMENT_PUBLISH_DIAGNOSTICS)
        def published(*given: Any) -> None:
            told[given[-1].uri] = [d.message for d in given[-1].diagnostics]

        can = types.WorkspaceClientCapabilities(
            code_lens=types.CodeLensWorkspaceClientCapabilities(refresh_support=True)
        )
        await client.start_io(sys.executable, "-m", "ykn", "lsp", env=dict(os.environ))
        begun = await client.initialize_async(
            types.InitializeParams(
                process_id=None,
                root_uri=project.as_uri(),
                capabilities=types.ClientCapabilities(workspace=can),
            )
        )
        assert begun.capabilities.hover_provider
        client.initialized(types.InitializedParams())
        about = types.TextDocumentIdentifier(uri=code.as_uri())
        for _ in range(100):  # what can be said at once comes first
            lenses = await client.text_document_code_lens_async(types.CodeLensParams(about))
            if lenses:
                break
            await asyncio.sleep(0.1)
        assert lenses[0].range.start.line == 7
        assert "T = 2 pi sqrt(a^3 / mu)" in lenses[0].command.title
        said = await client.text_document_hover_async(
            types.HoverParams(about, types.Position(line=14, character=26))
        )
        assert "period = 2*pi*sqrt(a^3/mu)" in said.contents.value

        opened = types.TextDocumentItem(theory.as_uri(), "toml", 1, good)
        client.text_document_did_open(types.DidOpenTextDocumentParams(opened))
        bad = types.TextDocumentContentChangeWholeDocument(good.replace("pi*r^2", "pi*(r^2"))
        version = types.VersionedTextDocumentIdentifier(version=2, uri=theory.as_uri())
        client.text_document_did_change(types.DidChangeTextDocumentParams(version, [bad]))
        for _ in range(100):
            if told.get(theory.as_uri()):
                break
            await asyncio.sleep(0.1)
        assert "expected ')'" in told[theory.as_uri()][0]
        await client.shutdown_async(None)
        client.exit(None)
        await client.stop()

    asyncio.run(asyncio.wait_for(edit(), 90))
