<p align="center">
  <img src="assets/banner.svg" alt="YKN: You Know Nothing" width="100%">
</p>

<p align="center">
  <b>What has been shown about the results of your code, and for which cases.</b><br>
  Nothing unrecorded counts as known.
</p>

<p align="center">
  <a href="https://github.com/ayberkdt/YKN/actions/workflows/ci.yml"><img src="https://github.com/ayberkdt/YKN/actions/workflows/ci.yml/badge.svg" alt="CI"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-BSD--3--Clause-blue.svg" alt="License: BSD-3-Clause"></a>
  <img src="https://img.shields.io/badge/python-3.11%2B-blue.svg" alt="Python 3.11+">
  <a href="STATUS.md"><img src="https://img.shields.io/badge/status-pre--alpha-orange.svg" alt="Status: pre-alpha"></a>
</p>

---

A function computes something and its test passes. A year later the formula has been edited twice, and nobody can say what that test showed, for which inputs, or whether it still holds.

YKN keeps this beside the code. A **claim** is one sentence about a result, with the cases it is made for. A test shows it. YKN records which code the test ran, and stops counting the result when that code changes.

<!-- follow: example -->
```console
$ ykn test
....s                                                                    [100%]
4 passed, 1 skipped in 0.03s

Shown (2)
  E - e sin E = mean, within 1e-6 (relative)
    Shown in both cases, e = 0.5, mean = 1.0707963267948966 or 3.141592653589793.
    [orbits.kepler.eccentric_anomaly#main]
  T = 2 pi sqrt(a^3 / mu), within 1e-6 (relative)
    Shown in both cases, a = 1 or 4, mu = 1.  [orbits.kepler.period#main]

Not shown yet (1)
  at t = 0 the body is closest: a (1 - e) from the Earth, within 1e-6 (relative)
    Not shown yet.  [orbits.kepler.position#main]
    next: write what is still ... in tests/test_position_claim.py

ykn graph    draws what rests on what
```

The same package as `ykn graph` draws it, with each result to the left of what it rests on:

<p align="center">
  <img src="assets/orbits.svg" alt="Eight functions from left to right. coverage rests on altitude and horizon; altitude and speed rest on position; position rests on eccentric_anomaly and mean_motion; mean_motion rests on period. eccentric_anomaly and period are shown, position is not shown yet, the others have no claim.">
</p>

A check mark is a claim that is shown, a dashed ring one that is not shown yet. The dot has no claim, but a test reaches it. An empty ring has neither.

## Try it

With Python 3.11 or newer and Git:

```sh
python -m pip install pytest "git+https://github.com/ayberkdt/YKN"    # not on PyPI yet
git clone https://github.com/ayberkdt/YKN
cd YKN/examples/orbits
ykn test
ykn graph --output graph.html    # a page to open in a browser
```

[The example](examples/orbits/README.md) has two short files of code and is there to be completed and broken.

## Your own project

There is nothing to set up first, and your code is not changed. In the root of the project:

1. `ykn graph` draws what rests on what and names good functions to begin with. It reads the source and runs nothing.
2. `ykn start` asks three things about one function: what should be true of its result, for which inputs, and how close. It writes the claim and a test for it, in files of their own.
3. `ykn test` runs the tests of the claims and says what is shown, what is not yet, and the next step for each gap.

In the test that `ykn start` writes, `...` stands where the expected values go. They are yours to fill in: from a calculation by hand, a book, another program or a measurement. A value taken from the code itself would show nothing.

When what you say is a formula, it can be shown for a whole range instead of a few values, and nothing is left to fill in: `ykn start period --says "T = 2*pi*sqrt(a^3/mu)" --for a=6500..42164`. YKN reads the source of the function, derives the formula from it in exact algebra and bounds the rounding of floats between the two ends ([ADR-0052](decisions/ADR-0052-formula-study.md)).

In CI, `ykn test` fails when a test does or when a record speaks against a claim, and `ykn test --strict` also when a claim is not shown yet. On GitHub it is one step, `uses: ayberkdt/YKN@main`: the report stands on the page of the run, and each gap as a remark beside its function.

[First steps](docs/first_steps.md) goes through all of this ([Türkçe](adoption/00_first_steps.md)).

## What this adds to a passing test

