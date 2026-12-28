---
name: ykn
description: Work on scientific Python code with YKN's catalog, evidence and research memory. Use before changing a numerical method, when asked whether a method, claim or result is supported, when choosing between methods, or when recording what was learned. Read-only commands run freely; anything that writes a record is staged for a person to review.
---

# YKN for coding agents

YKN records what scientific code claims, what it rests on and what evidence
supports it. This skill turns that into one loop:
**Recall → Reason → Plan → Execute → Verify → Capture**. Every command below
exists in the `ykn` CLI (`ykn --help`, `ykn memory --help`); none of them
imports or runs the project's code unless the row says so.

Copy this folder to `.claude/skills/ykn/` (Claude Code) or point your agent's
instructions file at it (for example an `AGENTS.md` line for Codex).

An agent that speaks the Model Context Protocol can ask through `ykn mcp`:
twelve tools that only read (what is shown, may I say this, read a function as a
formula, check docstrings, find slips, why, impact, graph, find code, check a
theory, check the code against it, draft a claim). Each answer holds the command line and its
exit code. What runs tests or writes files stays in the terminal.

## The rules that do not bend

1. **You never accept your own work.** Commands that change the record
   (`ykn memory ingest --stage`, `ykn memory sync --stage`,
   `ykn memory discover --stage`) only queue proposals. Accepting them with
   `ykn memory review ... --action accept` is a person's step. Do not run it.
   Withdrawing a failure (`ykn evidence revoke`) and closing a doubt (ADR-0030)
   are a person's steps as well.
2. **Your result is never independent evidence.** Do not write `trust:
   independently_reviewed` or `ci_attested` yourself; the audit rejects an
   unsigned `ci_attested` record (`SE4012`) and a review without a reviewer
   document (`SE4013`).
3. **A name, a docstring or a match class is not support.** `ykn scan`,
   `ykn method find` and `ykn memory discover` return candidates. Say
   "candidate" or "unreviewed" when you report them.
4. **Report the command and its exit code** with every result you state.
5. **A failure is closed by a pass.** Do not edit, skip or delete a failing
   test, its record or its raw file to make a claim `supported`: the audit keeps
   counting it until the same test passes on the same cases (ADR-0028). If the
   test is wrong, say so and why.

## Recall: what already exists

| Question | Command | Writes |
|---|---|---|
| First look at an unfamiliar repository | `ykn scan [DIR] [--output FILE]` | nothing |
| What rests on what, what is shown of it, where to begin? | `ykn graph [DIR] [--about NAME] [--json]`; to show a person, `--output FILE.html` and give them that file. A dotted line or `reached_by_tests` is a hint from the source, not evidence (ADR-0044) | nothing (`--output FILE` writes the file) |
| Is there already code for this, in words? | `ykn method search WORD...` (catalogued methods and uncatalogued functions, ranked together; `CODE` hits have no contract) | nothing |
| Is there a method for this operation? | `ykn method find --operation OP` | nothing |
| What does a method assume and guarantee? | `ykn method show METHOD_ID` | nothing |
| What was I doing, what is open? | `ykn memory resume STORE` | nothing |
| Context for a question, within a token budget | `ykn memory research STORE METHOD... --facet conditions --budget N`; if the pack has `loss`, the named limitations, equations or claims did not fit: run the `expand` requests before relying on the pack | nothing |
| Notes on a topic | `ykn search TEXT`, `ykn show NOTE_ID` | nothing |
| The theory behind a formula, for a person | `ykn theory page FILE --output FILE.html`, and give them that file | the page |

Search before writing a method (SSS-AGT-002). Start with `ykn method search`
in plain words when you do not know the operation's name; it also lists
functions that exist but were never declared. If `ykn method find` lists a
method for the same operation, extend or reuse it; a new `method_id` needs a
stated difference (assumption, precision, backend). A `CODE` hit is reused
only after its contract is declared: it has no stated conditions and no
evidence.

## Reason: what follows, what conflicts

