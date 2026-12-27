# First steps

YKN keeps what has been shown about the result of a computation: what is said of it, for which inputs a test showed it, and which code that test ran. This page builds a first claim from beginning to end. A test runs every command below and compares every output (`tests/integration/test_first_steps.py`); a line with `...` alone stands for output that is left out here.

[Türkçesi](../adoption/00_first_steps.md)

## Install

```sh
python -m pip install pytest "git+https://github.com/ayberkdt/YKN"
```

You need Python 3.11 or newer, and Git. The package is not on PyPI yet. To always install the same version, add `@` and the id of a commit to the address.

## Look at an example

```sh
git clone https://github.com/ayberkdt/YKN
cd YKN/examples/orbits
```

`orbits` is a small package that computes where a satellite is and what it sees. There is a claim about each of three functions. `ykn test` runs the tests of the claims and says what came out:

<!-- follow: example -->
```console
$ ykn test
....s                                                                    [100%]
4 passed, 1 skipped in 0.03s

Shown (2)
...
  T = 2 pi sqrt(a^3 / mu), within 1e-6 (relative)
    Shown in both cases, a = 1 or 4, mu = 1.  [orbits.kepler.period#main]

Not shown yet (1)
  at t = 0 the body is closest: a (1 - e) from the Earth, within 1e-6 (relative)
    Not shown yet.  [orbits.kepler.position#main]
    next: write what is still ... in tests/test_position_claim.py

ykn graph    draws what rests on what
```

Each claim stands there in its own words, with the cases in which it was shown. Beside one that is not shown yet is the first thing to do. Here the test has no expected value: there is `...` in its place, so the test is skipped.

You can find that value by hand. At `t = 0` the satellite is closest to the Earth, at the distance `a (1 - e) = 0.5`, and its other coordinate is 0. Write that in `tests/test_position_claim.py`:

```diff
--- tests/test_position_claim.py
-    (0, 1, 0.5): ...,
+    (0, 1, 0.5): (0.5, 0),
```

```console
$ ykn test
.....                                                                    [100%]
5 passed in 0.03s

Shown (3)
...
  at t = 0 the body is closest: a (1 - e) from the Earth, within 1e-6 (relative)
    Shown for a = 1, e = 0.5, mu = MU_EARTH, t = 0.  [orbits.kepler.position#main]

ykn graph    draws what rests on what
```

## Begin in your own project

No settings file is needed. Run `ykn start` in the root of the project. It lists the functions that compute something, those that most others rest on first, and lets you choose one. Below is the `orbits` package without its claims; in your project you see your own functions.

<!-- follow: bare -->
```console
$ ykn start
These functions compute something and take few inputs. Each is a good first claim:
  1. orbits.kepler.period(a, mu=MU_EARTH)
     src/orbits/kepler.py:8, 5 others rest on it
     Orbital period of an ellipse with semi-major axis a.
...

Which one? A number or a name> 1

orbits.kepler.period(a, mu=MU_EARTH)   src/orbits/kepler.py:8
  Orbital period of an ellipse with semi-major axis a.

What should be true of its result? One sentence, as you would write it in a paper.
> T = 2 pi sqrt(a^3 / mu)

For which inputs will you show it? Values separated by commas, such as 0, 0.5, 1.
Every combination is one case, and each needs a result to compare with.
a> 1, 4

These keep their defaults: mu=MU_EARTH
Enter goes on; mu=1, 2 would give values to mu.
> mu=1

How close does the result have to come, relative to the expected one?
[1e-6]> 

wrote claims/orbits.kepler.period.method.json   the claim
wrote tests/test_period_claim.py   its test, 2 cases
wrote roots, static-dependencies, sidecars in [tool.ykn] of pyproject.toml
wrote .science/, .ykn/ in .gitignore

next:
  1. write the expected values in tests/test_period_claim.py, where it says ...
  2. ykn test
```

It asks three things:

