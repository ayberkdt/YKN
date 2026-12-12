"""Owner-approved replay of the built-in decision kernel. No external tools."""

from __future__ import annotations

import os
import subprocess
import sys
import tempfile
from pathlib import Path
from time import perf_counter_ns

from . import _native
from .api import Document, Workspace, WorkspaceError, _digest, _json, _parse

TOOL = "ykn.kernel.evaluate@1"
WORKER = Path(__file__).with_name("_worker.py")


def registry() -> Document:
    return {
        TOOL: {
            "input": "pinned claim, applicable evidence and policy",
            "output": "ykn-decision-replay/1",
            "permissions": ["read", "propose", "explicit_owner_approval"],
            "effects": ["local artifact", "run proposal"],
            "backend": "rust",
            "max_input_bytes": 65536,
            "max_output_bytes": 65536,
            "max_time_ms": 10000,
        }
    }


def _launch(data: bytes, timeout_ms: int) -> Document:
    env = {k: os.environ[k] for k in ("SystemRoot", "WINDIR") if k in os.environ}
    with tempfile.TemporaryDirectory() as tmp:
        try:
            process = subprocess.run(
                [sys.executable, "-I", "-S", "-B", str(WORKER.resolve())],
                cwd=tmp,
                input=data,
                capture_output=True,
                timeout=timeout_ms / 1000,
                env=env,
                check=False,
            )
        except subprocess.TimeoutExpired:
            return {"status": "timeout", "exit_code": None}
        except OSError:
            return {"status": "unavailable", "exit_code": None}
    output: Document = {
        "status": "invalid_output",
        "exit_code": process.returncode,
        "stderr_digest": _digest(process.stderr),
        "stdout_digest": _digest(process.stdout),
    }
    if process.returncode or process.stderr or not 0 < len(process.stdout) <= 65536:
        return output
    try:
        value = _parse(process.stdout)
    except (ValueError, RecursionError):
        return output
    if isinstance(value, dict):
        output.update(status="returned", decision=value)
    return output


def replay(
    db: Workspace,
    tool: str,
    claim: str,
    *,
    policy: str = "development",
    timeout_ms: int = 5000,
    approval: str | None = None,
    as_of_seq: int | None = None,
) -> Document:
    """Preview a specific request, then use its fingerprint for explicit approval."""
    if tool != TOOL or type(timeout_ms) is not int or not 1 <= timeout_ms <= 10000:
        raise WorkspaceError(2, "unknown tool or invalid limit")
    report = db.explain(claim, policy=policy, as_of_seq=as_of_seq)
    if report["record"]["kind"] != "claim":
        raise WorkspaceError(2, "claim required")
    case = {"requirement": report["record"]["meta"]["requirement"], "evidence": report["evidence"]}
    data = _json(case).encode()
    if len(data) > 65536:
        raise WorkspaceError(2, "replay input exceeds 64 KiB")
    request = {
        "tool": tool,
        "project": db.project,
        "claim": report["key"],
        "snapshot": report["snapshot"],
        "policy": policy,
        "policy_digest": report["policy_digest"],
        "input_digest": _digest(data),
        "timeout_ms": timeout_ms,
        "python": sys.version,
        "worker_digest": _digest(WORKER.read_bytes()),
        "extension_digest": _digest(Path(_native.__file__).read_bytes()),
    }
    key = _digest(_json(request).encode())
    if approval is None:
        return {"request": request, "fingerprint": key, "executed": False}
    if approval != key:
        raise WorkspaceError(3, "approval does not match the current request")
    start = perf_counter_ns()
    result = _launch(data, timeout_ms)
    elapsed = perf_counter_ns() - start
    matched = result["status"] == "returned" and result.get("decision") == report["decision"]
    outcome = (
        "matched" if matched else "mismatch" if result["status"] == "returned" else result["status"]
    )
    # Runtime varies on retry. Only deterministic content goes into the proposal.
    trace = {"schema": "ykn-decision-replay/1", "request": request, "case": case, "result": result}
    blob = _json(trace).encode()
    digest = db.put(blob)
    if digest != _digest(blob):
        raise WorkspaceError(4, "run artifact digest mismatch")
    row = {
        "id": "run." + key[7:],
        "kind": "run",
        "rev": 1,
        "text": f"{tool} {outcome} {report['key']}",
        "locator": key,
        "artifact": digest,
        "meta": {"request": request, "outcome": outcome, "independent": False},
        "links": [{"relation": "uses", "target": report["key"]}],
    }
    staged = db.stage([row], dry_run=False)
    return {
        "ok": matched,
        "outcome": outcome,
        "artifact": digest,
        "elapsed_ns": elapsed,
        "executed": result["status"] != "unavailable",
        "proposals": staged["proposals"],
    }
