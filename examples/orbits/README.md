# orbits: a small package with its first claims

Where a satellite is and what it sees of the Earth, in eight functions and two files. Three of the functions have a claim, and one of these is not shown yet. The package is here to be run, completed and broken.

```sh
python -m pip install pytest "git+https://github.com/ayberkdt/YKN"
cd examples/orbits
```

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

| Path | What it is |
|---|---|
| `src/orbits/` | The code. Nothing in it knows of YKN |
| `claims/` | What is said of three functions, and for which inputs |
| `tests/` | A test for each claim. The expected values were worked out by hand |
| `pyproject.toml` | `[tool.ykn]` says where the code and the claims are |

`ykn start` wrote the claims, the tests and the settings; only the expected values were added.

## Things to try

**Fill the gap.** At `t = 0` the satellite is closest to the Earth, `a (1 - e) = 0.5` away, and its other coordinate is 0:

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
```

**Break a formula.** The square and the cube of 1 are the same, so the case `a = 1` cannot tell this one from the right one. The case `a = 4` can:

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

**Make a claim of your own.** `ykn start mean_motion` asks what should be true of the mean motion. Its value is easy to know without the code: one turn of 2 pi in each period, so 1 at `a = 1`, `mu = 1` and 1/8 at `a = 4`.

**See what rests on what.** `ykn graph --output graph.html` writes a page to open in a browser.

The same steps with more explanation, in Turkish: [adoption/00_first_steps.md](../../adoption/00_first_steps.md).
