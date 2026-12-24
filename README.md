<p align="center">
  <img src="assets/banner.svg" alt="YKN: You Know Nothing" width="100%">
</p>

<p align="center">
  <b>An axiomatic research memory.</b><br>
  Every note declares what it rests on. Nothing unrecorded counts as known.
</p>

<p align="center">
  <a href="https://github.com/ayberkdt/YKN/actions/workflows/ci.yml"><img src="https://github.com/ayberkdt/YKN/actions/workflows/ci.yml/badge.svg" alt="CI"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-BSD--3--Clause-blue.svg" alt="License: BSD-3-Clause"></a>
  <img src="https://img.shields.io/badge/python-3.11%2B-blue.svg" alt="Python 3.11+">
  <img src="https://img.shields.io/badge/status-pre--alpha-orange.svg" alt="Status: pre-alpha">
</p>

---

## Overview

Research loses time to rediscovery. Which statement of which source did this function come from? What does this result actually depend on? Was this approach tried before, and why was it dropped?

YKN answers those questions by borrowing the working discipline of a proof assistant and applying it to research notes:

- **Explicit dependencies.** A note names every note it rests on, pinned to a revision (`id@rev`).
- **Well-founded.** The dependency graph is acyclic. Two notes that justify each other justify nothing.
- **No hidden holes.** An unproven step is recorded as a gap, and every note built on it inherits the gap.
- **Derived, never stored.** Whether a note is `grounded`, `incomplete` or `stale` is computed on demand. No field says "verified".

Unlike a proof assistant, YKN checks the **structure** of what you wrote, not its truth. `grounded` means the chain of dependencies is complete and current. Whether a statement is correct is a separate question, answered by evidence.