- **It names its cases.** With `a**2` in the place of `a**3`, the period is still right at `a = 1`. A claim shown for `a = 1` says so, and says nothing of `a = 4`.
- **It goes stale.** When the function, a helper that it calls or a constant that it uses changes, the old result no longer counts until the test has run again.
- **A failure stays.** It speaks against the claim until the same test passes, the code changes or somebody withdraws it with a reason. Deleting the record does not help.
- **Gaps are said.** A skipped test, a missing expected value or a case that nobody ran is listed with what to do about it.

Shown does not mean true. It means that in the cases named, the code agreed with the value that you gave. An expected value that is wrong, or that shares the mistake of the code, goes unnoticed.

## What else it can do

| To | Use |
|---|---|
| Show more than single values: an order of convergence, an error bound, a coverage rate, the digits that survive rounding | Studies whose numbers the audit computes again: `observe_order`, `observe_validation`, `observe_study`, `cover`, `falsify` ([evidence](provenance/04_evidence.md)) |
| Read what speaks for a claim, and what against it | `ykn verification case --claim ID --output case.html` |
| Read a function as a formula, compare it with the one in a paper, and bound the rounding of floats | `ykn read` ([your code as a formula](docs/reading_code.md)) |
| Check whether functions compute the formulas in their docstrings | `ykn docs`, for one function or the whole project ([how](docs/reading_code.md#is-it-the-formula-in-its-docstring)) |
| Find places where the code contradicts itself, such as a copied line in which one name was not changed | `ykn slips` ([how](docs/reading_code.md#where-there-is-no-formula)) |
| Find out which assumptions a formula needs, and what it becomes without them | `ykn theory` ([below](#which-assumptions-a-result-needs)) |
| Go from a function to the laws behind it, or from an assumption to all that falls with it | `ykn why`, `ykn impact` |
| Find out whether the tests would notice a wrong formula | `ykn verification adequacy` ([demo](examples/demo/README.md)) |
| Check that cited sources exist and say which equation comes from where | `ykn check --offline`, `ykn refs verify --online` ([citations](provenance/01_citations.md)) |
| Know what one output of a computation came from | `ykn trace` ([tracing](provenance/05_tracing.md)) |
| Hand a reader the claims, assumptions and gaps of a paper | `ykn export --format paper` ([export](provenance/08_interop.md)) |
| Record evidence in CI that nobody can rewrite unseen | [GitHub Actions template](templates/04_evidence_ci.md) |
| See above each function what is shown of it, and under the pointer its formula | `ykn lsp`, a language server ([connections](docs/connections.md)) |
| Let a coding agent ask before it answers | `ykn mcp`, twelve tools that only read ([connections](docs/connections.md)); [agent skill](agents/skills/ykn/SKILL.md), [AGENTS.md](AGENTS.md) |

## Is it the formula of the paper?

The paper has one line, the program another, and a test at three points says little about the rest. `ykn read` reads the source, runs nothing, and writes down what a function computes. NumPy comes out in the vectors of a book:

<!-- follow: example -->
```python
# src/orbits/space.py
import numpy as np


def eccentricity(r, v, mu):
    h = np.cross(r, v)
    e = np.cross(v, h) / mu - r / np.linalg.norm(r)
    return e
```

```console
$ ykn read eccentricity --shape r=3,v=3
orbits.space.eccentricity(r, v, mu)
  src/orbits/space.py:5, read without running it

  h = cross(r, v)
  e = cross(v, h)/mu - r/norm(r)
...
$ ykn read eccentricity --shape r=3,v=3 --is "e = ((dot(v, v) - mu/norm(r))*r - dot(r, v)*v)/mu"
...
  the same as e = ((dot(v, v) - mu/norm(r))*r - dot(r, v)*v)/mu, by exact algebra
    both mean something only while mu != 0 and norm(r) != 0
```

*The same* means derived, not tried at some points. Where the two differ, the answer is a point with both values, and for a vector which of its numbers is wrong. `--from` adds a bound for the rounding of floats that holds everywhere between two ends of a range. More in [your code as a formula](docs/reading_code.md).

## Is it the formula in its docstring?

A scientific library often has the formula of the paper above the code that is to compute it. `ykn docs` reads it there, as LaTeX or as plain text, and compares it with the code. There is nothing to set up, and nothing is run:

<!-- follow: example -->
```python
# src/orbits/drag.py
def drag(rho, v, A, C_d=2.2):
    """Drag on a satellite: F = 1/2 rho v^2 C_d A."""
    return rho * v**2 * C_d * A
```

```console
$ ykn docs drag
orbits.drag.drag
  src/orbits/drag.py:2, read without running it

  line 3: F = 1/2 rho v^2 C_d A
    the code: drag = rho*v^2*C_d*A
...
    the code gives 2 times the formula, at every input
...
```

Without a name it goes through the whole project. It does not say which of the two is wrong, and what it could not compare it lists with the reason. In six published packages it looked at 1,100 functions with a formula: 570 compute it, 121 do so in part, and in 22 the docstring says something else than the code ([V-190](VERIFICATION.md)).

Those six write a formula above nearly every function, and `ykn docs` was made on them. Elsewhere it says less: in 200 packages that it had never seen it could compare 7% of the formulas, and said *differs* three times, once rightly ([how it was measured](research/11_second_measurement_results.md)). Read a *differs* as a question.

## Does the code contradict itself?

Most functions have no formula that they could be compared with. Some mistakes show without one: a line was copied, and a name in it was not changed.

<!-- follow: example -->
```python
# src/orbits/transfer.py
import math


def speeds(r1, r2, a, mu):
    v1 = math.sqrt(mu * (2 / r1 - 1 / a))
    v2 = math.sqrt(mu * (2 / r1 - 1 / a))
    return v1, v2
```

```console
$ ykn slips
src/orbits/transfer.py:7  orbits.transfer.speeds
  v1 = math.sqrt(mu * (2 / r1 - 1 / a)); v2 = math.sqrt(mu * (2 / r1 - 1 / a))
  r1 stands in both, and there is r2 (left-over)

1 question about 4 files; which name is right only the author knows
where it is meant so, end the line with the comment  # ykn: meant
```

Two arguments in each other's place, two branches that do the same and the variable of a loop that has ended are asked about as well ([all ten questions](docs/reading_code.md#where-there-is-no-formula)). In the same 200 packages 100 of its questions were mixed with 50 other lines of the same files and given to a reader, an AI agent that did not know of `ykn`. Behind 26 of the questions was a real mistake, behind 40 something harmless that nobody can have meant. In the other lines the reader found no mistake.

What it does not see is most of what goes wrong. Of 59 mistakes that people had found and corrected in these packages it asked about one, by a rule that has been narrowed since, and `ykn docs` saw none. A wrong sign or a forgotten factor shows only to somebody who has written down what should come out. That is what claims and their tests are for.

## Which assumptions a result needs

The formula in the code rests on assumptions too: point masses, circles, a small angle. `ykn theory` keeps them in a file with the results that should follow, and answers in exact algebra. For Kepler's third law with two masses:

<!-- follow: clone -->
```console
$ ykn theory needs examples/theories/two_bodies.theory.toml kepler
kepler: w^2*a^3 = G*(m1 + m2)
  from gravity, reaction, circle_1, circle_2
  needed: gravity (law): F1 = G*m1*m2/a^2
      without it: with G = 2, a = 3/2, m1 = 6, m2 = 3, w = 1 the left side is 27/8 and the right
      side 18
      when it is off by delta, left - right of the result is a^2*(m1 + m2)*delta/(m1*m2)
      with oblate instead: F1 = G*m1*m2/a^2*(1 + 3/2*J2*(R/a)^2): the result does NOT follow
        it becomes w^2*a^3 = G*(m1 + m2) + 3/2*G*J2*R^2*(m1 + m2)/a^2
...
```

Nothing here is estimated. The derivation is an identity that is multiplied out, the numbers satisfy every other assumption and break the result, and the correction holds whatever `delta` is. From the same file, `ykn theory laws` lists what else follows between chosen quantities, `missing` what would close the gap when a result does not follow, and `constant` what stays constant in time. `page` draws a theory for people, and `lean` writes its derivations as theorems for a second program to check.

Vectors and fields are written as in a book: `r'' = -mu*r/norm(r)^3`, `div(E) = rho/eps`, `curl(B) = mu*(J + eps*E')`. There are examples for [a satellite](examples/theories/satellite.theory.toml), [a flyby](examples/theories/flyby.theory.toml), [Maxwell's equations](examples/theories/maxwell.theory.toml), [a fluid](examples/theories/ideal_fluid.theory.toml), [a solitary wave](examples/theories/solitary_wave.theory.toml) and [a quantum particle](examples/theories/quantum_wave.theory.toml).

A theory can also name the functions that compute its quantities. Then `ykn theory code` derives what they return, `ykn why speed` goes back from a function to the laws behind it, and `ykn impact` lists the results, functions and claims that fall with an assumption, as in [the example](examples/orbits/README.md).

It knows algebra, and of roots, angles and exponentials how sums and multiples behave. It does not say whether an assumption is true of nature, or whether a law that it finds is new. This part is experimental; the [guide](docs/theories.md) says more ([Türkçe](adoption/03_theories.md)). The first theories of a real project are [forty-nine theorems of Uncertis](adoption/uncertis_theories.md), proved there in Lean before.

## Research notes

What a test cannot show can be written down as well: assumptions, definitions, results and failed attempts. A note is a small Markdown file that names every note it rests on, pinned to a revision. In a clone of this repository:

```console
$ ykn why example.stats.normal_interval --store examples/notes
example.stats.normal_interval@1: incomplete
reasons:
  - example.stats.normal_interval@1: gap: Normality of m is assumed for the n in use; no convergence rate is shown.
footprint:
 axioms:
   - example.stats.iid_sample@1
...
$ ykn impact example.stats.iid_sample --store examples/notes
example.stats.iid_sample: 3 dependent note(s) to recheck
  - example.stats.mean_unbiased@1  grounded
  - example.stats.mean_variance@1  grounded
  - example.stats.normal_interval@1  incomplete
...
```

A gap is recorded and every note built on it inherits it. Whether a note is `grounded`, `incomplete` or `stale` is computed each time and stored nowhere. `grounded` means that the chain is complete and current; whether the statement is right is a separate question, answered by evidence. The format is described in [`memory/`](memory/01_axiomatic_notes.md), and the optional [Rust workspace](native/README.md) keeps larger stores in SQLite (`ykn memory`).

## Status

YKN is pre-alpha. It has one author, no independent review and no release yet, and whether it pays for itself in real research has not been measured. It keeps [claims about itself](claims): functions that its verdicts rest on are compared with published tables, closed forms and SciPy on every change. [STATUS.md](STATUS.md) begins with a short table of what there is and how far each part was tried; then it lists every component with how it was tested and what was not, [VERIFICATION.md](VERIFICATION.md) the runs behind that, and [ROADMAP.md](ROADMAP.md) what comes next.

## Documentation

| Guide | |
|---|---|
| [First steps](docs/first_steps.md) | The first claim, from installing to CI ([Türkçe](adoption/00_first_steps.md)) |
| [Your code as a formula](docs/reading_code.md) | What a function computes, whether it is the formula of the paper, and how far floats stray ([Türkçe](adoption/05_reading_code.md)) |
| [Theories](docs/theories.md) | Which assumptions a result rests on, what else follows and what is missing ([Türkçe](adoption/03_theories.md)) |
| [Connections](docs/connections.md) | The same answers for an agent, in an editor and on GitHub ([Türkçe](adoption/04_connections.md)) |
| [How it works](docs/how_it_works.md) | Which parts an answer goes through, who checks it again, what is taken for granted, and what each command runs and writes ([in full, Türkçe](architecture/01_repository.md)) |

The design documents are in Turkish; identifiers, schemas, code and output are in English. The three layers share [one data model](architecture/03_data_model.md):

| Layer | Question it answers | Where |
|---|---|---|
| **Memory** | What do we know, what does it rest on, what was tried? | [`memory/`](memory/01_axiomatic_notes.md) |
| **Evidence** | In which version and scope is this claim supported? | [`provenance/`](provenance/04_evidence.md) |
| **Standard (SSS)** | How is scientific Python code written and checked? | [`standards/`](standards/00_rule_index.md) |

<details>
<summary>Index of all documents</summary>

| Document | Contents |
|---|---|
| [AGENTS.md](AGENTS.md) | Agent rules, task-to-document map, stop conditions |
| [STATUS.md](STATUS.md) | Every component, how it was tested and what was not tried |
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
| [architecture/01_repository.md](architecture/01_repository.md) | The chain from an assumption to a claim, layers, what runs and writes, directories |
| [architecture/02_sdk_design.md](architecture/02_sdk_design.md) | The public surface: Python, commands, answers, settings, storage, policies |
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
| [decisions/ADR-0011-linked-workspaces.md](decisions/ADR-0011-linked-workspaces.md) | Queries that follow pinned dependencies into other projects |
| [decisions/ADR-0012-p4-stop-threshold.md](decisions/ADR-0012-p4-stop-threshold.md) | Numeric stop threshold for P4.2 impact analysis |
| [decisions/ADR-0013-condition-solver.md](decisions/ADR-0013-condition-solver.md) | Quantitative condition constraints and the optional z3 solver (accepted) |
| [decisions/ADR-0014-quantity-identity.md](decisions/ADR-0014-quantity-identity.md) | Constraint variables are identified by their declared quantity, not their name (accepted) |
| [decisions/ADR-0015-verification-coverage.md](decisions/ADR-0015-verification-coverage.md) | Scientific verification coverage: scenarios of a claim's target scope by evidence form, `ykn verification` (accepted) |
| [decisions/ADR-0016-mutation-adequacy.md](decisions/ADR-0016-mutation-adequacy.md) | Test adequacy by mutating a method in a copy of the project, `ykn verification adequacy` (accepted) |
| [decisions/ADR-0017-trace-package-versions.md](decisions/ADR-0017-trace-package-versions.md) | Versions of imported distributions in run traces, compared by `trace diff` (proposed, not implemented: needs the owner's call on the tracing layer's `importlib` ban) |
| [decisions/ADR-0057-slips.md](decisions/ADR-0057-slips.md) | Ask about places where the code contradicts itself, such as a copied line in which one name was not changed (proposed and implemented) |
| [decisions/ADR-0056-reading-in-part.md](decisions/ADR-0056-reading-in-part.md) | Leave what cannot be read of a function under its own name and read the rest (proposed and implemented) |
| [decisions/ADR-0055-docstring-formulas.md](decisions/ADR-0055-docstring-formulas.md) | Compare the formula in a docstring with what the code below it computes (proposed and implemented) |
| [decisions/ADR-0054-vectors-and-fields.md](decisions/ADR-0054-vectors-and-fields.md) | Theories about vectors and fields: `dot`, `cross`, `grad`, `div`, `curl`, and what a field does not lose (proposed and implemented) |
| [decisions/ADR-0053-connections.md](decisions/ADR-0053-connections.md) | `ykn mcp` for agents, `ykn lsp` for editors and an action for GitHub, all of them reading what the commands say (proposed and implemented) |
| [decisions/ADR-0052-formula-study.md](decisions/ADR-0052-formula-study.md) | Show a claim for a whole range by reading the source, and let the audit prove it again (proposed and implemented) |
| [decisions/ADR-0051-theory-code-chain.md](decisions/ADR-0051-theory-code-chain.md) | Derive what a function computes from a theory, and follow every record from assumption to claim (proposed and implemented) |
| [decisions/ADR-0050-reading-code.md](decisions/ADR-0050-reading-code.md) | Read a function as a formula, compare it with a paper's, bound its rounding error (proposed and implemented) |
| [decisions/ADR-0049-rounding-bounds.md](decisions/ADR-0049-rounding-bounds.md) | How far the floats of a computation can be from its exact value: a proven bound (proposed and implemented) |
| [decisions/ADR-0048-commands-package.md](decisions/ADR-0048-commands-package.md) | One module for each command, read only when it is asked for (proposed and implemented) |
| [decisions/ADR-0047-new-results.md](decisions/ADR-0047-new-results.md) | What else follows from the same assumptions, and what is missing (proposed and implemented) |
| [decisions/ADR-0046-lean-export.md](decisions/ADR-0046-lean-export.md) | Derivations as Lean theorems (proposed and implemented) |
| [decisions/ADR-0045-theories.md](decisions/ADR-0045-theories.md) | Theories: which assumptions a result needs, and what happens without them (proposed and implemented) |
| [decisions/ADR-0044-dependence-graph.md](decisions/ADR-0044-dependence-graph.md) | The graph of a project: what rests on what, and what is shown of it (accepted and implemented) |
| [decisions/ADR-0043-first-claim.md](decisions/ADR-0043-first-claim.md) | The way to a first claim: `ykn start` and `ykn test` (accepted and implemented) |
| [decisions/ADR-0042-decimals-in-scopes.md](decisions/ADR-0042-decimals-in-scopes.md) | Decimals in scopes: written as `0.1`, kept as `"0.1"`, compared exactly (accepted and implemented) |
| [decisions/ADR-0041-claims-name-their-cases.md](decisions/ADR-0041-claims-name-their-cases.md) | A claim says for which cases it holds, or no test shows it (accepted and implemented) |
| [decisions/ADR-0040-extrapolated-limit.md](decisions/ADR-0040-extrapolated-limit.md) | The limit of a convergence study and how sure it is (accepted and implemented) |
| [decisions/ADR-0039-stochastic-arithmetic.md](decisions/ADR-0039-stochastic-arithmetic.md) | A lower bound on the significant digits of Monte Carlo arithmetic (accepted and implemented) |
| [decisions/ADR-0038-confidence-level.md](decisions/ADR-0038-confidence-level.md) | A level of confidence and a stated error distribution for validation against measurements (accepted and implemented) |
| [decisions/ADR-0037-run-manifest.md](decisions/ADR-0037-run-manifest.md) | What a recorded run did with every marked test (accepted and implemented) |
| [decisions/ADR-0036-mend-first.md](decisions/ADR-0036-mend-first.md) | The plan mends records that passed and do not count before it asks for new evidence (accepted and implemented) |
| [decisions/ADR-0035-cover-study.md](decisions/ADR-0035-cover-study.md) | A claim over a range from points and a declared bound on the slopes (accepted and implemented) |
| [decisions/ADR-0034-varying-refinement.md](decisions/ADR-0034-varying-refinement.md) | Three grids with two different refinement ratios (accepted and implemented) |
| [decisions/ADR-0033-tested-ranges.md](decisions/ADR-0033-tested-ranges.md) | A test covers the values it ran: no range in the scope of an independent test (accepted and implemented) |
| [decisions/ADR-0032-joined-support.md](decisions/ADR-0032-joined-support.md) | A claim is supported when every part of its target is shown (accepted and implemented; changes ADR-0015's rule that records are never joined) |
| [decisions/ADR-0031-test-skeletons.md](decisions/ADR-0031-test-skeletons.md) | Test skeletons compiled from the evidence gaps of a claim, and plans that lead to a supported claim (accepted and implemented) |
| [decisions/ADR-0030-assurance-case.md](decisions/ADR-0030-assurance-case.md) | Recorded doubts about claims and the assurance case generated from the audit (accepted and implemented) |
| [decisions/ADR-0029-composition.md](decisions/ADR-0029-composition.md) | Assume-guarantee composition: from supported component claims to a claim about the whole (accepted and implemented) |
| [decisions/ADR-0028-log-checkpoints.md](decisions/ADR-0028-log-checkpoints.md) | A failure cannot be erased: raw runs, edited tests, checkpoints and heads of the evidence log (accepted and implemented) |
| [decisions/ADR-0027-monitoring.md](decisions/ADR-0027-monitoring.md) | Monitoring of a model in use: change detection, anytime-valid interval, expiry (proposed and implemented) |
| [decisions/ADR-0026-goal-oriented.md](decisions/ADR-0026-goal-oriented.md) | Adjoint identity, Taylor remainders and error estimates of a goal quantity (accepted and implemented) |
| [decisions/ADR-0025-rechecked-certificates.md](decisions/ADR-0025-rechecked-certificates.md) | Certificates of single numerical results, rechecked by the audit in exact arithmetic (accepted and implemented) |
| [decisions/ADR-0024-falsification.md](decisions/ADR-0024-falsification.md) | Search of a box for a counterexample, replayed by the audit; exact bound on the failure rate (accepted and implemented) |
| [decisions/ADR-0023-common-causes.md](decisions/ADR-0023-common-causes.md) | Independence of oracles: stated shared dependencies, single points of failure by minimal cut sets, withdrawn assumptions, `diversity` study (accepted and implemented) |
| [decisions/ADR-0022-refuting-failures.md](decisions/ADR-0022-refuting-failures.md) | A failing record inside the claim scope refutes the claim even when it covers one point of it (accepted and implemented) |
| [decisions/ADR-0021-scoped-assurance.md](decisions/ADR-0021-scoped-assurance.md) | Assurance judged over the claim scope by an exact union of record scopes; declared independence for V&V 20 and NEES, verdict `conditional` and `SE4016` (accepted and implemented) |
| [decisions/ADR-0020-assurance-profile.md](decisions/ADR-0020-assurance-profile.md) | Thirteen reliability studies recomputed by the audit and an eight-dimension assurance profile beside the V&V ladder (accepted and implemented) |
| [decisions/ADR-0019-modern-vv.md](decisions/ADR-0019-modern-vv.md) | Least-squares GCI on four or more grids and validation against measurements (ASME V&V 20 comparison error, area metric); `validated` needs a verified validation study (accepted and implemented) |
| [decisions/ADR-0018-order-verification.md](decisions/ADR-0018-order-verification.md) | Order of accuracy (exact and manufactured solutions), three-grid GCI and manufactured-universe coverage recomputed by the audit; verification level per claim (accepted and implemented) |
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
| [research/07_real_errors_protocol.md](research/07_real_errors_protocol.md) | Agents with and without YKN on real mistakes from the history of other packages: the rule, written before the runs, and what YKN sees by itself |
| [research/08_drawn_slips_protocol.md](research/08_drawn_slips_protocol.md) | The same comparison with slips that a script puts into the code by lot: the rule, written before the runs |
| [research/09_comparison_results.md](research/09_comparison_results.md) | With YKN and without: what it saw by itself in 268 packages that it had never been tried on, and what is not measured yet |
| [research/10_second_measurement_protocol.md](research/10_second_measurement_protocol.md) | The second measurement, on 200 packages that YKN had never seen: the rule, written before the list of packages was drawn |
| [research/11_second_measurement_results.md](research/11_second_measurement_results.md) | Its results: what `ykn docs` and `ykn slips` find there, with 21 likely mistakes in published code, and what they miss |
| [docs/how_it_works.md](docs/how_it_works.md) | The parts of an answer, what checks it again, what is taken for granted |
| [docs/first_steps.md](docs/first_steps.md) | The first claim, from installing to CI |
| [docs/reading_code.md](docs/reading_code.md) | A function as a formula, compared with a paper's, with a bound on its rounding |
| [docs/theories.md](docs/theories.md) | A theory from its file to what it needs, what else follows and what is missing |
| [docs/connections.md](docs/connections.md) | Set up `ykn` for an agent, an editor and a GitHub workflow |
| [adoption/00_first_steps.md](adoption/00_first_steps.md) | First steps, in Turkish |
| [adoption/01_migration.md](adoption/01_migration.md) | Migrating an existing library |
| [adoption/02_case_studies.md](adoption/02_case_studies.md) | Four scientific case studies |
| [adoption/03_theories.md](adoption/03_theories.md) | Theories, in Turkish |
| [adoption/04_connections.md](adoption/04_connections.md) | Connections, in Turkish |
| [adoption/05_reading_code.md](adoption/05_reading_code.md) | Code as a formula, in Turkish |
| [adoption/uncertis.md](adoption/uncertis.md) | The Uncertis pilot: seven methods from the catalog to recovery |
| [adoption/uncertis_full_audit.md](adoption/uncertis_full_audit.md) | The whole test suite of Uncertis recorded and audited: 9,248 claims |
| [adoption/uncertis_theories.md](adoption/uncertis_theories.md) | Forty-nine theorems of Uncertis as theories: what they need, and what the trial found wrong in the tool |
| [adoption/uncertis_trace.md](adoption/uncertis_trace.md) | Trace and impact pilot on a real Uncertis computation |
| [adoption/uncertis_verification_protocol.md](adoption/uncertis_verification_protocol.md) | Verification coverage and mutation pilot on Uncertis: protocol fixed before the results |
| [adoption/uncertis_verification_results.md](adoption/uncertis_verification_results.md) | Results of that pilot (not independent) |
| [templates/01_bootstrap.md](templates/01_bootstrap.md) | `pyproject.toml`, CI, first tests |
| [templates/02_records.md](templates/02_records.md) | ADR, RFC, PR and delivery templates |
| [templates/03_agent_prompts.md](templates/03_agent_prompts.md) | Six agent prompts |
| [templates/04_evidence_ci.md](templates/04_evidence_ci.md) | GitHub Actions jobs that record evidence, close the log and refuse a branch that loses a record |

</details>

## Contributing

Bug reports, rule proposals and corrections are welcome; see [CONTRIBUTING.md](CONTRIBUTING.md). If your first claim did not work out, that is worth an issue too. Report security issues through the channel described in [SECURITY.md](SECURITY.md).

## Citation and license

Citation metadata is in [CITATION.cff](CITATION.cff); GitHub shows it as "Cite this repository". YKN is released under the [BSD 3-Clause License](LICENSE).
