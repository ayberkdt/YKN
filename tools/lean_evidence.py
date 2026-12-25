"""Build the trusted YKN Lean target and emit a local receipt, never a release attestation."""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import tempfile
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1] / "formal"
THEOREM = "YKN.recurrence"
CLAIM = "ykn.recurrence#formal"
REGISTRY = ROOT.parent / "native/crates/kernel/src/recurrence.json"
#: What Lean itself is built on. A gap in a proof would show up here as ``sorryAx``.
STANDARD = {"propext", "Classical.choice", "Quot.sound"}


def digest(data: str) -> str:
    return "sha256:" + hashlib.sha256(data.encode()).hexdigest()


def build() -> dict[str, Any]:
    source = ROOT / "Recurrence.lean"
    bridge = ROOT / "Alignment.lean"
    data = source.read_text(encoding="utf8")
    target = bridge.read_text(encoding="utf8")
    binding = json.loads(REGISTRY.read_text(encoding="utf8"))
    toolchain = (ROOT / "lean-toolchain").read_text(encoding="utf8").strip()
    if (
        binding["source_sha256"] != digest(data)
        or binding["bridge_sha256"] != digest(target)
        or binding["toolchain"] != toolchain
        or binding["claim_pin"] != CLAIM + "@1"
        or binding["theorem"] != THEOREM
        or binding["target"] != "YKN.RecurrenceClaim"
        or binding["bridge"] != "YKN.recurrence_alignment"
    ):
        raise ValueError("review the formal binding before rebuilding changed sources")
    subprocess.run(["lake", "build"], check=True, cwd=ROOT, timeout=300)
    result = subprocess.run(
        ["lake", "env", "lean", "--stdin"],
        cwd=ROOT,
        input=f"import Alignment\n#print axioms {THEOREM}\n#print axioms YKN.recurrence_alignment\n",
        text=True,
        capture_output=True,
        check=True,
        timeout=180,
    )
    expected = f"'{THEOREM}' does not depend on any axioms"
    aligned = "'YKN.recurrence_alignment' does not depend on any axioms"
    if (
        result.stderr.strip()
        or result.stdout.strip().splitlines() != [expected, aligned]
        or source.read_text(encoding="utf8") != data
        or bridge.read_text(encoding="utf8") != target
    ):
        raise ValueError("unexpected axiom list, diagnostic or changed source")
    return {
        "schema": "ykn-lean-artifact/2",
        "binding": binding,
        "bridge_source": target,
        "bridge_stdout": aligned,
        "claim_id": CLAIM,
        "claim_pin": CLAIM + "@1",
        "subject_revision": digest(data),
        "kind": "formal_proof",
        "theorem": THEOREM,
        "toolchain": toolchain,
        "scope": {"theorem": {"set": [THEOREM]}, "toolchain": {"set": [toolchain]}},
        "oracle": {"kind": "none"},
        "outcome": "pass",
        "executed_at": datetime.now(UTC).isoformat().replace("+00:00", "Z"),
        "source": data,
        "axioms": [],
        "exit_code": result.returncode,
        "stdout": expected,
    }


def theory_axioms() -> dict[str, set[str]]:
    """The axioms behind every theorem that ``ykn theory lean`` wrote (ADR-0046)."""
    space, names = [], []
    for line in (ROOT / "Theories.lean").read_text(encoding="utf8").splitlines():
        word, _, rest = line.partition(" ")
        if word == "namespace":
            space.append(rest)
        elif word == "end":
            space.pop()
        elif word == "theorem":
            names.append(".".join([*space, rest.split()[0]]))
    result = subprocess.run(
        ["lake", "env", "lean", "--stdin"],
        cwd=ROOT,
        input="import Theories\n" + "".join(f"#print axioms {name}\n" for name in names),
        text=True,
        capture_output=True,
        check=True,
        timeout=180,
    )
    found = {}
    for line in result.stdout.splitlines():
        name, _, axioms = line.partition(" depends on axioms: ")
        plain = name.partition(" does not depend on any axioms")[0].strip("'")
        found[plain] = {a.strip() for a in axioms.strip("[]").split(",") if a.strip()}
    if found.keys() != set(names) or any(own - STANDARD for own in found.values()):
        raise ValueError(f"a theorem of a theory rests on more than Lean itself: {found}")
    return found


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
            text=doc["binding"]["claim_text"],
            meta={
                "binding": doc["binding"],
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
            meta=dict(meta, applicability="applicable", binding=doc["binding"]),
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
    # The same valid receipt must not support a broader physical assertion.
    with tempfile.TemporaryDirectory() as other:
        check = Workspace.open(Path(other), "formal", create=True)
        check.put(json.dumps(doc, sort_keys=True).encode())
        rows[0]["text"] = "The bound holds for every physical system without assumptions."
        ids = check.stage(rows, dry_run=False)["proposals"]
        check.commit_proposals(list(ids), actor="negative-control", idempotency_key=artifact)
        report = check.explain(CLAIM)
        if (
            report["decision"]["status"] != "unsupported"
            or report["evidence"][0]["applicability"] != "alignment_required"
        ):
            raise ValueError("unrelated physical assertion accepted")
        print("negative control", report["evidence"][0]["applicability"])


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
    print(len(theory_axioms()), "theorem(s) from theories, only the axioms of Lean itself")
    if args.check_workspace:
        check_workspace(receipt, args.check_workspace)
