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

Write the formula as the paper has it: `2 pi sqrt(a^3/mu)` without the signs of multiplication, `Re^0.8`, `erfc(x/2)`, or the LaTeX of it. The answer shows how it was understood:

```console
$ ykn read period --is "T = 2\pi\sqrt{\frac{a^3}{\mu}}"
...
  the same as T = 2\pi\sqrt{\frac{a^3}{\mu}}, by exact algebra
    read as T = 2*pi*sqrt(a^3/mu)
...
```

What is known of the inputs goes into `--where "0 <= e < 1"`. When a function returns several numbers, `--part` says which one is meant: `ykn read position --is "x = a*(cos(angle) - e)" --part 0`.

## Is it the formula in its docstring?

Often the formula is close at hand: it stands in the docstring. `ykn docs` reads it there and compares it with what the code computes.

```console
$ ykn docs
3 functions have a formula in the docstring. It is
  3  what the code computes
...
$ ykn docs speed
orbits.ground.speed
  src/orbits/ground.py:25, read without running it

  line 26: v^2 = mu*(2/r - 1/a)
    the code computes it, by exact algebra
    r is distance

the docstring does not say what distance is in the code

under which conditions: ykn read orbits.ground.speed --is "v^2 = mu*(2/distance - 1/a)"
```

The code has no `r`. With `distance` in its place both sides are the same, and the answer says so. It also says what was left out: the function works `distance` out from three arguments, and no formula in the docstring speaks of that. The last line is the question to go on with. Now add `src/orbits/drag.py`:

```diff
--- src/orbits/drag.py
+def drag(rho, v, A, C_d=2.2):
+    """Drag on a satellite: F = 1/2 rho v^2 C_d A."""
+    return rho * v**2 * C_d * A
```

```console
$ ykn docs drag
orbits.drag.drag
  src/orbits/drag.py:1, read without running it

  line 2: F = 1/2 rho v^2 C_d A
    the code: drag = rho*v^2*C_d*A
...
    the code gives 2 times the formula, at every input
...
```

LaTeX is read as well (`.. math::`, `:math:`, `$...$`), and so are products without a sign. The exit code is 1 when a formula differs.

A plain sentence is enough, such as "The force F = m a, where a is the acceleration." Three things help. Put the formula into the first sentence or on a line of its own. Say which argument a letter stands for, as in `semi_major_axis: a in km`. Give the result its name under `Returns`. A formula that is meant for some inputs only ("for laminar flow") is not called wrong, because `ykn` does not know which inputs these are.

`ykn docs` does not say which of the two is wrong. For a whole project it compares each formula at twelve random inputs, which is no proof; asked about a single function, it looks for the derivation as well. If a name is left that stands for nothing in the code, the answer is *not compared*; `ykn docs --all` gives the reason for each ([ADR-0055](../decisions/ADR-0055-docstring-formulas.md)).

Take *differs* as a question. In 200 packages that it had never seen it said so three times and was right once; what misled it is corrected since, and the next package may have something new ([results](../research/11_second_measurement_results.md)). It could compare 7% of the formulas there. The others speak of something that the function does not compute, or use a name that the code does not have. Formulas in plain sentences are read far better since then, which was not measured. A function that takes longer than two minutes is left aside, and `--seconds` gives it more. A project with 1,900 formulas took half an hour on two cores; `ykn docs orbits.ground` asks about one module only.

## When a part of it cannot be read

Many functions call another package, whose source `ykn` does not read. Here the density of the air comes from one. Add `src/orbits/decay.py`:

```diff
--- src/orbits/decay.py
+import pymsis
+
+
+def deceleration(h, v, C_d, A, m):
+    """Drag in low orbit: a = 1/2 rho v^2 C_d A/m, where rho is the density of the air."""
+    rho = pymsis.calculate(h)
+    return rho * v**2 * C_d * A / (2 * m)
```

```console
$ ykn docs deceleration
orbits.decay.deceleration
  src/orbits/decay.py:4, read without running it
  read in part; what is not read stands for any value:
    line 6: pymsis.calculate(h) (pymsis.calculate is called, which is not read)

  line 5: a = 1/2 rho v^2 C_d A/m
    the code computes it, by exact algebra
...
$ ykn read deceleration --in-part
...
  deceleration = «pymsis.calculate(h)»*v^2*C_d*A/(2*m)
...
```

