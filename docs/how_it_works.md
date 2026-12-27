# How it works

YKN answers one question: what has been shown about a result of this code, for which cases, and what does that rest on? This page says which parts an answer goes through and what each of them takes for granted. The [architecture](../architecture/01_repository.md) (in Turkish) has every layer, and what each command runs and writes.

## From an assumption to a claim

Behind a result stand five things, each in a file of its own:

```mermaid
flowchart LR
    A[Assumption] -->|derived| F[Formula]
    F -->|is this what the code computes| C[Function]
    C -->|a test runs, or a proof is found| R[Record]
    R -->|audited| I[Claim]
```

| | Where it is written | Who writes it |
|---|---|---|
| Assumption, formula | `*.theory.toml` | You |
| Function | Your code, which YKN never changes | You |
| Record | `.science/evidence`, only ever added to | The pytest plugin |
| Claim | `claims/*.method.json`, or a decorator | You, or `ykn start` with your words |

`ykn why` follows this chain from a claim back to the assumptions, and `ykn impact` from an assumption to every claim that falls with it. Where a link is missing the chain ends, and the answer says what is missing.

## Nothing is believed because the same code said so

An answer is either worked out a second time in another way, or what it takes for granted is listed by name.

| Link | First | Then | Taken for granted |
|---|---|---|---|
| Assumption to formula | A search finds a derivation | Another module multiplies both sides out and compares them; for equations [Lean](../formal/Theories.lean) checks it again | That the assumption is true of nature |
| Function to formula | The source is read, not run | The comparison is exact algebra; a line about vectors is written out in numbers again | That Python and NumPy were understood. This is not proved, but was compared with running code |
| Formula to floats | Interval arithmetic bounds the rounding | The bound was compared with 60-digit results at 3.5 million points of random programs, and tests repeat a part of that | That the C library is as accurate as it was measured to be |
| Run to record | The plugin writes what ran and what came out | The audit takes the digest of the raw file and computes every verdict again from its numbers | Where the expected value came from: you name the source |
| Record to claim | The audit compares the cases of the record with those of the claim | An implementation in [Rust](../native/README.md) gives the same answer on shared cases | That the cases say what you mean |

So "shown" has a precise and modest meaning. In the cases named, the code agreed with what you gave, and the record is of the code as it is today. Whether the formula is right for your problem is still yours to judge.

## What runs, and what is written

Almost every command only reads. The exceptions:

| Command | Runs your code | Writes |
|---|---|---|
| `test`, `pytest --ykn-evidence` | The marked tests | `.science/evidence` |
| `verification adequacy` | The tests, in a temporary copy | The copy, which is removed |
| `start`, `init`, `theory new` | No | A claim, a test, settings, a theory |
| `catalog build`, `index build` | No | An index, which can be built again |
| `theory page`, `export` | No | The page, the package |
| `evidence checkpoint`, `evidence revoke` | No | One more record in the log; nothing is taken out of it |
| `refs verify --online` | No | What Crossref and DataCite answer, in the directory that you name. No other command uses the network |

Some of the others write a file when you name one, with `--output` for instance. `ykn read` and `ykn theory` parse Python and formulas as text, so a repository that you do not trust can be read without running any of it. A test runs every command on a copy of the example and compares the files before and after.

## Why there are no dependencies

The core uses the standard library of Python and nothing else: the algebra, the interval arithmetic, the parser for formulas, the pages and the two protocol servers are all here. That is more code to be wrong in, and it is the reason for the second column above. In return an audit does not change when some package does, and it can be repeated years later. [STATUS.md](../STATUS.md) says how each part was tested and what was not tried.
