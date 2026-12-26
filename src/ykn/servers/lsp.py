"""YKN in an editor: a server for the Language Server Protocol (``ykn lsp``, ADR-0053).

Above a function stands what is shown of it and what a theory says that it computes; under the
pointer its formula; at the lines of a theory what does not follow. The server tells the editor
what :mod:`ykn.servers.view` finds in the saved files, and looks again after a file was saved or
after ``ykn test`` has written new records. While a theory is written, only its mistakes are told.

One thread reads and answers, another one looks. A question about what is still being looked at
gets the last answer that there is.

Positions are counted in units of UTF-16, as the protocol has it from its first days.
"""

from __future__ import annotations

import os
import re
import sys
import threading
import traceback
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path
from typing import Any, Final
from urllib.parse import unquote, urlsplit

from ykn._core.config import ConfigError, ProjectConfig, load_config
from ykn.servers.rpc import (
    INTERNAL_ERROR,
    INVALID_PARAMS,
    INVALID_REQUEST,
    METHOD_NOT_FOUND,
    Pipe,
    RpcError,
    failure,
    identified,
    success,
)
from ykn.servers.view import Looker, Remark, View, about_function, about_theory, mistakes
from ykn.theory.document import SUFFIX

__all__ = ["Editor"]

_NOT_INITIALIZED: Final = -32002
_SEVERITY: Final = {"error": 1, "warning": 2, "information": 3, "hint": 4}
#: How long the server waits for more changes before it looks, in seconds.
SETTLED: Final = 0.3
#: A name with the dots before it.
_WORD: Final = re.compile(r"[^\W\d]\w*(?:\.[^\W\d]\w*)*")


def path_of(uri: str) -> Path | None:
    """The file that a URI of an editor names, or ``None`` when it is none on this computer."""
    try:
        parts = urlsplit(uri)
        name = unquote(parts.path)
        if parts.scheme != "file" or not name:
            return None
        if os.name == "nt" and re.match(r"/[A-Za-z]:", name):  # file:///c%3A/work
            name = name[1:]
        if parts.netloc not in ("", "localhost"):
            name = f"//{parts.netloc}{name}"
        return Path(name).resolve()
    except (OSError, ValueError):
        return None


def _units(text: str) -> int:
    return len(text.encode("utf-16-le", "surrogatepass")) // 2


def _index(line: str, units: int) -> int:
    """The place in a line that lies so many units of UTF-16 behind its start."""
    seen = 0
    for k, sign in enumerate(line):
        if seen >= units:
            return k
        seen += 2 if ord(sign) > 0xFFFF else 1
    return len(line)


