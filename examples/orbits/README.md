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
| `theories/` | Kepler's laws, what follows from them, and which functions compute it |
| `pyproject.toml` | `[tool.ykn]` says where the code, the claims and the theory are |

`ykn start` wrote the claims, the tests and the settings; only the expected values were added. The theory was written by hand.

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

**Show it for every orbit.** A test shows the values that it runs. What is said of the period is a formula, so YKN can read its source instead, for a whole range at once:

<!-- follow: example -->
```console
$ ykn start period --says "T = 2*pi*sqrt(a^3/mu)" --for a=6500..42164 --within 1e-14 --name every_orbit
...
$ ykn test
...
  T = 2*pi*sqrt(a^3/mu), within 1e-14 (relative)
    Shown for a from 6500 to 42164, mu = 398600.4418.  [orbits.kepler.period#every_orbit]
...
```

Nothing is left to fill in. The source was compared with the formula in exact algebra, and the rounding of floats was bounded for every `a` between the two ends. Type `a^2` instead, and `ykn start` names an orbit for which the code says something else.

**See what rests on what.** `ykn graph --output graph.html` writes a page to open in a browser.

## Which laws the code rests on

A test shows that a function is right for some inputs. `theories/kepler.theory.toml` goes the other way: it states Kepler's laws and says what five of the functions give. YKN reads the functions, without running them, and looks whether that follows:

<!-- follow: example -->
```console
$ ykn theory code
theories/kepler.theory.toml: A satellite on an ellipse around the Earth
  follows: code.period: orbits.kepler.period gives T
      T = 2*pi*sqrt(a^3/mu)
      from third_law
...
  follows: code.speed: orbits.ground.speed gives v
      v = sqrt(mu*(2/sqrt((a*(cos(E) - e))^2 + (a*sqrt(1 - e^2)*sin(E))^2) - 1/a))
      from third_law, kepler, along, across
      as long as orbits.kepler.eccentric_anomaly gives E (code.eccentric_anomaly)
  in exact arithmetic; for the rounding of floats: ykn read FUNCTION --from ...
```

`speed` uses the energy of the orbit. The theory says that speed is how fast the position changes, and derives the one from the other. `eccentric_anomaly` is the exception: it iterates, so its formula is too long for algebra. It agrees with Kepler's equation at every point that was tried, and its claim is there to show the rest.

What would have to be looked at again if one of the laws did not hold?

```console
$ ykn impact kepler:closed
kepler:closed  (an assumption of a theory, theories/kepler.theory.toml)
    e < 1

Results that no longer follow
    kepler:radius: r = a*(1 - e*cos(E))
...
Still follows without it
    kepler:energy: v^2 = mu*(2/r - 1/a)
    orbits.kepler.period gives T  [kepler:code.period]
    orbits.kepler.mean_motion gives n  [kepler:code.mean_motion]
```

`ykn why NAME` asks the other way round: what does this function, claim or result rest on? Break the formula of the period as above, and `ykn theory code` shows numbers for which it is wrong, and that the mean motion is wrong with it.

The same steps with more explanation: [first steps](../../docs/first_steps.md), in Turkish [ilk adımlar](../../adoption/00_first_steps.md).
