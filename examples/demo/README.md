# Demo: a trapezoid rule and the claim its tests make

A ten-minute walk through YKN on a library small enough to read in one sitting. The library has one method, the composite trapezoid rule, and one claim about it: the error stays under the classical bound `(b - a)^3 / (12 n^2) max |f''|`. The claim's target is four scenarios, two integrands (`sin`, `exp`) times two panel counts (`n = 8`, `n = 64`).

The test looks thorough. It checks that the bound holds and that it is not loose. YKN finds two things it misses.

| File | What it is |
|---|---|
| [`src/quad/rules.py`](src/quad/rules.py) | The method, with its contract in `@scientific_method` |
| [`claims/trapezoid.claims.json`](claims/trapezoid.claims.json) | The claim and its target scope |
| [`tests/test_rules.py`](tests/test_rules.py) | The test, tagged with `@pytest.mark.ykn_claim` |
| [`walkthrough.ipynb`](walkthrough.ipynb) | The same steps as a notebook |

## Run it

From a clone of YKN, after `python -m pip install -e .`, work in a copy so the demo stays clean:

```sh
cp -r examples/demo /tmp/quad-demo && cd /tmp/quad-demo
ykn catalog build                          # static scan; your code is not imported
python -m pytest --ykn-evidence            # each tagged test run becomes an evidence record
ykn verification coverage
ykn verification plan
ykn verification adequacy --method quad.rules.trapezoid -- python -m pytest -q -x tests
```

Without installing, put both source trees on the path: `PYTHONPATH=<YKN>/src:src` (on Windows, `;` between them) and add `-p ykn.evidence.pytest_plugin` to the pytest call. `pip install` registers the plugin for you.

## What it finds

**A scenario the test never runs.** The test loops over three of the four scenarios and calls `observe_scenario` in each. The plugin writes one record per scenario it saw, not one record for the whole target:

```text
quad.rules.trapezoid#error_bound (audit: unsupported): 4 scenario(s): 3 covered, 1 uncovered; requirement not met at 1
  covered by: tested_points
  V&V level 1 (tested); next: code_verified
  assurance: 0/8 dimensions met
  assurance over the target scope, records combined: 0/8 full
    partial: applicability (SA004)
  UNCOVERED: integrand=exp, n=64  (needs code_test)
```

The claim stays `unsupported`: three of four is not the target. `ykn verification plan` names the one record that would close the gap, and `ykn verification explain --claim quad.rules.trapezoid#error_bound --at integrand=exp --at n=64` shows why no record applies there. Had the test been tagged with the whole target and no `observe_scenario` call, the claim would have looked fully covered.

**The test that closes the gap.** Add `("exp", 64)` to the loop and run the tests again: the four scenarios are now one record and the claim is `supported`. A second test for that scenario alone does as well: every part of the target then has a record of its own, and the audit lists which record shows which part. `ykn verification compile --output tests/test_gaps.py` writes the missing test as a skeleton. It fills in the call, the claim and the scope, and leaves the expected value and the tolerance to you; until you write them the test is skipped and is no evidence.

**The same, as a page to read.** `ykn verification case --output case.html` writes one file for the browser: the claim, the test it rests on, what the method takes for granted, and the scenario `(exp, 64)` as a hole. What a program needs, such as record ids, opens behind the sentence it belongs to.

**What may be said, and where.** Before stating the bound as established, ask:

```sh
ykn verification assertable --claim quad.rules.trapezoid#error_bound --at integrand=exp --at n=64
```

At `(sin, 8)` the answer is `established_here`, with exit code 0 and a sentence restricted to that case. At `(exp, 64)` it is `not_established`, exit code 1. At `n = 128` it is `outside_target`: the claim says nothing there. Without `--at` the whole claim is `not_established`.

**Formula changes the test does not notice.** `adequacy` mutates the function in a copy and reruns the tests:

```text
quad.rules.trapezoid (src/quad/rules.py, trapezoid): complete
  14 of 14 mutant(s) run: 4 survived, 10 killed
  SURVIVED M000 line 35: comparison < -> <=
  SURVIVED M001 line 35: constant 1 -> 2
  SURVIVED M003 line 37: arithmetic - -> +
  SURVIVED M011 line 39: constant 0.5 -> 0.5005
```

Read each survivor before acting on it; YKN does not decide which are real gaps:

- `M003`, `h = (b + a) / n`: every test integrates over `[0, 1]`, where `a = 0` hides the sign. A test on `[1, 2]` would catch it.
- `M000` and `M001` move the guard to `n <= 1` or `n < 2`: no test calls the rule with `n = 1`.
- `M011` changes an end weight by 0.1 %: the change is smaller than the slack the bound leaves at `n = 8`. Whether a test should notice it depends on the accuracy the library promises. `--sensitivity` measures how large a change the tests do notice:

  ```text
  $ ykn verification adequacy --method quad.rules.trapezoid --operators constant --sensitivity -- python -m pytest -q -x tests
    SURVIVED M011 line 39: constant 0.5 -> 0.5005
             the tests notice 0.5 -> 0.55
  ```

  The tests catch a 10 % error in the end weight and miss a 1 % one.

Exact timings and record identifiers differ from run to run; the counts above do not.

## One rung up: verify the order

The coverage line `V&V level 1 (tested)` says the rule has been run, not that it converges as it should. The trapezoid rule is second order, so its error against the exact integral must fall as `h^2`. Add this test to `tests/test_rules.py`:

```python
@pytest.mark.ykn_claim(
    CLAIM,
    kind="convergence_study",
    scope={"integrand": {"set": ["exp"]}, "n": {"points": [8, 64]}},
    oracle={"kind": "exact_solution", "revision": "integral of exp on [0, 1] is e - 1"},
)
def test_second_order():
    from ykn.evidence.pytest_plugin import observe_order

    f, exact, _ = CASES["exp"]
    errors = [(1 / n, abs(trapezoid(f, 0.0, 1.0, n) - exact)) for n in (8, 16, 32, 64)]
    observe_order(errors, formal_order=2, tolerance=0.05)
```

The test asserts nothing itself. It reports the raw errors, and the audit computes the observed order from them before counting the record ([ADR-0018](../../decisions/ADR-0018-order-verification.md)):

```text
  covered by: convergence, tested_points
  V&V level 2 (code_verified); next: solution_verified
```

Change `formal_order=2` to `3` and the test still passes, but the audit refuses the record (`SE4014`: the two finest observed orders are not both within 0.05 of 3). The tolerance is yours to state; YKN shows it with the verdict and does not supply a default, because no source we read gives one.

## What this demo does not show

It records `self_declared` evidence on one machine; under CI the records are attributed to the CI run. It has no proof, no physical validation and no literature; [the main README](../../README.md) lists the commands for those. [`tests/integration/test_demo.py`](../../tests/integration/test_demo.py) runs these steps on every change, so the outputs above are checked.