Between « and » stands the call that was not read. It is taken for any number at all, and what is said of the formula holds for every one of them: whatever density `pymsis` gives, the drag is worked out as the docstring has it. Whether that density is right is another question, and nobody has asked it yet.

If the answer depends on what was not read, it is *not compared*. `ykn read` gives such a formula only with `--in-part`, and `--is`, `--from` and `prove_formula` do not take one, because they promise something about the whole function ([ADR-0056](../decisions/ADR-0056-reading-in-part.md)).

## A function with a choice

Often a word picks the formula. Put such a function into `src/orbits/rate.py`:

```diff
--- src/orbits/rate.py
+import math
+
+
+def rate(a, mu, per="second"):
+    turn = math.sqrt(mu / a**3)
+    return 86400 * turn if per == "day" else turn
```

`ykn` reads the way that the default takes, says so, and takes another one when you ask:

```console
$ ykn read rate
...
  rate = sqrt(mu/a^3)

  read for per='second', the default (--with and --free change that)
...
$ ykn read rate --with per=day --is "n = 86400*sqrt(mu/a^3)"
...
  read for per='day', as --with says

  the same as n = 86400*sqrt(mu/a^3), by exact algebra
...
```

Without a default there is nothing to go by. Then the answer is no formula but a request: *per is compared with a text (say which one with --with per=day)*. A choice can also be a function, a type or a member of an enumeration, under the name that the module has for it: `--with frame=Frame.ECI`.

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

## Vectors

Put a function of an array into `src/orbits/space.py`:

```diff
--- src/orbits/space.py
+import numpy as np
+
+
+def gravity(r, mu):
+    return -mu * r / np.linalg.norm(r) ** 3
```

The source does not say how long `r` is. If you do not either, `ykn` reads it with three numbers and says so: *read for r of length 3, which the source leaves open*. `--shape` says how long it is:

```console
$ ykn read gravity --shape r=3
orbits.space.gravity(r, mu)
  src/orbits/space.py:4, read without running it

  gravity = -mu*r/norm(r)^3

  where r_0 to r_2 are the numbers of r
...
$ ykn read gravity --shape r=3 --is "a = mu*r/norm(r)^3"
...
  not the same as a = mu*r/norm(r)^3
    gravity_0, gravity_1 and gravity_2 differ
    at mu = -7.13, r_0 = 7.82, r_1 = -6.19, r_2 = 4.2: the code gives 0.0439960468126 for gravity_0, the formula -0.0439960468126
    the code gives -1 times the formula, wherever it was tried
```

NumPy need not be installed for this. The function computes three numbers, and their formulas were laid together into the one line that a book has. Such a line is shown only if algebra gives the same three formulas back. Otherwise every number has a line of its own.

`dot(a, b)`, `cross(a, b)`, `norm(a)` and `vec(x, y, z)` mean what they mean in a [theory](theories.md). `r[0]` or `r.x` is one number of an array, and `y[0:3]` the first three of a longer one. An equation of motion for six numbers is asked with `--shape y=6 --is "motion[3:6] = -mu*y[0:3]/norm(y[0:3])^3"`.

## Keep the answer