1. **What should be true of the result?** One sentence: a formula, a bound or a property that is known.
2. **For which inputs will you show it?** A test shows only the values that it ran, so values are asked for. If what you say is a formula, [a range will do as well](#show-it-for-a-whole-range).
3. **How close does it have to come?** The difference as a part of the expected value.

Your code is not changed. The claim and its test go into files of their own, and no file that exists is overwritten. Add `--dry-run` to look first. Options do the same as the questions: `ykn start period --says "T = 2 pi sqrt(a^3 / mu)" --for a=1,4 --for mu=1`.

### Write the expected value

In the test file, `...` stands beside each case. **Do not take the value from the code itself**: asking code for its own output shows nothing. Work it out by hand, or take it from a table in a book, another program, a measurement or a special case with a known answer. Write down where it is from.

Here a calculation by hand is enough. For `a = 1` and `mu = 1` the period is 2π. For `a = 4`, `a^3` is 64 and its root is 8, so the period is 16π.

```diff
--- tests/test_period_claim.py
-    (1, 1): ...,
-    (4, 1): ...,
+    # by hand: 2 pi at a = 1, and 8 times that at a = 4, where the root of a^3 is 8
+    (1, 1): 6.283185307,
+    (4, 1): 50.26548246,
```

```console
$ ykn test
..                                                                       [100%]
2 passed in 0.03s

Shown (1)
  T = 2 pi sqrt(a^3 / mu), within 1e-6 (relative)
    Shown in both cases, a = 1 or 4, mu = 1.  [orbits.kepler.period#main]

ykn graph    draws what rests on what
```

### Why two values?

`a = 1` alone would not do: the square of 1 is 1, and so is its cube. Break the formula and look:

```diff
--- src/orbits/kepler.py
-    return 2 * math.pi * math.sqrt(a**3 / mu)
+    return 2 * math.pi * math.sqrt(a**2 / mu)
```

```console
$ ykn test
...
Something speaks against it (1)
  T = 2 pi sqrt(a^3 / mu), within 1e-6 (relative)
    Contradicted: it fails in a case it speaks of.  [orbits.kepler.period#main]
    next: it fails in tests/test_period_claim.py for a = 4, mu = 1: find out whether the
          code, the expected value or the claim is wrong

ykn graph    draws what rests on what
```

`a = 1` passed again. For `a = 4` the code gave 25.13 where 50.27 was expected. Choose values for which a formula with a slip in it cannot give the same result; 0 and 1 are often not enough.

With the formula put right, the claim is shown again:

```diff
--- src/orbits/kepler.py
-    return 2 * math.pi * math.sqrt(a**2 / mu)
+    return 2 * math.pi * math.sqrt(a**3 / mu)
```

```console
$ ykn test
..                                                                       [100%]
2 passed in 0.03s

Shown (1)
...
```

When the code or a test changes, the old result no longer counts, and the claim is "not shown yet" until the test has run again. A run that failed is not deleted either. It speaks against the claim until the same test passes or somebody withdraws it with a reason.

### Show it for a whole range

Two values show two orbits. What you say of the period is a formula, so YKN can read the source of the function instead of running it. Give a range then, written with two dots:

```console
$ ykn start period --says "T = 2*pi*sqrt(a^3/mu)" --for a=6500..42164 --within 1e-14 --name every_orbit
wrote claims/orbits.kepler.period.every_orbit.claim.json   the claim
wrote tests/test_period_every_orbit_claim.py   its test, which reads the source for the whole range
wrote claims in [tool.ykn] of pyproject.toml

next:
  1. say in tests/test_period_every_orbit_claim.py which paper or book the formula is from
  2. ykn test
$ ykn test
...                                                                      [100%]
3 passed in 0.03s

Shown (2)
...
  T = 2*pi*sqrt(a^3/mu), within 1e-14 (relative)
    Shown for a from 6500 to 42164, mu = 398600.4418.  [orbits.kepler.period#every_orbit]
...
```

Nothing is left to fill in. That the source computes this formula was derived in exact algebra, and the rounding of floats was bounded for every `a` between the two ends. If the code computes something else, `ykn start` writes no file and shows an orbit for which the two differ, with its numbers. [Your code as a formula](reading_code.md) says more about this.

A product is written with its sign (`2*pi`) and a power with `^` or `**`. Take the formula from a book or a paper and not from the code. Functions without a formula, such as a solver that iterates, need a list of values.

## See what rests on what

```sh
ykn graph --output graph.html
```

Open the page in a browser. A result stands on the left and what it rests on to its right. Point at a name, and only what belongs to it stays. Below the drawing, the page lists every function with its claim, and the functions that are worth looking at next. `ykn graph` works without any claim and needs no settings. In a terminal it says the same:

<!-- follow: example -->
```console
$ ykn test
...
$ ykn graph
orbits: 8 functions compute something, or rest on one that does: 2 shown, 1 not shown yet, 5 without a claim.

What rests on what (below each of the functions, what it rests on):
  coverage                 no claim, no test
    altitude               no claim, no test
      position             not shown yet
        eccentric_anomaly  shown
        mean_motion        no claim
          period           shown
    horizon                no claim, no test
  speed                    no claim, no test
    position               as above
...
```

In a large project, `--about MODULE` looks inside one module.

## Git and CI

These go into Git: `claims/`, `tests/`, `pyproject.toml` and `.gitignore`. `.science/` does not; its records are made again by running the tests.

In a GitHub Actions job, two lines after your own installation are enough:

```yaml
- run: python -m pip install pytest "git+https://github.com/ayberkdt/YKN"
- run: ykn test
```

`ykn test` exits with 1 when a test fails or a record speaks against a claim, and the job turns red. A claim that is not shown yet does not stop the job; `ykn test --strict` makes it. [The action](connections.md#github) writes the report on the page of the run as well.

## When something is in the way

| You see | What to do |
|---|---|
| `write what is still ... in ...` | Write the expected values where that file says `...` |
| `the code or its test has changed since it was shown` | Run `ykn test` again, with all tests |
| `it fails in ...` | Find out whether the code, the expected value or the claim is wrong; do not widen the tolerance to make the test pass |
| `a test passed and does not count` | Add what the line says is missing, and run the test again |
| `no public function ...` | Choose a name from the list of `ykn start`, or write `src/package/file.py:function` |
| `no test is marked with a claim` | Make a claim with `ykn start` |
| The expected value is 0 | Write the difference that you accept in the place of `abs=0`; a relative difference means nothing beside 0 |
| An input is a function or an array | Write its name (`f`); the test opens a table in which you say what that name stands for |

`ykn doctor` looks whether settings and records are in order.

## A few words

| Word | Meaning |
|---|---|
| claim | One sentence about a result that says for which cases it holds |
| case | One value for each input |
| evidence | What a single check showed, kept with the code that it ran |
| shown, `supported` | The evidence that the claim asks for is there, for the code of today |
| not shown yet, `unsupported` | Something is missing. That does not mean that the claim is wrong |

Shown does not mean *true*. It means that in the cases you named, the code agreed with the value you gave. If that value is wrong, or shares the mistake of the code, YKN cannot see it.

## From here

- [Your code as a formula](reading_code.md): compare a function with the formula in a paper, and bound its rounding error
- [Theories](theories.md): which assumptions a formula needs, and what it becomes without them
- [Connections](connections.md): the same answers for an agent, in an editor and on GitHub
- A second example, in which a mistake is caught step by step: [demo](../examples/demo/README.md)