> **Status.** YKN is an installable Python package in pre-alpha. The offline CLI checks notes, builds a searchable method catalog, audits evidence and traces computation outputs. The experimental modules handle bound certificates and revalidation plans. The [Lean proof](formal/Recurrence.lean) covers the mathematical recurrence under explicit hypotheses. The Python checker still needs its own proof. See [Project status](#project-status) for measured results and open work.

## Rust workspace and Uncertis

`ykn memory discover STORE --project uncertis` proposes links from method
contracts. Add `--stage` to queue conjectures for review. The
[Lean target](formal/Alignment.lean) pins the hypotheses and conclusion
of the recurrence. Applying a theorem to a scientific method requires a
[separate review](provenance/04_evidence.md).

In the [paired Uncertis replay](research/02_experiments.md#uncertis-sürüm-karşılaştırması),
the blind model grader marked 12/24 answers fully correct for `89d2aab`
and 11/24 for `86a7c06`. The newer version used 1.86% more agent tokens.
Mean time from retrieval through grading was 17.66 s versus 17.01 s.
This small run leaves the timing and accuracy differences uncertain.
The [aggregate report](benchmarks/uncertis_replay_20261213.json) separates
answer costs, grading costs and one-time preparation.

[Linked project queries](decisions/ADR-0011-linked-workspaces.md) follow explicitly
pinned dependencies. The workspace reads SDK note headers, shows typed links in
context, and accepts local tokenizer files for exact prompt counts. The Linux
CI job builds the [Lean proof](formal/Recurrence.lean) and checks the resulting
[proof receipt](tools/lean_evidence.py) through the Rust engine.

The [native workspace](native/README.md) runs offline with SQLite, versioned records, full-text search, evidence decisions and impact queries. Install the separate wheel to enable `ykn memory`. The [Uncertis pilot](adoption/uncertis.md) follows seven methods through cataloging, testing, evidence review and recovery. The release audit remains open.

## Example

[`ykn.memory`](src/ykn/memory/notes.py) is the note core, standard library only.

```python
from ykn.memory import dependents, footprint, standing

store = [
    {"id": "example.stats.iid_sample", "kind": "axiom", "rev": 1, "basis": "assumption",
     "statement": "X_i are i.i.d. with mean mu and finite variance."},
    {"id": "example.stats.sample_mean", "kind": "definition", "rev": 1,
     "statement": "m = (X_1 + ... + X_n) / n."},
    {"id": "example.stats.mean_unbiased", "kind": "result", "rev": 1, "statement": "E[m] = mu.",
     "uses": ["example.stats.iid_sample@1", "example.stats.sample_mean@1"]},
]

standing(store, "example.stats.mean_unbiased")             # ('grounded', [])
footprint(store, "example.stats.mean_unbiased")["axioms"]  # ['example.stats.iid_sample@1']
dependents(store, "example.stats.iid_sample")              # ['example.stats.mean_unbiased']

# The assumption changes. A revision is immutable: the new one is added, the old one stays.
store.append({**store[0], "rev": 2, "statement": "X_i are exchangeable."})
standing(store, "example.stats.mean_unbiased")
# ('stale', ['example.stats.mean_unbiased@1 pins example.stats.iid_sample@1; current is @2'])
```

Three queries carry most of the value:

| Question | Query | Proof-assistant analogue |
|---|---|---|
| What does this result ultimately rest on? | `footprint` | Listing the axioms of a theorem |
| What must be rechecked if this changes? | `dependents` | What recompiles when a definition changes |
| Has this been tried before? | `attempts_for` | None; this is the research log |

Failed and inconclusive attempts are first-class records. A derived result cannot rest on an attempt; what the attempt found is recorded as an observation, and the result rests on that.

On disk, every note is one file `<id>@<rev>.md`: a JSON header between two `---` lines and a free Markdown body. [`examples/notes/`](examples/notes/) holds the chain above as files, and the same queries run from the command line, offline:

```sh
PYTHONPATH=src python -m ykn check --store examples/notes      # 7 note(s), 0 defect(s)
PYTHONPATH=src python -m ykn why example.stats.normal_interval --store examples/notes
PYTHONPATH=src python -m ykn impact example.stats.iid_sample --store examples/notes --json
```

A malformed file is reported with its name and line (`example.stats.mean_variance@1.md:6: SE1001: the header is not valid JSON: ...`); exit codes follow the [data model](architecture/03_data_model.md).

## Architecture

YKN has three layers that share [one data model](architecture/03_data_model.md): one identifier grammar, one set of enumerations, one set of exit codes.

| Layer | Question it answers | Where |
|---|---|---|
| **Memory** | What do we know, what does it rest on, what was tried? | [`memory/`](memory/01_axiomatic_notes.md) |
| **Evidence** | In which version and scope is this claim supported? | [`provenance/`](provenance/04_evidence.md) |
| **Standard (SSS)** | How is scientific Python code written and checked? | [`standards/`](standards/00_rule_index.md) |

Two derived axes are kept apart on purpose. **Standing** is structural: does the note say completely what it rests on? **Support** is evidential: did the required checks pass for this version and scope? A result can be `grounded` and still `unsupported`, and neither word means "true".

The Python note commands keep version-controlled files and rebuildable indexes ([ADR-0008](decisions/ADR-0008-notes-as-files.md), [ADR-0009](decisions/ADR-0009-python-first.md)). The Rust workspace keeps authoritative revisions in SQLite and artifact bytes in a content store. **Back up that workspace before removing any files.** See [ADR-0010](decisions/ADR-0010-native-workspace.md).

## Quick start

Requires Python 3.11 or newer. To see what YKN finds before setting it up on your own code, run [the demo](examples/demo/README.md): a trapezoid rule whose thorough-looking test leaves one target scenario unrun and misses a sign change in the step size ([notebook](examples/demo/walkthrough.ipynb)).

```sh
git clone https://github.com/ayberkdt/YKN.git
cd YKN
python -m pip install -r requirements-dev.txt
python -m pytest -q
python tools/check_blueprint.py
```

`pytest` runs the package tests under `tests/` (the former executable specification under `prototypes/` was ported into the package and removed in phase P6.2). `check_blueprint.py` verifies that the documents, schemas and package agree with each other: links, rule identifiers, enumerations and JSON blocks. It uses the standard library only.

### In your own project

```sh
python -m pip install -e path/to/YKN    # not on PyPI yet
cd your-project
ykn scan                 # no configuration, no decorators; reads files, runs nothing, writes nothing
ykn init --dry-run       # shows the [tool.ykn] table, notes/ and .gitignore lines it would add
ykn init
ykn catalog build        # static scan; never imports your code; unchanged files are reused from a user-level cache (YKN_SCAN_CACHE=off disables it)
ykn doctor               # every configured check once, with the next command for each failure
```

`ykn scan` is the first look at a repository: public functions, references and equations found in docstrings and `@source` decorators, bibliography files (`*.bib`, `CITATION.cff`, `references.md`) and cited keys missing from them, which functions a test reaches through static calls, functions with identical bodies up to renaming, and helpers many public functions depend on. Findings are grouped as repository gaps (code and tests) and literature gaps (what the code cites); evidence gaps are not examined, since the survey reads no evidence, and the report names `ykn evidence audit` for them. Every item is `unreviewed`: a found reference is not a checked citation and a name says nothing about the mathematics. `--output FILE` writes the full JSON report. On the Uncertis pilot tree (1091 Python files, 9351 public functions) it took about 50 s on one Windows machine and found every one of 1122 cited keys in `docs/references.md`, 44 groups of identical bodies and 404 helpers with five or more dependent public functions.

`ykn doctor` also compares a vendored `_scimeta.py` (integration mode M1, [ADR-0002](decisions/ADR-0002-integration-modes.md)) with every published shim and fails on a `PROTOCOL_VERSION` that was never published. On a real library, start with `roots` narrowed to the packages you have annotated: the first run on Uncertis with `roots = ["src"]` reported 3478 unclassified public functions ([adoption/01_migration.md](adoption/01_migration.md)).

## Project status

| Component | State |
|---|---|
| Note core: kinds, pinned dependencies, gaps, derived standing, three queries | Implemented in `ykn.memory`, tested (every prototype test ported) |
| Evidence model (phase P3.1–P3.3): `Claim`, `Evidence`, `EvidenceEvent` with hand-written validators; append-only event log with atomic writes and a rebuildable index; scope algebra with version ranges and quantities with units; derived support; a separate diagnostic for each of the ten states (`SE4001`–`SE4010`) | Implemented in `ykn.evidence`, tested (every scope and claim prototype test ported): the validators and the three schemas give the same verdict on 9 examples and 45 mutations, except in documented stricter places; a code or contract revision change makes evidence `stale`; a test file is never evidence; nested scopes not written |
| pytest plugin (phase P3.4): `ykn_claim` marker, `--ykn-evidence`, run artifact with digest, `pytest11` entry point `ykn.evidence.pytest_plugin` | Implemented, tested with `pytester` (in process and with `-p` in a fresh interpreter, without installation); the installed entry point needs a separate pytest run; a `ci_attested` record counts only with a valid HMAC-SHA256 attestation under `YKN_ATTESTATION_KEY` (`ykn.evidence.attestation`), otherwise it is `self_declared` and reported as `SE4012` (an error under `release`); the same scheme covers native workspace evidence (`ykn_workspace.attest`) |
| `ykn evidence audit --policy development\|release --output FILE` (phase P3.5) | Implemented, tested: each row of the two-policy table under both policies; release reads the Git work tree from `.git` without starting a process (tested against fixture repositories made with `git`, loose and packed objects); Uncertis pilot run (P3.6), release audit failed, see V-111 |
| Execution trace (phase P4.1–P4.2): opt-in `ScientificSession`, immutable `ValueHandle`, explicit operations, boundary events, event, run and lineage report schemas; output-specific lineage versus the call-level (`executed`) baseline with `trace_complete`, reasons, known and possible sources; `ykn trace show`, `ykn trace lineage`, `ykn trace diff` | Implemented in `ykn.tracing`, tested: recorded graphs equal hand-written expected graphs for the P4 acceptance cases; the hand-written validators and the three schemas agree on 10 examples and their mutations, except in documented stricter places; on constructed examples the lineage drops 3 of 4 operations in the unused-call case and 1 of 3 in the branching case (gate G4 counts); a value read in plain Python marks the trace `incomplete`. Arbitrary Python is not traced; complete lineage is claimed only within the explicit graph |
| Tracing overhead, four modes (phase P4.3): `benchmarks/tracing_overhead.py` | Measured once on one Linux container (VERIFICATION V-83); not a general claim |
| Export package (phase P5.1): `ykn export --format json\|bibtex\|markdown\|prov\|ro-crate --output DIR`, `manifest.json` with checksums, privacy profiles `public` and `private`, PROV-O JSON-LD and RO-Crate 1.1 mappings | Implemented in `ykn.reporting` and `ykn.adapters`, tested on a synthetic project: export and re-read keep identifiers, decimal strings and revocation and supersession; the same input gives the same bytes; tampering is detected. PROV, RO-Crate and BibTeX are labelled `partial`: the optional CI job `interop` checks the RO-Crate with `roc-validator` 0.14.0 and the PROV document with `prov` 3.3.1 (green at 24e7a2d, run 49124483154), the label stays until that log is recorded in VERIFICATION.md; BibTeX has only hand-written checks; `revalidation.json` not written (the P7 impact report is experimental and not part of the package); raw values never exported |
| Question generation and workflow templates (phase P5.2): `ykn method questions`, `ykn workflow list\|show\|plan`, two templates as package data | Implemented, tested: a known condition is never asked again (any answer, `unknown` included); every `--json` answer validates against `schemas/questions_response.schema.json`; both templates pass the JSON Schema and the hand-written graph rules, broken variants are rejected; plans never run a step; not used by a real agent yet |
| Bound certificates (phase P6.2, experimental): producer `ykn.experimental.bounds`, independent checker `ykn.experimental.certificate` with verdicts `certified`, `heuristic`, `unknown`, `rejected`, schemas `bound_certificate` and `certificate_report`, diagnostics `SE6001`–`SE6016` | Implemented, tested on synthetic certificates: every negative test of the design and further tampering cases are rejected with a specific code, uncertain branches and undecidable scopes give `unknown`, the checker does not import the producer (import-graph test). Not validated on a real computation. The [recurrence theorem](provenance/06_quantitative.md) (P6.1) leaves the checker proof and its correspondence to Python open. Default certificates remain at best `heuristic` (`SE6016`) |
| Impact analysis and revalidation plans (phase P7, experimental): change events, dependency graph, `analyze_impact` with a development and a certified profile, greedy and exact (branch and bound, at most 40 candidate actions) plans, verdict `green`/`red`/`unknown` after execution, `python -m ykn.experimental revalidate impact\|plan\|assess`, schemas `change_events`, `revalidation_graph`, `impact_report`, `revalidation_actions`, `revalidation_plan`, `benchmarks/revalidation_faults.py` | Implemented, tested on synthetic worlds only (VERIFICATION V-101): the certified profile missed 0 critical results where its soundness assumption holds and missed some where hidden dependencies were left unmarked (reported); passing tests never give `green` without support (gate G7). Not used on a real project or test suite; costs are synthetic estimates; `ykn impact <id>` keeps its note meaning |
| Method contracts (phase P2.1, P2.4): `MethodSpec` with cross-field rules, hand-written validator, three-valued logic, checker allow-list (`shape.compatible`, `covariance.psd`) | Implemented in `ykn.contracts`, tested: the validator and `schemas/method.schema.json` give the same verdict on a 96-example set, except in four documented stricter places; `unknown` never yields `compatible` over every combination tested (gate G2); no contract text is executed |
| Static scanner and catalog (phase P2.2, P2.3): `ykn catalog build`, `ykn catalog check` | Implemented in `ykn.catalog`, tested on synthetic trees generated in tests: a module that raises on import is indexed without running it, rebound decorator names are `unsupported` (`SE3002`), conflicts stop the build, a stale or edited catalog is `SE3006`; a pinned catalog digest (`tests/unit/test_catalog_golden.py`, LF and CRLF copies) passes on Linux, Windows and macOS in CI; the package job rebuilds and compares catalogs from two clean installs (VERIFICATION V-109). The wheel ships `ykn/resources/catalog.json`, built at wheel time and checked against a rebuild by `tools/check_install.py` |
| Method discovery (phase P2.5): `ykn method find`, `show`, `compare`, `search` | Implemented, tested; `method search` ranks catalogued methods and uncatalogued functions for plain words (BM25, offline; on a copy of the Uncertis tree it searched 7 methods and 17,688 functions in about 22 s on one Windows machine); every `find --json` answer in the tests validates against `schemas/find_response.schema.json`; `method find` does not read the evidence log yet (claim support comes from `ykn evidence audit`); [scale benchmark](benchmarks/catalog_scale.py) measured at 100 to 100,000 synthetic methods (P2.6, VERIFICATION V-107). E1 pilot (P2.7) pending |
| Metadata decorators `ykn.source`, `ykn.scientific_method`, `ykn.infrastructure` (phase P1.2): same object, signature kept, frozen metadata, support matrix (methods, `staticmethod`/`classmethod` in both orders, `property`, classes, async functions and generators, partials, callable instances, `@overload`, reload, concurrent import) | Implemented, tested; the same file is the vendorable M1 shim. Hot-path and import overhead measured once on one Linux container (VERIFICATION V-60); Kozmos pilot (P1.6) pending |
| Reference store and offline citation check (`ykn check --offline`), phase P1.3–P1.4: undefined key `SE2001`, conflicting links `SE2002`, missing locator `SE2003`, stored conflict `SE2004`, duplicate `SE2005` and conflicting `SE2006` records, duplicate `method_id` `SE3005`; `[tool.ykn]` configuration | Implemented, tested on a synthetic fixture project, also with the network blocked; `ykn check --offline` reads links from M0 sidecars only, while `ykn catalog build` checks `@source` in code against the store (`SE2001`, `SE2002`); BibTeX input not written |
| Online `ykn refs verify --online --cache DIR`, phase P1.5: Crossref then DataCite, dated cache, `confirmed`/`conflict`/`unresolved`/`unavailable` | Implemented, tested only with an injected fake transport; never run against the real services |
| JSON schemas (21): 18 with example records (most with rejected examples too); `export_manifest`, `questions_response` and `workflow_template` (P5) checked against generated output and packaged templates | Validated in tests |
| Scientific Software Standard: 65 identified rules | Written; enforcement tooling partial |
| Package skeleton `ykn` (phase P0): `pyproject.toml`, `ykn._core` (canonical JSON, identifiers, enumerations, errors), CLI exit codes and JSON envelope, layering and import side-effect tests | Implemented, tested; build and clean install checks are documented in [VERIFICATION.md](VERIFICATION.md) |
| Note file parser and CLI (`check`, `show`, `why`, `impact`), phase M1 | Implemented, tested on a synthetic example store; not used on real notes yet (M0 not run); Git-diff check of edited revisions (ADR-0008) not written |
| Rebuildable index and full-text search (`ykn index build`, `ykn search`), `method_id` on method notes, phase M2 | Implemented, tested on the synthetic example store and test copies (after delete and rebuild every query gives the same JSON answer; a changed file reports `index_stale`); `ykn show` and `ykn search --method-id` resolve the `method_id` against the code catalog when one is found (`code_link`), otherwise it stays `pending`; not used on real notes yet |
| Context bundles for language models (`ykn bundle`), phase M3 | Implemented, tested on the synthetic example store and test copies (the bundle is `partial` and lists what was left out when the dependency closure does not fit; the same input gives the same bytes, also after the index is deleted and rebuilt); the budget is a documented size estimate, `ceil(utf8_bytes/4)`, not a model tokenizer; not used with a real model or real notes yet |
| Verification coverage and answer gate (ADR-0015, ADR-0016): `ykn verification coverage`, `gaps`, `matrix`, `explain`, `plan`, `graph`, `adequacy [--sensitivity]`, `assertable` | Implemented, tested on synthetic projects and [the demo](examples/demo/README.md): a claim's target scope is split into scenarios and each is matched to the records that hold it and their evidence form; no case is shown by joining records; `assertable` exits 0 only for `established` or `established_here` and refuses on any audit error; `adequacy` mutates the method in a copy and reports survivors, with `--sensitivity` the smallest coefficient change the tests notice. Run on a copy of Uncertis ([results](adoption/uncertis_verification_results.md), not independent): every claim was `unsupported` there, so whether coverage adds information beyond the audit was not tested |
| Verification studies and levels (ADR-0018): `observe_order` (MES, MMS), `observe_grids` (Richardson, GCI), `observe_coverage` (MMU); `SE4014`, `SE4015`; V&V level in `verification coverage`, `raise_level` in `plan` | Implemented, tested on synthetic projects and the demo: the audit recomputes the observed order, the grid convergence index (reproducing NASA NPARC's worked example) or the coverage rate from the raw numbers and refuses a `pass` they do not show. The order tolerance is declared per study; no source we read gives a default. MMA is not implemented: no source was found. Whether levels move teams to verify more was not measured |
| Least-squares GCI and validation studies (ADR-0019): `observe_lsq_grids` (Eça and Hoekstra 2006), `observe_validation` (ASME V&V 20 comparison error and validation uncertainty), `observe_area` (area validation metric) | Implemented, tested on hand derivations, an independent least-squares fit and planted formula errors. The 2014 version of the least-squares procedure and the modified area metric were not read and are not implemented. Acceptance thresholds (`error_bound`, `required`, `max_area`) are declared per study |
| Reliability studies and assurance profile (ADR-0020): `observe_study` for metamorphic relations, invariants, precision sweeps, Monte Carlo arithmetic, CRPS and energy score, NEES/NIS, simulation-based calibration, adaptive conformal coverage, effectivity of error estimates, rigorous enclosures, validation across conditions and probabilistic Richardson extrapolation; `assurance` per claim in `verification coverage` | Implemented, tested on hand derivations, SciPy and NumPy as independent oracles and thirteen planted formula errors (all caught). Rigorous tools (CAPD, FPTaylor, Flow*) are not run: their enclosures are recorded and checked for consistency only. Discriminative calibration, Bayesian model discrepancy and the 2014 least-squares GCI are not implemented. Sources are archived locally (`sources/manifest.json`, `python tools/sources.py verify`) |
| Scoped assurance and study design (ADR-0021): exact union of record scopes over the claim scope; per-dimension `full`, `partial`, `unknown`, `open`, `failing` or `disputed` (`assurance_scoped` in `verification coverage`); `verification assertable --require`; declared independence or correlations for V&V 20 and NEES, verdict `conditional` and `SE4016` when undeclared; a precision sweep needs two precisions | Implemented, tested on hand-built cases and a pointwise oracle over 300 random scopes; the eleven study-design tests fail on the previous commit. The ASME V&V 20 formula for correlated errors was not read: correlated errors follow GUM eq. 16. Effective sample size and a Rust port are not implemented. Proposed; awaiting the owner's acceptance |
| Counterexamples inside the target (ADR-0022): a failing record counts against a claim when its failing case lies in the claim scope, not when it covers it; support, scenarios, the answer gate and the Rust kernel share one rule, `refutes` | Implemented, tested against an independent enumeration of the failing case and a table shared with the Rust kernel. Before it, a test failing at one point of an interval left the claim `supported` under `release`. Proposed; awaiting the owner's acceptance |
| Shared causes and assumptions (ADR-0023): an `independent_numerical_test` states what its oracle shares with the tested code (`SE4017`); support that one shared dependency could take away is reported (`SE4018`) until another oracle or the owner's `accepted-common-causes` clears it; `withdrawn-assumptions`; `ykn verification assumptions [--without NAME]`; `diversity` study of coincident failures | Implemented, tested against the worked example of NUREG-0492, an enumeration of all subsets over 400 random requirements and the duality of environments and cut sets. Dependencies are the ones records state, plus a reference that the method cites and the oracle names; imports are not inspected. The Rust kernel does not read them. Proposed; awaiting the owner's acceptance |
| Search for counterexamples (ADR-0024): `falsify(margin, box=...)` draws independent inputs, then looks around the lowest margins; the audit draws the same inputs again from the study, bounds the failure rate and uses the place of a counterexample | Implemented, tested: a dropped or added margin is caught, the directed phase finds a region of radius 1e-4 the random phase misses, a record that hides a failing input is refused. The rate is over the box as sampled, not over inputs in use; a search is never coverage. Proposed; awaiting the owner's acceptance |
| Rechecked certificates (ADR-0025): `observe_study("certificate", form=...)` for linear systems, positive definiteness, Lyapunov stability, symmetric eigenvalues and linear programs; the audit evaluates the hypothesis of the theorem in integer arithmetic; `rigor: checked` in the scoped profile | Implemented, tested against Cramer's rule, Leibniz determinants and closed-form eigenvalues written for the tests; refuses a matrix that binary64 Cholesky takes for definite. A certificate is about its own numbers, order at most 64; the checker itself is tested, not proved. Proposed; awaiting the owner's acceptance |
| Derivatives and goal quantities (ADR-0026): `adjoint` (the identity `v.(L u) = (L^T v).u`, products formed by the audit), `taylor` (order of the remainder and the size of the derivative's error), `goal` (error estimates of a quantity of interest on three or more grids, no exact value needed) | Implemented, tested on functions with known derivatives and errors: one entry of 24 wrong by a part in a million is caught, so is a derivative off by 0.1 % that passes the rate, and an estimate with a constant part. The rules of `goal` are YKN's own. Proposed; awaiting the owner's acceptance |
| Monitoring a model in use (ADR-0027): `monitor` study of dated residuals with an e-detector for shifts and wider noise, an interval of the mean error valid at every step, gaps, conditions outside the validated domain, and an end date judged with `--as-of` | Implemented, tested by numerical integration of every factor and by simulation (mean run to a false alarm 126 steps where at least 40 was asked). Not tried on a real system. The audit never reads the clock: without `--as-of` it lists the monitoring whose end was not checked. Proposed; awaiting the owner's acceptance |
| Erased failures (ADR-0028): a failing run counts until the same test passes on the same cases, the code changes, or the record is revoked with a reason, even if its event, its raw file or the test itself is deleted; `ykn evidence checkpoint` lists the events of the log and `--expect-head` compares it with a head kept elsewhere | Implemented, tested: six ways of erasing a failure that made a claim `supported` before; every set of files of three small logs deleted with the head known. A run that was never recorded leaves no trace. Changes behaviour: a claim whose failing test was edited or deleted is no longer `supported`. Proposed; awaiting the owner's acceptance |
| Composition of claims (ADR-0029): a document states what each component claim guarantees as linear inequalities; `ykn verification compositions` checks in exact arithmetic that every component is used only where its claim was shown, that the promise about the whole follows, and that nothing is vacuous | Implemented, tested: every answer is checked by substitution, 1500 random systems, 60 random error chains against their closed form. It adds no evidence, and whether an inequality says what the claim says is for a reader. No feedback loops, no nonlinear guarantees. Tried on two Uncertis functions in a copy, where it found a real gap in the range ([report](adoption/uncertis_full_audit.md)). Proposed; awaiting the owner's acceptance |
| Doubts and the assurance case (ADR-0030): a recorded doubt keeps its claim from being `supported` until records that count answer it or a person accepts it; `ykn verification case` writes the argument for a claim and everything that speaks against it: as a page for people (`--output FILE.html`: a sentence that branches at *because*, *but* and *as long as*, with missing evidence drawn as a hole) and in GSN elements (Markdown, JSON, gsn2x input) | Implemented, tested on 60 random logs against the documented gsn2x rules, written again in the test. gsn2x 4.3.2 read and drew every case of the tests and one case for each of the 9,248 claims of Uncertis, with the texts of the claims (V-152). Every record that counts and every open point of 60 random logs is on the page; seen in Chromium only (V-155). The case is a view of the audit and gives no confidence score. Not tried with a jury, a referee or other readers. Proposed; awaiting the owner's acceptance |
| Test skeletons (ADR-0031): `ykn verification compile` turns the evidence gaps of a claim into a pytest module that calls the implementation, states the claim and its open scope, and leaves the oracle, the expected value and the tolerance as `...`; the plugin skips a test whose marker still holds one. | Implemented, tested by filling the skeleton of each of six evidence kinds until the claim was `supported`. No expected value is taken from the code. Filled in for three Uncertis functions in a copy ([report](adoption/uncertis_full_audit.md)). Proposed; awaiting the owner's acceptance |
| Support from the parts of a target (ADR-0032): a claim is `supported` when every part of its target has what its requirement asks for, each part from records that hold it whole; the audit lists the parts (`joined`), names the hole that is left, and says what an assumption behind one part takes away | Implemented in Python and Rust, tested against the definition written out case by case. Before it only a record that named the whole target counted, so three honest tests of one case each left a claim `unsupported`. Proposed; awaiting the owner's acceptance |
| Ranges in the scope of a test (ADR-0033): an `independent_numerical_test` states the values it ran, like a `code_test`; a passing record of an older log that states a range is read, reported as `SE4023` and not counted | Implemented in Python and Rust, tested. Ranges in `convergence_study` and `experimental_validation` records are still taken and are listed in the notes of the audit. Proposed; awaiting the owner's acceptance |
| Claims name their cases (ADR-0041): a claim that does not say for which cases it holds is not shown by a test, whatever the test names (`SE4025`); the contract may state the scope, a marker without one takes what the test observed, and a file beside the code can declare a function without touching it | Implemented in Python and Rust, tested with real pytest runs. Before it a wrong formula tried once at `a = 1` was reported as established. No verdict of the full Uncertis recording changed. Proposed; awaiting the owner's acceptance |
| Decimals in scopes (ADR-0042): an author writes `0.1`, the record keeps `"0.1"`, and it is compared as one tenth, in listed cases and at the ends of a range | Implemented in Python and Rust, which gave the same answer to 200,000 random questions; tested against exact fractions. Units are not converted. Proposed; awaiting the owner's acceptance |
| The limit of a convergence study (ADR-0040): `gauss_richardson` weighs every model that the values on the meshes allow, also those without a limit, and is verified when the value the project uses is within the bound of the limit with the stated probability | Implemented, tested against a figure of Oates et al., exact elimination, numerical integration and SciPy, and [measured](benchmarks/extrapolation_coverage.py) on 18 kinds of data. Before it values that grow like `ln(1/h)` were always verified. At orders 1 and 2 three meshes are not enough for 95 % unless the ratio is above 4. Not tried with the meshes of a real solver. Proposed; awaiting the owner's acceptance |
| Sampling error in Monte Carlo arithmetic (ADR-0039): the `mca` study states with what probability a further run agrees to the required digits and with what confidence; the audit lowers the estimate for few samples, or without a distribution asks for enough runs that agree with a reference | Implemented, tested against Tables 3 and 4 of Sohier et al. and by simulation. Before it a point estimate from two samples was enough for `verified`. Not tried with a real Verificarlo, Verrou or CADNA run. Proposed; awaiting the owner's acceptance |
| Level of confidence in validation (ADR-0038): `observe_validation` takes `confidence`, `error_distribution` and `degrees_of_freedom`; the audit computes the coverage factor and judges `\|E\| + k u_val <= required`; the sentence of `assertable`, the coverage text and the assurance case state the level | Implemented, tested against Tables G.1 and G.2 of the GUM, distributions that attain the bounds, and simulated repeated measurements. Before it one standard deviation was enough for `verified`. The distribution is the author's statement and is not checked. Proposed; awaiting the owner's acceptance |
| Run manifests (ADR-0037): every recorded pytest run ends with `runs/RUN-*.json`, which says what became of each marked test and which test files it saw whole; a supported claim with a marked test that has no verdict on the current code is `SE4024`, also when the test was left out, passed over with its file, or written and never recorded; a failure deleted with its artifact is `SE4019` even without a checkpoint | Implemented, tested with real pytest runs, with pytest 8.0.0 and 9.2.0. A failing run made without recording, followed by removing the mark, still leaves no trace in the log. Tried by hand with two pytest-xdist workers. Proposed; awaiting the owner's acceptance |
| Plans that mend first (ADR-0036): when a passing record of the missing kind exists and does not count, `ykn verification plan` says why and what to change instead of asking for a new test; a skipped test is to be run. Long audits are summed up in text and complete in JSON | Implemented, tested. Found on a full recording of Uncertis, where 4,378 of 4,379 "new evidence" steps of the `release` plan were wrong ([trial](adoption/uncertis_full_audit.md)). Proposed; awaiting the owner's acceptance |
| A range from points and declared slopes (ADR-0035): `cover(margin, box=..., slopes=...)` evaluates a property where it has to, and the audit decides in exact integer arithmetic whether the neighbourhoods of the points leave a hole in the box | Implemented, compared with an independent decision on 3,000 random one-dimensional and 300 multi-dimensional studies. The slopes are the author's: the points can refute them and cannot prove them, so the assurance profile says `claimed`. Proposed; awaiting the owner's acceptance |
| Three grids with two refinement ratios (ADR-0034): `observe_grids` and the `goal` study solve the ASME procedure's equation for the observed order by bisection; it has exactly one positive solution or the values do not converge | Implemented, tested against exact power laws on 400 random mesh triples and the procedure's own worked examples. Oscillating values still get no verdict. Proposed; awaiting the owner's acceptance |
| Benefit in real research use | Not measured (phase M0) |

What was actually run or read from its source, and what was carried over unverified, is separated in [VERIFICATION.md](VERIFICATION.md). No performance or productivity claim is made without a measurement.

## Roadmap

The first step is a measurement, not software. **M0** tests whether keeping notes in this form pays for itself over two weeks of real work. Then come the note checker (**M1**), the index and search (**M2**) and context bundles (**M3**). The evidence SDK follows its own phases **P0–P8**. Techniques that only matter at scale, such as compressed graphs, approximate nearest-neighbour search and a native core, are [deferred](memory/04_deferred.md) until a measurement calls for them.

Details, acceptance tests and stop criteria are in [ROADMAP.md](ROADMAP.md).

## Repository layout

```text
YKN/
├── memory/         axiomatic notes, capture habit, store and retrieval
├── provenance/     citations, contracts, catalog, evidence, tracing
├── standards/      SSS rules and the rule index
├── architecture/   repository layout, SDK design, data model, threat model
├── decisions/      architecture decision records (ADR)
├── agents/         discovery and workflow for coding agents
├── research/       related work, experiment protocol, publication plan
├── adoption/       migration procedure and case studies
├── templates/      pyproject, CI, record and prompt templates
├── schemas/        JSON schemas and example records
├── src/ykn/        the installable package (_core, citations, contracts, catalog, evidence, tracing, memory, adapters, reporting, experimental, cli)
├── tests/          unit, integration and architecture tests of the package
├── formal/         Lean recurrence theorem and axiom checks (run `lake build` here)
├── benchmarks/     catalog scale, decorator overhead, tracing and revalidation
├── examples/       a ten-minute demo project (examples/demo/) and a small note store (examples/notes/)
└── tools/          consistency checker
```

## Documentation

The design documents are currently written in Turkish. Identifiers, field names, enumeration values, schemas and code are in English throughout. [AGENTS.md](AGENTS.md) is the entry point for coding agents and maps each task to the documents it needs.

<details>
<summary>Index of all documents (50)</summary>

| Document | Contents |
|---|---|
| [AGENTS.md](AGENTS.md) | Agent rules, task-to-document map, stop conditions |
| [ROADMAP.md](ROADMAP.md) | Phases, work packages, gates, stop criteria, risks |
| [GLOSSARY.md](GLOSSARY.md) | Terms and their English equivalents |
| [CHANGELOG.md](CHANGELOG.md) | Changes between versions |
| [VERIFICATION.md](VERIFICATION.md) | Verification log |
| [REFERENCES.md](REFERENCES.md) | Sources and their review status |
| [CONTRIBUTING.md](CONTRIBUTING.md) | Contribution guide |
| [SECURITY.md](SECURITY.md) | Reporting a vulnerability |
| [memory/01_axiomatic_notes.md](memory/01_axiomatic_notes.md) | Note kinds, six memory rules, derived standing |
| [memory/02_capture.md](memory/02_capture.md) | When to write a note, sessions, the first measurement |
| [memory/03_store_and_retrieval.md](memory/03_store_and_retrieval.md) | Files and index, exact and approximate paths, context bundles |
| [memory/04_deferred.md](memory/04_deferred.md) | Deferred techniques and the conditions that reopen them |
| [architecture/01_repository.md](architecture/01_repository.md) | Repository layout, dependency layers |
| [architecture/02_sdk_design.md](architecture/02_sdk_design.md) | Component contracts, CLI, policies |
| [architecture/03_data_model.md](architecture/03_data_model.md) | Identifiers, enumerations, state machines, diagnostic codes |
| [architecture/04_threat_model.md](architecture/04_threat_model.md) | Assets, trust boundaries, threats and mitigations |
| [decisions/README.md](decisions/README.md) | ADR index |
| [decisions/ADR-0001-name-and-license.md](decisions/ADR-0001-name-and-license.md) | Package name and license |
| [decisions/ADR-0002-integration-modes.md](decisions/ADR-0002-integration-modes.md) | Three integration modes |
| [decisions/ADR-0003-catalog-storage.md](decisions/ADR-0003-catalog-storage.md) | Where the catalog is stored |
| [decisions/ADR-0004-canonical-json.md](decisions/ADR-0004-canonical-json.md) | Canonical JSON profile |
| [decisions/ADR-0005-python-support.md](decisions/ADR-0005-python-support.md) | Python support matrix |
| [decisions/ADR-0006-build-backend.md](decisions/ADR-0006-build-backend.md) | Build backend |
| [decisions/ADR-0007-product-scope.md](decisions/ADR-0007-product-scope.md) | Product name (YKN) and the three layers |
| [decisions/ADR-0008-notes-as-files.md](decisions/ADR-0008-notes-as-files.md) | Notes are files; the index is derived |
| [decisions/ADR-0009-python-first.md](decisions/ADR-0009-python-first.md) | Original Python note implementation |
| [decisions/ADR-0010-native-workspace.md](decisions/ADR-0010-native-workspace.md) | Rust workspace, separate wheel and Uncertis |
| [decisions/ADR-0012-p4-stop-threshold.md](decisions/ADR-0012-p4-stop-threshold.md) | Numeric stop threshold for P4.2 impact analysis |
| [decisions/ADR-0013-condition-solver.md](decisions/ADR-0013-condition-solver.md) | Quantitative condition constraints and the optional z3 solver (accepted) |
| [decisions/ADR-0014-quantity-identity.md](decisions/ADR-0014-quantity-identity.md) | Constraint variables are identified by their declared quantity, not their name (accepted) |
| [decisions/ADR-0015-verification-coverage.md](decisions/ADR-0015-verification-coverage.md) | Scientific verification coverage: scenarios of a claim's target scope by evidence form, `ykn verification` (accepted) |
| [decisions/ADR-0016-mutation-adequacy.md](decisions/ADR-0016-mutation-adequacy.md) | Test adequacy by mutating a method in a copy of the project, `ykn verification adequacy` (accepted) |
| [decisions/ADR-0017-trace-package-versions.md](decisions/ADR-0017-trace-package-versions.md) | Versions of imported distributions in run traces, compared by `trace diff` (proposed, not implemented: needs the owner's call on the tracing layer's `importlib` ban) |
| [decisions/ADR-0044-dependence-graph.md](decisions/ADR-0044-dependence-graph.md) | The graph of a project: what rests on what, and what is shown of it (proposed and implemented) |
| [decisions/ADR-0043-first-claim.md](decisions/ADR-0043-first-claim.md) | The way to a first claim: `ykn start` and `ykn test` (proposed and implemented) |
| [decisions/ADR-0042-decimals-in-scopes.md](decisions/ADR-0042-decimals-in-scopes.md) | Decimals in scopes: written as `0.1`, kept as `"0.1"`, compared exactly (proposed and implemented) |
| [decisions/ADR-0041-claims-name-their-cases.md](decisions/ADR-0041-claims-name-their-cases.md) | A claim says for which cases it holds, or no test shows it (proposed and implemented) |
| [decisions/ADR-0040-extrapolated-limit.md](decisions/ADR-0040-extrapolated-limit.md) | The limit of a convergence study and how sure it is (proposed and implemented) |
| [decisions/ADR-0039-stochastic-arithmetic.md](decisions/ADR-0039-stochastic-arithmetic.md) | A lower bound on the significant digits of Monte Carlo arithmetic (proposed and implemented) |
| [decisions/ADR-0038-confidence-level.md](decisions/ADR-0038-confidence-level.md) | A level of confidence and a stated error distribution for validation against measurements (proposed and implemented) |
| [decisions/ADR-0037-run-manifest.md](decisions/ADR-0037-run-manifest.md) | What a recorded run did with every marked test (proposed and implemented) |
| [decisions/ADR-0036-mend-first.md](decisions/ADR-0036-mend-first.md) | The plan mends records that passed and do not count before it asks for new evidence (proposed and implemented) |
| [decisions/ADR-0035-cover-study.md](decisions/ADR-0035-cover-study.md) | A claim over a range from points and a declared bound on the slopes (proposed and implemented) |
| [decisions/ADR-0034-varying-refinement.md](decisions/ADR-0034-varying-refinement.md) | Three grids with two different refinement ratios (proposed and implemented) |
| [decisions/ADR-0033-tested-ranges.md](decisions/ADR-0033-tested-ranges.md) | A test covers the values it ran: no range in the scope of an independent test (proposed and implemented) |
| [decisions/ADR-0032-joined-support.md](decisions/ADR-0032-joined-support.md) | A claim is supported when every part of its target is shown (proposed and implemented; changes ADR-0015's rule that records are never joined) |
| [decisions/ADR-0031-test-skeletons.md](decisions/ADR-0031-test-skeletons.md) | Test skeletons compiled from the evidence gaps of a claim, and plans that lead to a supported claim (proposed and implemented) |
| [decisions/ADR-0030-assurance-case.md](decisions/ADR-0030-assurance-case.md) | Recorded doubts about claims and the assurance case generated from the audit (proposed and implemented) |
| [decisions/ADR-0029-composition.md](decisions/ADR-0029-composition.md) | Assume-guarantee composition: from supported component claims to a claim about the whole (proposed and implemented) |
| [decisions/ADR-0028-log-checkpoints.md](decisions/ADR-0028-log-checkpoints.md) | A failure cannot be erased: raw runs, edited tests, checkpoints and heads of the evidence log (proposed and implemented) |
| [decisions/ADR-0027-monitoring.md](decisions/ADR-0027-monitoring.md) | Monitoring of a model in use: change detection, anytime-valid interval, expiry (proposed and implemented) |
| [decisions/ADR-0026-goal-oriented.md](decisions/ADR-0026-goal-oriented.md) | Adjoint identity, Taylor remainders and error estimates of a goal quantity (proposed and implemented) |
| [decisions/ADR-0025-rechecked-certificates.md](decisions/ADR-0025-rechecked-certificates.md) | Certificates of single numerical results, rechecked by the audit in exact arithmetic (proposed and implemented) |
| [decisions/ADR-0024-falsification.md](decisions/ADR-0024-falsification.md) | Search of a box for a counterexample, replayed by the audit; exact bound on the failure rate (proposed and implemented) |
| [decisions/ADR-0023-common-causes.md](decisions/ADR-0023-common-causes.md) | Independence of oracles: stated shared dependencies, single points of failure by minimal cut sets, withdrawn assumptions, `diversity` study (proposed and implemented) |
| [decisions/ADR-0022-refuting-failures.md](decisions/ADR-0022-refuting-failures.md) | A failing record inside the claim scope refutes the claim even when it covers one point of it (proposed and implemented) |
| [decisions/ADR-0021-scoped-assurance.md](decisions/ADR-0021-scoped-assurance.md) | Assurance judged over the claim scope by an exact union of record scopes; declared independence for V&V 20 and NEES, verdict `conditional` and `SE4016` (proposed and implemented) |
| [decisions/ADR-0020-assurance-profile.md](decisions/ADR-0020-assurance-profile.md) | Thirteen reliability studies recomputed by the audit and an eight-dimension assurance profile beside the V&V ladder (proposed and implemented) |
| [decisions/ADR-0019-modern-vv.md](decisions/ADR-0019-modern-vv.md) | Least-squares GCI on four or more grids and validation against measurements (ASME V&V 20 comparison error, area metric); `validated` needs a verified validation study (proposed and implemented) |
| [decisions/ADR-0018-order-verification.md](decisions/ADR-0018-order-verification.md) | Order of accuracy (exact and manufactured solutions), three-grid GCI and manufactured-universe coverage recomputed by the audit; verification level per claim (proposed and implemented) |
| [standards/00_rule_index.md](standards/00_rule_index.md) | All SSS rules |
| [standards/01_python.md](standards/01_python.md) | Code and API |
| [standards/02_numerics.md](standards/02_numerics.md) | Numerical mathematics |
| [standards/03_testing_vv.md](standards/03_testing_vv.md) | Testing, verification, validation |
| [standards/04_release_security.md](standards/04_release_security.md) | Packaging, CI, releases, security |
| [standards/05_docs_governance.md](standards/05_docs_governance.md) | Documentation, ADRs, data, governance |
| [provenance/01_citations.md](provenance/01_citations.md) | Decorator and citation layer |
| [provenance/02_contracts.md](provenance/02_contracts.md) | Method contracts, three-valued logic |
| [provenance/03_registry.md](provenance/03_registry.md) | Static scanning, catalog, queries |
| [provenance/04_evidence.md](provenance/04_evidence.md) | Claims, evidence, scope algebra |
| [provenance/05_tracing.md](provenance/05_tracing.md) | Output-specific lineage |
| [provenance/06_quantitative.md](provenance/06_quantitative.md) | Certified error bounds (research) |
| [provenance/07_revalidation.md](provenance/07_revalidation.md) | Invalidation and revalidation (research) |
| [provenance/08_interop.md](provenance/08_interop.md) | PROV, RO-Crate, CFF, reports |
| [agents/01_discovery.md](agents/01_discovery.md) | Method discovery for agents |
| [agents/02_workflow.md](agents/02_workflow.md) | Roles, task loop, permissions |
| [agents/skills/ykn/SKILL.md](agents/skills/ykn/SKILL.md) | Agent skill: the Recall, Reason, Plan, Execute, Verify, Capture loop over existing commands; writes only proposals |
| [research/01_related_work.md](research/01_related_work.md) | Related work, hypotheses, search protocol |
| [research/02_experiments.md](research/02_experiments.md) | Experiments E1–E5 |
| [research/03_paper.md](research/03_paper.md) | Publication targets and claim register |
| [research/04_literature_2026-12.md](research/04_literature_2026-12.md) | December 2026 survey: what worked and what did not in provenance, verification and agent tools; what YKN took from it |
| [sources/README.md](sources/README.md) | Local archive of the cited sources: manifest with URL, sections read and SHA-256; the files stay out of the repository (`python tools/sources.py verify`) |
| [research/05_blind_experiment_protocol.md](research/05_blind_experiment_protocol.md) | Protocol for a paired, repeated, blind study with at least 100 new questions (not run) |
| [research/06_assurance_baseline_2026-12.md](research/06_assurance_baseline_2026-12.md) | Baseline review of the Scientific Assurance Roadmap package (SA-WP00–SA-WP10) against commit 76004f8 |
| [adoption/00_first_steps.md](adoption/00_first_steps.md) | The first claim, from installing to CI |
| [adoption/01_migration.md](adoption/01_migration.md) | Migrating an existing library |
| [adoption/02_case_studies.md](adoption/02_case_studies.md) | Four scientific case studies |
| [adoption/uncertis_trace.md](adoption/uncertis_trace.md) | Trace and impact pilot on a real Uncertis computation |
| [adoption/uncertis_verification_protocol.md](adoption/uncertis_verification_protocol.md) | Verification coverage and mutation pilot on Uncertis: protocol fixed before the results |
| [adoption/uncertis_verification_results.md](adoption/uncertis_verification_results.md) | Results of that pilot (not independent) |
| [templates/01_bootstrap.md](templates/01_bootstrap.md) | `pyproject.toml`, CI, first tests |
| [templates/02_records.md](templates/02_records.md) | ADR, RFC, PR and delivery templates |
| [templates/03_agent_prompts.md](templates/03_agent_prompts.md) | Six agent prompts |
| [templates/04_evidence_ci.md](templates/04_evidence_ci.md) | GitHub Actions jobs that record evidence, close the log and refuse a branch that loses a record |

</details>

## Contributing

Bug reports, rule proposals and corrections are welcome; see [CONTRIBUTING.md](CONTRIBUTING.md). Report security issues through the channel described in [SECURITY.md](SECURITY.md).

## Citation and license

Citation metadata is in [CITATION.cff](CITATION.cff); GitHub shows it as "Cite this repository". YKN is released under the [BSD 3-Clause License](LICENSE).