| Question | Command |
|---|---|
| How do two methods differ? | `ykn method compare A B` (differences, no ranking) |
| Which conditions are still unknown for my case? | `ykn method questions METHOD_ID` |
| Which assumptions does a result rest on? | `ykn trace assumptions RUN OUTPUT`, `ykn method assumptions ID...` |
| Does a stated rule make two assumptions clash? | `ykn method assumptions ID... --rules RULES.json` (implies, excludes) |
| Do declared limits clash (`n >= 30` vs `n <= 10`)? | `ykn method assumptions ID...`; constraints over several variables need `pip install 'ykn[solver]'` |
| Can I drop an assumption? | `ykn method alternatives METHOD_ID --without COND` (other routes, not equivalent ones) |
| Which scenarios of a claim's target scope has some evidence covered, and how? | `ykn verification coverage [--claim ID] [--all]`; `ykn verification gaps` lists uncovered, unknown and contradicted scenarios; `ykn verification matrix` one row per claim (no case is shown by combining records; covered is not validated) |
| Why does a record not cover a scenario, and what evidence would close the gaps? | `ykn verification explain --claim ID --at NAME=VALUE` (per record, per dimension); `ykn verification plan` (investigate failures, re-run stale records, mend records that passed and do not count, run skipped tests, state missing dimensions, and only then new evidence) |
| May I state this claim as established? (ask before every definite answer) | `ykn verification assertable --claim ID [--at NAME=VALUE]`: exit 0 only for `established` or `established_here`, and never while `ykn evidence audit` reports an error (an unreadable record may be the failure at that point); use its `say` sentence, which never states more than the records show; `outside_target` means the claim says nothing there |
| What does this support rest on, and what falls if one assumption is wrong? | `ykn verification assumptions [--claim ID] [--without NAME]`: conditions, dependencies the oracle shares with the code, sets that together would hide an error. When you tag an `independent_numerical_test`, state `oracle={..., "shared_dependencies": [...]}`; `[]` says it shares nothing. `accepted-common-causes` and `withdrawn-assumptions` in `[tool.ykn]` are the owner's decisions: propose, do not edit |
| Make a first claim about a function | `ykn start FUNCTION --says "SENTENCE" --for INPUT=V1,V2 [--within 1e-6]`: writes the claim, its test and the settings, and never edits the code. The sentence and the cases are the person's to state or confirm. Fill in each `...` from a source outside the code and name that source beside it; when you have none, leave it (ADR-0043) |
| Write the test that would close a gap | `ykn verification compile --claim ID --output tests/test_gaps.py`: one skeleton per gap, skipped until written. Every `...` needs a source outside the code: a derivation, a paper, another program, a measurement. Never run the code to get `expected`; when you have no source, leave the `...` and say so. A claim over several cases is supported once each of them has its evidence, from one test that loops over them or from parametrized ones (ADR-0032) |
| Would the tests notice a wrong formula? | `ykn verification adequacy --method ID -- python -m pytest -q tests/...` (runs in a copy; `not_exercised` means the tests never call the method, `canary_inconclusive` that the raising run timed out; a survivor may be an equivalent mutant; `--sensitivity` says how large a change of a surviving float constant the tests notice) |
| Why is a claim with a passing test not supported? | `SE4025`: the claim does not say for which cases it holds. State its `scope` in the contract or the claim file, such as `{"a": {"points": [7000, 42164.5]}}`; write what is to be shown, not what the test happened to run (ADR-0041) |
| Record what a test really ran | `from ykn.evidence.pytest_plugin import observe`; `observe("n", n)` inside the marked test narrows the record's scope to the declared values it ran; when several dimensions vary together, use `observe_scenario(dimension=3, sigma=1)` (plain `observe` on two varying dimensions drops them as `unpaired`) |
| Which formula does this function compute, and is it the one of the paper? | `ykn read FUNCTION [--shape r=3]`, and `--is "FORMULA"` with the formula copied from the source you name, never rebuilt from the code. `the same` is derived in exact algebra and lists what it relies on; `not the same` comes with numbers; `not decided` is neither. Vectors: `a = -mu*r/norm(r)^3`, `dot(a, b)`, `cross(a, b)`, `y[0:3]`. Where an argument is no number it asks which one is meant: `--with mode=Mode.FAST`; take that from the call that the person has in mind, or ask. Repeat what it lists as "taken for granted" and "read for". `--from a=6500..42000` bounds the rounding of floats (ADR-0050). For a function that is "not read", `--in-part` gives the formula with a name in « » for each call that was not read; say so when you repeat it, and compare nothing with it (ADR-0056) |
| Does the code compute the formula in its docstring? | `ykn docs [FUNCTION\|CLASS\|MODULE\|FILE]`, without a name for the whole project; run it after you change a formula or its docstring. `differs` comes with an input and both values and does not say which side is wrong: show both to the person, and never change one to match the other without a source. `open` and `unread` are not agreements. An agreement holds at random inputs; repeat what "the docstring does not say what ... is in the code" lists (`rests_on`). Under "read in part" stands what was not read; what is said holds whatever that gives. It is never evidence for a claim, since the docstring is no independent source (ADR-0055) |
| Did a name stay behind when I copied a line, or are two arguments in each other's place? | `ykn slips [FILE\|DIRECTORY\|MODULE\|FUNCTION]`, on the files that you wrote or changed before you hand them over. Each finding is a question: look at the callers and at the source of the formula before you change a name, and ask the person when both are possible. `# ykn: meant` at the end of a line is the author's answer; do not add it to end a question that you did not look into. "No place ... contradicts itself" is no sign that the numbers are right (ADR-0057) |
| Does the code compute what the theory says? | Name the function in the theory (`[code.period]`, `function = "orbits.kepler.period"`, `gives = "T"`), then `ykn theory code FILE` (ADR-0051) |
| What does this function, result or claim rest on, and what falls with an assumption? | `ykn why NAME`, `ykn impact NAME [--also NAME]`, for functions, claims, assumptions and results as well as notes. What `impact` lists has to be looked at again; it is not shown to be wrong |
| Does a formula follow from stated assumptions, and which does it need? | Write them in a `*.theory.toml` (`ykn theory new FILE`), then `ykn theory check FILE`, `ykn theory needs FILE RESULT` or `ykn theory needs FILE "FORMULA"`. `follows` has a checked derivation; `does NOT follow` comes with numbers; `not shown` and `open` are not refutations. A condition that holds at one moment only, such as `A' = 0` where `A` is largest, says `momentary = true`. A vector says `vector = 3`, a quantity that depends on the place `field = true`; then `dot`, `cross`, `norm`, `grad`, `div`, `curl`, `lap` and `d(f, x)` can be used. The assumptions and their `basis` are the person's to confirm; never weaken one to make a result follow without saying so. The keys of the file are listed in `adoption/03_theories.md` (ADR-0045) |
| What else follows, or what is missing? | `ykn theory laws FILE [--among A,B]`, `ykn theory missing FILE RESULT`, `ykn theory constant FILE [--of A,B,log(m/m0)]` (functions are tried only when named; for fields it finds densities with their flow). Report a law as "follows from ... and is not stated in this file", never as new: the literature is not searched. An equation from `missing` is a candidate, not a finding (ADR-0047) |
| Can one method feed another? | `ykn method compose A B` (semantic, unit, frame, dtype, shape as declared; one failing input makes it `incompatible`; `partial` when some inputs come from elsewhere; a condition id the two define differently needs review) |
| What evidence would settle a claim? | `obligations` of each claim in `ykn evidence audit --json` |
| Is this claim supported, and under which policy? | `ykn memory explain STORE CLAIM_ID --policy release` |
| Which results rest on this record? | `ykn memory impact STORE KEY`, `ykn impact NOTE_ID` |
| Did my edit really change an output? | run the traced workflow again, then `ykn trace diff BEFORE AFTER [--repeat RUN]`; `python -m ykn.experimental revalidate confirm ...` clears flagged outputs the re-run reproduced (recorded inputs only, and only when both runs share inputs, top-level parameters, environment and declared `context`; record seeds and dataset versions with `ScientificSession(context=...)`); with `--cases FILE --tests-before JUNIT --tests-after JUNIT` it also clears claims whose registered tests all repeated their outcome |

