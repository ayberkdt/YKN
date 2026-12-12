"""Build the trusted YKN Lean target and emit a local receipt, never a release attestation."""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1] / "formal"
THEOREM = "YKN.recurrence"
CLAIM = "ykn.recurrence#formal"


def build() -> dict[str, Any]:
    source = ROOT / "Recurrence.lean"
    data = source.read_bytes()
    toolchain = (ROOT / "lean-toolchain").read_text(encoding="utf8").strip()
    subprocess.run(["lake", "build"], check=True, cwd=ROOT, timeout=300)
    result = subprocess.run(
        ["lake", "env", "lean", "--stdin"],
        cwd=ROOT,
        input=f"import Recurrence\n#print axioms {THEOREM}\n",
        text=True,
        capture_output=True,
        check=True,
        timeout=180,
    )
    expected = f"'{THEOREM}' does not depend on any axioms"
    if result.stderr.strip() or result.stdout.strip() != expected or source.read_bytes() != data:
        raise ValueError("unexpected axiom list, diagnostic or changed source")
    return {
        "schema": "ykn-lean-artifact/1",
        "claim_id": CLAIM,
        "claim_pin": CLAIM + "@1",
        "subject_revision": "sha256:" + hashlib.sha256(data).hexdigest(),
        "kind": "formal_proof",
        "theorem": THEOREM,
        "toolchain": toolchain,
        "scope": {"theorem": {"set": [THEOREM]}, "toolchain": {"set": [toolchain]}},
        "oracle": {"kind": "none"},
        "outcome": "pass",
        "executed_at": datetime.now(UTC).isoformat().replace("+00:00", "Z"),
        "source": data.decode("utf8"),
        "axioms": [],
        "exit_code": result.returncode,
        "stdout": expected,
    }


def check_workspace(doc: dict[str, Any], path: Path) -> None:
    from ykn_workspace import Workspace

    if path.exists():
        raise ValueError("use a fresh workspace for this integration check")
    db = Workspace.open(path, "formal", create=True)
    artifact = db.put(json.dumps(doc, sort_keys=True).encode())
    meta = {
        k: doc[k] for k in ("kind", "scope", "subject_revision", "outcome", "oracle", "executed_at")
    }
    rows = [
        dict(
            id=CLAIM,
            kind="claim",
            rev=1,
            locator="formal/Recurrence.lean",
            text="YKN.recurrence under the hypotheses stated in Lean",
            meta={
                "scope": doc["scope"],
                "subject_revision": doc["subject_revision"],
                "requirement": {"kind": "formal_proof"},
            },
        ),
        dict(
            id="proof.recurrence",
            kind="evidence",
            rev=1,
            locator="formal/Recurrence.lean#" + THEOREM,
            text=doc["stdout"],
            artifact=artifact,
            meta=dict(meta, applicability="applicable"),
            links=[{"relation": "supports", "target": doc["claim_pin"]}],
        ),
    ]
    ids = db.stage(rows, dry_run=False)["proposals"]
    db.commit_proposals(list(ids), actor="local-lean-build", idempotency_key=artifact)
    for policy, expected in (("development", "supported"), ("release", "unsupported")):
        decision = db.explain(CLAIM, policy=policy)["decision"]["status"]
        if decision != expected:
            raise ValueError(f"unexpected {policy} decision {decision}")
        print(policy, decision)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--check-workspace", type=Path)
    args = parser.parse_args()
    receipt = build()
    if args.output:
        with args.output.open("x", encoding="utf8") as stream:
            json.dump(receipt, stream, sort_keys=True, indent=2)
    print(receipt["stdout"], receipt["subject_revision"])
    if args.check_workspace:
        check_workspace(receipt, args.check_workspace)
