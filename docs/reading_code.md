# Your code as a formula

A function is meant to compute the formula of a paper. Whether it does is left to whoever reads the two side by side. `ykn read` reads the source of a function, writes down the formula that it computes, and compares it with another one. It runs nothing and imports nothing of your project. A test runs the commands below and compares every output.

This part is experimental ([ADR-0050](../decisions/ADR-0050-reading-code.md), [ADR-0049](../decisions/ADR-0049-rounding-bounds.md), both proposed). [Türkçesi](../adoption/05_reading_code.md)

## What does it compute?

In `examples/orbits`:

<!-- follow: example -->
```console
$ ykn read speed
orbits.ground.speed(t, a, e, mu=MU_EARTH)
  src/orbits/ground.py:25, read without running it

  angle = eccentric_anomaly(2*pi/(2*pi*sqrt(a^3/mu))*t, e)
  speed = sqrt(mu*(2/sqrt((a*(cos(angle) - e))^2 + (a*sqrt(1 - e^2)*sin(angle))^2) - 1/a))

  orbits.kepler.eccentric_anomaly stays a name: its loop at line 21
...
```

`speed` calls `position`, and that calls two more functions in another file. All of them were read and put in. `eccentric_anomaly` iterates twenty times, so it stays a name; `ykn read eccentric_anomaly` shows its steps.

## Is it the formula of the paper?

```console
$ ykn read mean_motion --is "n = sqrt(mu/a^3)"
orbits.kepler.mean_motion(a, mu=MU_EARTH)
  src/orbits/kepler.py:13, read without running it

  mean_motion = 2*pi/(2*pi*sqrt(a^3/mu))

  the same as n = sqrt(mu/a^3), by exact algebra
    provided that a >= 0 and mu >= 0, which --where can say
    both mean something only while a != 0 and mu != 0 and sqrt(a^3/mu) != 0
```

The code takes a detour through the period, and the paper has a root. *The same* means that the one was derived from the other in exact algebra. What that relies on is written below it.

With a slip in the exponent the answer is a number:

```console
$ ykn read period --is "T = 2*pi*sqrt(a^2/mu)"
...
  not the same as T = 2*pi*sqrt(a^2/mu)
    at a = 27.1, mu = 0.119: the code gives 2569.56923544, the formula 493.600599546
```

There is a third answer. When the two agree at 24 points in sixty digits and no derivation is found, `ykn` says just that. The exit code is 0 for *the same*, 1 for *not the same* and 3 for *not decided*, so a script can ask as well.

Write a product with its sign (`2*pi`) and a power with `^` or `**`. What is known of the inputs goes into `--where "0 <= e < 1"`. When a function returns several numbers, `--part` says which one is meant: `ykn read position --is "x = a*(cos(angle) - e)" --part 0`.

## How far do floats stray?

```console
$ ykn read period --from a=6500..42164
...
  period in floats, for mu = 398600.4418, a from 6500 to 42164:
    never farther from the formula than 3.0e-11, or 3.7e-16 of its value
    so every result has at least 15 correct digits
    the largest error at 200 random points: 1.4e-11
...
```

The first two lines are a bound for every number between the two ends, worked out step by step with intervals. The error at random points is there to show how tight it is. That `pow` of the C library is as accurate as it was measured to be is taken for granted, and the answer says so.

## Keep the answer

`ykn read` writes no record. To let a claim rest on it, and to be told when the code changes, begin with `ykn start period --says "T = 2*pi*sqrt(a^3/mu)" --for a=6500..42164` ([first steps](first_steps.md#show-it-for-a-whole-range)). The test that it writes asks the same two questions whenever `ykn test` runs.

When the formula has a theory behind it, name the function in the theory file. YKN then derives what the function computes from the assumptions, and `ykn impact` tells you which functions to look at when one of them falls ([theories](theories.md#does-the-code-compute-the-same)).

## What is read

| Read | How |
|---|---|
| Arithmetic, powers, `math` | As a formula. `0.1` is one tenth; that no float is exactly that counts as rounding |
| `if`, conditional expressions, `raise` | Every way is a formula of its own, with the comparison that leads there |
| Loops | Turned as often as the source says, if that does not depend on an input |
| Functions, methods and data classes of the project | Their source is read too |
| NumPy arrays of a known length | Element by element, as NumPy does it: a slice is a view, lengths are matched, `axis` and `ord` count. `--shape r=3` says how long an argument is |

Not read are arrays of unknown length, `float32`, complex numbers, `einsum`, `linalg.solve`, `cumsum`, `floor`, `round`, `%` and the solvers of SciPy.

Nothing is guessed. If the result depends on something that is not read, the answer is the reason and the line, and no formula. When something had to be taken for granted, such as that a call does not change its argument, it is listed.

The reader itself is not proved. It was compared with running code: on 488 functions of the package `fluids` that could be compared, on sixty-one functions of Uncertis and on thousands of random array programs ([V-171, V-176](../VERIFICATION.md)).