`ykn read` writes no record. To let a claim rest on it, and to be told when the code changes, begin with `ykn start period --says "T = 2*pi*sqrt(a^3/mu)" --for a=6500..42164` ([first steps](first_steps.md#show-it-for-a-whole-range)). The test that it writes asks the same two questions whenever `ykn test` runs.

`ykn start` takes numbers only. For an array, write the test yourself; `shapes` says how long it is, and `box` names each of its numbers. This one shows the gravity from above for a whole region of space, to a tenth of a picometre per second squared (lengths are in km):

```python
@pytest.mark.ykn_claim("orbits.space.gravity#formula", kind="certified_numeric_bound")
def test_gravity():
    prove_formula(
        gravity,
        "a = -mu*r/norm(r)^3",
        box={
            "r[0]": [6500, 42164],
            "r[1]": [-42164, 42164],
            "r[2]": [-42164, 42164],
            "mu": 398600.4418,
        },
        shapes={"r": 3},
        absolute_error=1e-16,
        accept=["c_library"],
    )
```

The acceleration in one direction can be 0, where a relative error says nothing. So the error is an absolute one.

When the formula has a theory behind it, name the function in the theory file. YKN then derives what the function computes from the assumptions, and `ykn impact` tells you which functions to look at when one of them falls ([theories](theories.md#does-the-code-compute-the-same)).

## Where there is no formula

Most functions have no formula that they could be compared with. A line that was copied and not changed in every place shows without one. Put such a function into `src/orbits/transfer.py`:

```diff
--- src/orbits/transfer.py
+import math
+
+
+def speeds(r1, r2, a, mu):
+    """Speed at both ends of a transfer orbit."""
+    v1 = math.sqrt(mu * (2 / r1 - 1 / a))
+    v2 = math.sqrt(mu * (2 / r1 - 1 / a))
+    return v1, v2
```

`ykn slips` reads the project and asks about the places where the code contradicts itself:

```console
$ ykn slips
src/orbits/transfer.py:7  orbits.transfer.speeds
  v1 = math.sqrt(mu * (2 / r1 - 1 / a)); v2 = math.sqrt(mu * (2 / r1 - 1 / a))
  r1 stands in both, and there is r2 (left-over)

1 question about 8 files; which name is right only the author knows
where it is meant so, end the line with the comment  # ykn: meant
```

There are ten such questions. Among them are a mean and a standard deviation that got each other's value, two arguments in each other's place, a difference of a thing and itself, the variable of a loop that has ended, the sine of an angle in degrees, and `atan(y/x)`, which loses the half-plane ([ADR-0057](../decisions/ADR-0057-slips.md)).

Each is a question and no verdict, and the exit code is 1 while there is one. In 200 packages that it had never seen, 26 of 100 questions led to a real mistake and 40 to something harmless that nobody can have meant; the rules that asked for nothing were narrowed after that ([results](../research/11_second_measurement_results.md)). If the line is meant as it stands, end it with `# ykn: meant` and it is not asked about again.

That nothing is asked does not say that the numbers are right: of 59 mistakes that people had corrected in those packages, `ykn slips` asked about one, and since its rules were narrowed about none. Tests are left out unless you name them, since they often compare a thing with itself on purpose.

## What is read

| Read | How |
|---|---|
| Arithmetic, powers, `math` | As a formula. `0.1` is one tenth; that no float is exactly that counts as rounding |
| `if`, `match`, conditional expressions, `raise` | Every way is a formula of its own, with the comparison that leads there |
| Loops | Turned as often as the source says, if that does not depend on an input |
| Questions about an argument | An input is a number. Where the source insists on an `int` or on a class of the project (`isinstance`, an annotation), it is one, and the answer says so. What is no number has to be told |
| Functions, methods, data classes and enumerations of the project | Their source is read too. `a + b` of two objects is what `__add__` says |
| Lists and NumPy arrays | Element by element, as NumPy does it: a slice is a view, lengths are matched, `axis` and `ord` count. `--shape r=3` says how long one is. If nobody does, a short length is tried and the answer names it; the formula is one for that length only |
| Functions of probabilities | `erf`, `erfc`, `gamma`, `lgamma` and `NormalDist` stay names. Their formulas are compared, and there is no bound for their rounding |

Not read are `float32`, complex numbers, `einsum`, `linalg.solve`, `cumsum`, `floor`, `round`, `%`, loops that turn until something is small enough, and the solvers of SciPy.

Apart from a length nothing is guessed. If the result depends on something that is not read, the answer is the reason and the line, and no formula. When something had to be taken for granted, such as that a call does not change its argument, it is listed.

The reader itself is not proved. It was compared with running code: on 1,402 functions of six published packages, called with the arguments of their own documentation and with random ones, on 355 functions of Uncertis and on thousands of random array programs ([V-171, V-176, V-180, V-184](../VERIFICATION.md)). `benchmarks/reading_packages.py` repeats the comparison for any package that is installed.