`explain` under `release` counts only evidence with a verified attestation;
anything else is `unverified_trust` with a `trust_reason`. A condition that
`matches` a summary does not prove the analytic assumption behind it.

## Plan

`ykn workflow list`, then `ykn workflow plan TEMPLATE` gives candidate methods
per step and the assessment nodes. Nothing is run. Write acceptance
thresholds before you tune anything; changing them after seeing results is a
protocol revision.

To choose which experiment to run first, write the hypotheses with priors and
each experiment's cost and error rates in a design file, then
`python -m ykn.experimental design plan DESIGN.json --budget N`. It ranks by
expected information gain per cost and marks redundant runs. It also reports
which prior or error rate, moved by 0.1 alone or in pairs, would change
the plan. The
priors are yours; a gain is not evidence.

## Execute

Edit code as usual. Keep the mathematical core pure. If a run must be
recorded, use `ykn.tracing.ScientificSession` in the code you run; it records
only the operations you declare (`observe_calls=True` also notes catalogued
methods that ran inside them).

## Verify

| Check | Command | Runs project code |
|---|---|---|
| Run the tests of the claims and read what is shown | `ykn test` (`--strict` also fails on a claim that is not shown yet; `--json` for a program) | yes |
| Tests with an evidence record | `pytest --ykn-evidence` | yes |
| Claim support under a policy | `ykn evidence audit --policy development` | no |
| Catalog matches the code | `ykn catalog check` | no |
| Every configured offline check | `ykn doctor` | no |
| Does the code converge at its formal order? | a `convergence_study` test that calls `observe_order` (exact or manufactured solution), `observe_grids` (three grids, GCI) or, for a UQ method, `observe_coverage` with a `manufactured_universe` oracle; the audit recomputes the verdict | yes (the test) |
| Does the model agree with measurements? | an `experimental_validation` test (oracle `experimental`) that calls `observe_validation` (ASME V&V 20: `E`, `u_val`, a declared `required`, `confidence` such as 0.95 with `error_distribution` `"normal"`, `"unimodal"` or `"any"`, and `degrees_of_freedom` for an uncertainty estimated from few repetitions; ADR-0038) or `observe_area` (area metric); four or more grids: `observe_lsq_grids` (least-squares GCI) | yes (the test) |
| No exact solution, a forecast, a filter or floating point to check? | `observe_study(kind, ...)`: `metamorphic`, `invariant`, `precision`, `mca`, `crps`, `energy_score`, `nees`, `sbc`, `online_coverage`, `effectivity`, `enclosure`, `validation_set` (ADR-0020), `gauss_richardson` (ADR-0040: the limit of a quantity on four or more meshes and how sure it is; `levels`, `orders`, `confidence`, `error_bound`, and `reported="limit"` if you use the extrapolated value and not the finest one), `diversity` (ADR-0023: how often two implementations fail together); the claim's `assurance` profile in `verification coverage` shows the weak dimensions, and `assurance_scoped` judges each over the target scope (ADR-0021). `validation` and `validation_set` need `independence="declared"` or `correlations`, and `confidence` with `error_distribution`; `mca` needs `probability`, `confidence` and `distribution` (`"normal"`, or `"any"` with a `reference`; ADR-0039); `nees` needs `independence="independent_runs"` and a `run` per sample; otherwise the verdict is `conditional` (`SE4016`) | yes (the test) |
| Does the model still agree with measurements while it is used? | `observe_study("monitor", steps=[{"time": ISO, "residual": r}], sigma=..., max_bias=..., false_alarm_run=..., confidence=..., max_gap_days=..., valid_days=..., noise="sub_gaussian")` in an `experimental_validation` test (oracle `experimental`); ask the audit and the gate with `--as-of DATE`, or its end is not checked (ADR-0027) | yes (the test) |
| Do the claims of the parts give a claim about the whole pipeline? | write a composition document (`ykn-composition/1`, format in ADR-0029) under `[tool.ykn] compositions`, then `ykn verification compositions`: exit 0 only if every one holds. Each guarantee must say no more than its claim; show both to the person | yes (the document) |
| What would a sceptical reader ask about this claim? | `ykn verification case --about ID`: the argument, what it assumes, what nobody showed and what speaks against it; report its open points with the claim. To show a person what a claim depends on, write the page with `--output FILE.html` and give them that file | nothing (`--output FILE` writes the file) |
| I see a reason why the claim may be wrong although its tests pass | write it as an `open` doubt (`ykn-doubts/1`, format in ADR-0030) under `[tool.ykn] doubts` and tell the person; do not mark doubts `answered` or `accepted` yourself | yes (the doubt) |
| Was anything deleted from the evidence log? | `ykn evidence audit --expect-head DIGEST`, with a head printed earlier by `ykn evidence checkpoint` and kept outside the evidence directory; `SE4019` names what is gone, and the release notes name what could be deleted unnoticed (ADR-0028) | no |
| Is every test of a supported claim accounted for? | `ykn evidence audit`: `SE4024` names a marked test that was skipped, deselected, passed over or written and never recorded, and a test file that no recorded run has collected whole as it is now (ADR-0037). Run that test, or that file, with `--ykn-evidence`; do not remove a marker to silence the finding, and never leave a failing test out before recording | no |
| Fix the state of the log before a paper, a release or a merge | `ykn evidence checkpoint`: commit the file, give the printed head to the person | yes (a checkpoint file) |
| Is an adjoint, a gradient or an error estimate of a goal quantity right? | `observe_study("adjoint", cases=[{"u":..., "forward":..., "v":..., "adjoint":...}], tolerance=...)` with random vectors; `observe_study("taylor", value=..., derivative=..., steps=[...], tolerance=..., max_derivative_error=...)`; `observe_study("goal", levels=[{"h":..., "value":..., "estimate":...}], ...)` in a `convergence_study` (ADR-0026) | yes (the test) |
| Can one result be proved instead of tested? | `observe_study("certificate", form=..., ...)` in a `certified_numeric_bound` test (oracle `certified_bound`): `linear_system` (with an approximate `inverse`), `positive_definite`, `stability` (Lyapunov matrix), `eigenvalue`, `linear_program` (dual). Pass arrays as nested lists (`A.tolist()`). It proves the statement for those numbers only; never tag it with a range | yes (the test) |
| Could the claim fail somewhere in its range? | `falsify(margin, statement=..., box={"x": [0, 1]}, trials=300, directed=100, max_failure_rate=0.01, confidence=0.95)` in a marked test: `margin` is negative where the property is broken. Leave `seed` out (a chosen seed makes the verdict `conditional`). A search without a failure is not coverage | yes (the test) |
| Does the function compute a known formula in a whole range? | `prove_formula(period, "2*pi*sqrt(a^3/mu)", box={"a": [6500, 42000]}, relative_error=1e-14, accept=["c_library"])` in a `certified_numeric_bound` test; for an array add `shapes={"r": 3}` and name `"r[0]"`, `"r[1]"`, `"r[2]"` in the box, with an `absolute_error` where a component can be 0; or let `ykn start period --says "T = 2*pi*sqrt(a^3/mu)" --for a=6500..42000` write it. The source is read, not run, and the audit proves it again (ADR-0052). Take the formula from a paper or a book, never from the code, and name the source in the test. `NotShown` means no proof was found; it is no evidence against the code. Accept `c_library`, `reading` or `where` only after reading what they stand for | yes (the test) |
| Does another property hold in a whole range? | `cover(margin, statement=..., box={"altitude": [100, 900]}, slopes={"altitude": ...}, slope_basis="...", evaluation_error=...)` in a `certified_numeric_bound` test (oracle `certified_bound`) whose scope states the range in the unit of the box. `slopes` bounds how fast the margin can change and must be derived, never read off the results: the points can only refute it. Without such a bound leave the range open or report the output of a validated-numerics tool as an `enclosure` study (ADR-0035). `slope_basis` is listed among the assumptions of the claim; when a record of another claim shows the slope, tie the two with an `answered` doubt that names that record | yes (the test) |

`ykn verification coverage` shows each claim's verification level
(`tested`, `code_verified`, `solution_verified`, `validated`) and
`ykn verification plan` the next rung once no gap is left. State the order
tolerance before you run the study; never widen it after a failure.

A skipped test supports nothing. Do not loosen a tolerance or edit golden
data to make a check pass.

## Capture: leave it for review

| What | Command | Result |
|---|---|---|
| A note file you wrote | `ykn memory ingest STORE FILE --dry-run`, then `--stage` | proposal in the queue |
| Note files the workspace has not seen | `ykn memory sync STORE NOTES_DIR --stage` | only the missing revisions are queued |
| Link candidates between methods | `ykn memory discover STORE --stage` | conjectures, never support |

Then tell the person which proposal ids are waiting (`ykn memory review
STORE` lists them). The loop ends there.