class Editor:
    """The connection to one editor."""

    def __init__(self, pipe: Pipe, root: Path, version: str) -> None:
        self.pipe, self.root, self.version = pipe, root, version
        self.started = self.ending = False
        self.can_refresh = self.can_watch = False
        #: The text of the open documents, by the URI that the editor has for them.
        self.open: dict[str, str] = {}
        self.view: View | None = None
        self.looker: Looker | None = None
        #: The files that have remarks in the editor now, by their URI.
        self.told: set[str] = set()
        self._asked = 0
        self._changed, self._over = threading.Event(), threading.Event()
        self._telling = threading.Lock()

    # --- the conversation ---------------------------------------------------------------------

    def serve(self) -> int:
        """Answer until the editor says ``exit`` or goes away; the exit code."""
        looking = threading.Thread(target=self._look_on, name="ykn lsp view", daemon=True)
        looking.start()
        code = 1
        while True:
            try:
                message = self.pipe.read()
            except RpcError as error:
                self._write(failure(None, error))
                continue
            if message is None:
                break
            if isinstance(message, dict) and message.get("method") == "exit":
                code = 0 if self.ending else 1
                break
            if (answer := self.answer(message)) is not None:
                self._write(answer)
        self._over.set()
        self._changed.set()
        looking.join(timeout=2)
        return code

    def answer(self, message: Any) -> dict[str, Any] | None:
        """The answer to a request; ``None`` for a notification, which is taken note of."""
        if not isinstance(message, dict) or not isinstance(message.get("method"), str):
            if isinstance(message, dict) and "method" not in message and "id" in message:
                return None  # the editor's answer to a request of this server
            return failure(None, RpcError(INVALID_REQUEST, "this is no request"))
        method, params = message["method"], message.get("params")
        params = params if isinstance(params, dict) else {}
        wanted = identified(message)
        try:
            if method == "initialize":
                result: Any = self._initialize(params)
            elif not self.started:
                raise RpcError(_NOT_INITIALIZED, "the first request is initialize")
            elif self.ending and wanted:
                raise RpcError(INVALID_REQUEST, "after shutdown nothing but exit is answered")
            else:
                found = _ANSWERS.get(method)
                if found is None:
                    if not wanted or method.startswith("$/"):
                        return None
                    raise RpcError(METHOD_NOT_FOUND, f"this server has no {method}")
                result = found(self, params)
        except RpcError as error:
            return failure(message, error) if wanted else None
        except (KeyError, TypeError, ValueError, AttributeError) as error:
            traceback.print_exc(file=sys.stderr)
            wrong = RpcError(INVALID_PARAMS, f"{method}: {type(error).__name__}")
            return failure(message, wrong) if wanted else None
        except Exception:
            traceback.print_exc(file=sys.stderr)
            wrong = RpcError(INTERNAL_ERROR, "ykn lsp failed; see its log")
            return failure(message, wrong) if wanted else None
        return success(message, result) if wanted else None

    def _write(self, message: Mapping[str, Any]) -> None:
        try:
            self.pipe.write(message)
        except (OSError, ValueError):
            self._over.set()

    def _notify(self, method: str, params: Mapping[str, Any]) -> None:
        self._write({"jsonrpc": "2.0", "method": method, "params": params})

    def _request(self, method: str, params: Any = None) -> None:
        """A request whose answer does not matter."""
        self._asked += 1
        body = {} if params is None else {"params": params}
        self._write({"jsonrpc": "2.0", "id": f"ykn-{self._asked}", "method": method, **body})

    # --- its beginning and its end --------------------------------------------------------------

    def _initialize(self, params: Mapping[str, Any]) -> dict[str, Any]:
        if self.started:
            raise RpcError(INVALID_REQUEST, "initialize comes once")
        folders = params.get("workspaceFolders") or [{"uri": params.get("rootUri")}]
        place = path_of(str(folders[0].get("uri") or ""))
        if place is not None and place.is_dir():
            self.root = place
        workspace = (params.get("capabilities") or {}).get("workspace") or {}
        self.can_refresh = bool((workspace.get("codeLens") or {}).get("refreshSupport"))
        watched = workspace.get("didChangeWatchedFiles") or {}
        self.can_watch = bool(watched.get("dynamicRegistration"))
        self.started = True
        return {
            "capabilities": {
                "positionEncoding": "utf-16",
                "textDocumentSync": {"openClose": True, "change": 1, "save": True},
                "hoverProvider": True,
                "codeLensProvider": {"resolveProvider": False},
            },
            "serverInfo": {"name": "ykn", "version": self.version},
        }

    def _initialized(self, _: Mapping[str, Any]) -> None:
        if self.can_watch:
            kept = self._config().evidence or ".science/evidence"
            globs = (f"**/*{SUFFIX}", "**/pyproject.toml", "**/*.py", f"**/{kept}/**")
            watchers = [{"globPattern": glob} for glob in globs]
            files = {
                "id": "ykn-files",
                "method": "workspace/didChangeWatchedFiles",
                "registerOptions": {"watchers": watchers},
            }
            self._request("client/registerCapability", {"registrations": [files]})
        self._changed.set()

    def _shutdown(self, _: Mapping[str, Any]) -> None:
        self.ending = True

    # --- documents ------------------------------------------------------------------------------

    def _opened(self, params: Mapping[str, Any]) -> None:
        document = params["textDocument"]
        self.open[str(document["uri"])] = str(document["text"])
        self._while_written(str(document["uri"]))

    def _edited(self, params: Mapping[str, Any]) -> None:
        changes = params["contentChanges"]
        if changes:  # each is the whole text: that is what this server asked for
            self.open[str(params["textDocument"]["uri"])] = str(changes[-1]["text"])
            self._while_written(str(params["textDocument"]["uri"]))

    def _closed(self, params: Mapping[str, Any]) -> None:
        self.open.pop(str(params["textDocument"]["uri"]), None)

    def _saved(self, _: Mapping[str, Any]) -> None:
        self._changed.set()

    def _while_written(self, uri: str) -> None:
        """Tell the mistakes of a theory at once; the rest waits until it is saved."""
        path = path_of(uri)
        if path is None or not path.name.endswith(SUFFIX):
            return
        text = self.open[uri]
        found = mistakes(text)
        if not found and self._as_saved(path, text) and self.view is not None:
            found = list(self.view.findings.get(self._inside(path) or "", ()))
        with self._telling:
            self._tell(uri, text, found)

    @staticmethod
    def _as_saved(path: Path, text: str) -> bool:
        try:
            return path.read_text(encoding="utf-8") == text
        except (OSError, UnicodeDecodeError):
            return False

    # --- looking at the project -----------------------------------------------------------------

    def _config(self) -> ProjectConfig:
        try:
            return load_config(cwd=self.root)
        except (ConfigError, OSError):
            return ProjectConfig(root=self.root)

    def _look_on(self) -> None:
        """Look at the project whenever something has changed, until the editor is gone."""
        while True:
            self._changed.wait()
            while not self._over.is_set() and self._changed.is_set():
                self._changed.clear()
                self._over.wait(SETTLED)  # more changes may be on their way
            if self._over.is_set():
                return
            try:
                self.look()
            except Exception:  # a project in the middle of a change can be in any state
                traceback.print_exc(file=sys.stderr)

    def look(self) -> None:
        """Look at the saved files now, and tell the editor what has changed."""
        config = self._config()
        if self.looker is None:
            self.looker = Looker(config)
        self.looker.config = config
        for view in self.looker.looks():
            self._show(view)

    def _show(self, view: View) -> None:
        """Tell the editor what a look has found."""
        self.view = view
        with self._telling:
            there = {self._inside(path): uri for uri in self.open if (path := path_of(uri))}
            now = {there.get(name) or (view.root / name).as_uri(): name for name in view.findings}
            for uri in sorted(self.told | now.keys()):
                if self._written_wrong(uri):
                    continue  # that was told when it was written
                name, text = now.get(uri), self.open.get(uri)
                if text is None:
                    text = "" if name is None else self._text(view.root / name)
                self._tell(uri, text, () if name is None else view.findings[name])
        if self.can_refresh:
            self._request("workspace/codeLens/refresh")

    def _written_wrong(self, uri: str) -> bool:
        """Whether the editor holds a theory that cannot be read as it stands there."""
        text = self.open.get(uri)
        return text is not None and unquote(uri).endswith(SUFFIX) and bool(mistakes(text))

    @staticmethod
    def _text(path: Path) -> str:
        try:
            return path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            return ""

    def _tell(self, uri: str, text: str, found: Sequence[Remark]) -> None:
        lines = text.splitlines()
        remarks = [
            {
                "range": _whole_line(lines, remark.line),
                "severity": _SEVERITY[remark.severity],
                "source": "ykn",
                "message": remark.text,
            }
            for remark in found
        ]
        if remarks or uri in self.told:
            self._notify("textDocument/publishDiagnostics", {"uri": uri, "diagnostics": remarks})
        (self.told.add if remarks else self.told.discard)(uri)

    def _inside(self, path: Path) -> str | None:
        """The path of a file from the root of the project."""
        root = self.root.resolve() if self.view is None else self.view.root
        return path.relative_to(root).as_posix() if path.is_relative_to(root) else None

    # --- questions ------------------------------------------------------------------------------

    def _document(self, params: Mapping[str, Any]) -> tuple[str, list[str]] | None:
        """The path from the root and the lines of the document that a question is about."""
        uri = str(params["textDocument"]["uri"])
        path = path_of(uri)
        name = None if path is None else self._inside(path)
        if path is None or name is None:
            return None
        text = self.open.get(uri)
        return name, (self._text(path) if text is None else text).splitlines()

    def _notes(self, params: Mapping[str, Any]) -> list[dict[str, Any]]:
        document = self._document(params)
        if self.view is None or document is None:
            return []
        name, lines = document
        return [
            {
                "range": _whole_line(lines, note.line),
                "command": {"title": note.text, "command": ""},
            }
            for note in self.view.notes.get(name, ())
            if note.line <= len(lines)
        ]

    def _under(self, params: Mapping[str, Any]) -> dict[str, Any] | None:
        document = self._document(params)
        if self.view is None or document is None:
            return None
        name, lines = document
        number = int(params["position"]["line"])
        line = lines[number] if 0 <= number < len(lines) else ""
        at = _index(line, int(params["position"]["character"]))
        word = next((m for m in _WORD.finditer(line) if m.start() <= at <= m.end()), None)
        if word is None:
            return None
        end = line.find(".", at, word.end())
        asked = line[word.start() : word.end() if end < 0 else end]
        if name.endswith(SUFFIX):
            asked = asked.rpartition(".")[2]
            said = about_theory(self.view, name, "\n".join(lines), line, asked)
        elif name.endswith(".py"):
            said = about_function(self.view, name, number + 1, asked)
        else:
            return None
        return None if said is None else {"contents": {"kind": "markdown", "value": said}}


def _whole_line(lines: Sequence[str], number: int) -> dict[str, Any]:
    line = lines[number - 1] if 0 < number <= len(lines) else ""
    start = len(line) - len(line.lstrip())
    return {
        "start": {"line": number - 1, "character": _units(line[:start])},
        "end": {"line": number - 1, "character": _units(line)},
    }


_ANSWERS: Final[Mapping[str, Callable[[Editor, Mapping[str, Any]], Any]]] = {
    "initialized": Editor._initialized,
    "shutdown": Editor._shutdown,
    "textDocument/didOpen": Editor._opened,
    "textDocument/didChange": Editor._edited,
    "textDocument/didClose": Editor._closed,
    "textDocument/didSave": Editor._saved,
    "workspace/didChangeWatchedFiles": Editor._saved,
    "textDocument/codeLens": Editor._notes,
    "textDocument/hover": Editor._under,
}
