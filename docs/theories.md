# Theories: which assumptions a result rests on

Behind a formula there are assumptions: bodies are points, there is no friction, an angle is small. `ykn theory` keeps them in a file together with the results that should follow, and answers four questions:

- Does the result follow from these assumptions?
- Which of them does it need, and how far is it off when one does not hold?
- What else follows from the same assumptions?
- If the result does not follow, what is missing?

The answers are found in exact algebra, without a network, another library or a language model. A test runs the commands below and compares every output (`tests/integration/test_first_steps.py`). This part is experimental ([ADR-0045](../decisions/ADR-0045-theories.md), [0046](../decisions/ADR-0046-lean-export.md), [0047](../decisions/ADR-0047-new-results.md), [0054](../decisions/ADR-0054-vectors-and-fields.md); proposed). [Türkçesi](../adoption/03_theories.md)

## A theory file

Its name ends in `.theory.toml`. A few lines of [the example](../examples/theories/two_bodies.theory.toml) of two bodies that turn around their common centre of mass:

```toml
[quantities]
G  = { means = "gravitational constant", unit = "m^3/(kg*s^2)", sign = "positive" }
w  = { means = "angular speed", unit = "rad/s", sign = "positive" }

[assumptions.distance]
says = "a = d1 + d2"
basis = "definition"

[assumptions.gravity]
says = "F1 = G*m1*m2/a^2"
basis = "law"
means = "Newton's law of gravitation, both bodies taken as points"

[results.kepler]
says = "w^2*a^3 = G*(m1 + m2)"
means = "Kepler's third law"
```

Every assumption says with `basis` why it is made:

| `basis` | Meaning |
|---|---|
| `law` | A law of nature that is tested elsewhere |
| `idealization` | Known not to hold exactly; it keeps the theory simple |
| `condition` | The case that is looked at |
| `measurement` | A measured relation or value |
| `hypothesis` | Proposed; nobody knows yet whether it holds |
| `truncation` | A small term that is dropped, such as `e^2 = 0` |
| `definition` | A name for an expression |
| `mathematics` | A theorem of mathematics |

The last two are always in force, so nobody asks what happens without them. YKN does not prove a theorem of mathematics; it takes your word for it. That is why every result that uses one says so: `with chain taken as mathematics`. A quantity that changes with time says `varies = true`, and `x'` is its rate of change. A root is written `sqrt(...)` and a power with `^`. `pi` can be used without declaring it. It is the number 3.14159…, and nothing else can have that name.

The functions are `sqrt`, `sin`, `cos`, `tan`, `asin`, `acos`, `atan`, `exp` and `log`. You can also write `sinh`, `cosh`, `tanh`, `asinh`, `acosh`, `atanh`, `log2`, `log10` and `abs`: each is read as what it is short for, `sinh(F)` as `(exp(F) - exp(-F))/2`. YKN knows how their values change, which function undoes which, that `sin² + cos² = 1`, and the rules for sums and multiples such as `sin(2*a) = 2*sin(a)*cos(a)` and `exp(a + b) = exp(a)*exp(b)`. Any other property is an assumption with the basis `mathematics`.

## Does the result follow?

<!-- follow: clone -->
```console
$ ykn theory check examples/theories/two_bodies.theory.toml
examples/theories/two_bodies.theory.toml: Two bodies on circles around their common centre of mass
  the assumptions can hold together: there are numbers that satisfy all of them
  follows: balance: m1*d1 = m2*d2
      from reaction, circle_1, circle_2
  follows: kepler: w^2*a^3 = G*(m1 + m2)
      from gravity, reaction, circle_1, circle_2
  follows: faster: w^2*a^3 > G*m1
      from gravity, reaction, circle_2
```

After `from` are the assumptions that the result really needs. The centre of mass does not rest on the law of gravitation: it holds whatever force keeps the two bodies together. The command checks the units as well. It exits with 1 when a result does not follow or the assumptions contradict each other.

Ask about a formula that is wrong, and you get numbers that break it:

```console
$ ykn theory needs examples/theories/two_bodies.theory.toml "w^2*a^3 = G*m1"
w^2*a^3 = G*m1
  it does NOT follow, from gravity, reaction, circle_1, circle_2
  with G = 4, a = 2, m1 = 1, w = 1 the left side is 8 and the right side 4
Next: ykn theory missing examples/theories/two_bodies.theory.toml "w^2*a^3 = G*m1"
```

These numbers satisfy every assumption. The mass of the second body was forgotten.

Results can build on each other, as they do in a paper. The speed of [a spacecraft that flies past a planet](../examples/theories/flyby.theory.toml) is derived with the distance that was derived before it:

```console
$ ykn theory check examples/theories/flyby.theory.toml
examples/theories/flyby.theory.toml: A spacecraft that flies past a planet
  no contradiction, as far as algebra knows exp(-F), exp(F)
  follows: radius: r = a*(e*cosh(F) - 1)
      from along, across, with outside taken as mathematics
  follows: energy: v^2 = mu*(2/r + 1/a)
      from third_law, kepler, along, across, with outside taken as mathematics, by way of radius
  follows: areas: h^2 = mu*a*(e^2 - 1)
      from third_law, kepler, along, across
  no result needs open
```

`by way of` names the earlier result. YKN looks for such a step when it finds no derivation from the assumptions alone; with `using` you say yourself what a result rests on. `outside` is a theorem that the author states: `e*cosh(F) > 1`.

## What if an assumption does not hold?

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
  taken for granted: m1 > 0; m2 > 0
  it holds exactly when this is 0 (delta_NAME: left - right of an assumption):
      a^2*(m1 + m2)*delta_gravity/(m1*m2) + a^2*delta_reaction/m2 - a^2*delta_circle_1/m1 -
        a^2*delta_circle_2/m2
```

For every assumption:

- **`without it`** gives numbers that satisfy the others and break the result. They show that the assumption is needed.
- **`when it is off by delta`** says how far the two sides of the result are apart when the two sides of the assumption are `delta` apart. This is an exact equation and no estimate.
- **`with oblate instead`**: the file has a second choice for the law of gravitation (`instead_of = "gravity"`). When the first body is flattened, Kepler's law gets one more term.

The last line is the true limit of the result. All assumptions may be a little wrong at once, and the result holds as long as this sum is 0.

## A condition that holds at one moment

"The deceleration is at its largest" speaks of a single moment. Such an assumption says `momentary = true`. In [the example of a capsule](../examples/theories/capsule.theory.toml) that enters the atmosphere:

```toml
[assumptions.hardest]
says = "A' = 0"
basis = "condition"
momentary = true
means = "the deceleration is at its largest"
```

```console
$ ykn theory needs examples/theories/capsule.theory.toml where_hardest
where_hardest: rho*H = beta*s
  from drag, no_gravity, straight, thin_air, at the moment of hardest
...
  needed: no_gravity (idealization): g = 0
...
      with gravity instead: g = g0: the result does NOT follow
        it becomes rho*H = beta*s + 2*H*beta*g0*s/V^2
...
```

What follows from it holds at that moment only, and the output says so. Without the word, `A` would be constant at all times. Most theories then contradict themselves, and `check` reports it.

## What else follows?

Mark the quantities that you can measure with `measured = true`, or list them with `--among G,m1,m2`:

```console
$ ykn theory laws examples/theories/two_bodies.theory.toml
examples/theories/two_bodies.theory.toml: 5 law(s) between G, m1, m2, d1, a, w, 4 of them not stated in this file
  a*m2 = d1*(m1 + m2)
      not stated in this file; from reaction, circle_1, circle_2
...
  d1^3*w^2*(m1 + m2)^2 = G*m2^3
      not stated in this file; from gravity, reaction, circle_1, circle_2
  each has a checked derivation; whether it is known in the literature is open
...
```

The last law was not in the file. It is the mass function of a binary star, which astronomers have known for a long time. The command cannot say that, because it does not search the literature. *Not stated in this file* is not the same as *new*.

`constant` looks for what stays the same in time. In a frame that turns with the Moon, for any field of gravity that is fixed to it:

```console
$ ykn theory constant examples/theories/moon_frame.theory.toml --of "x,y,x',y',z',w,U" --degree 4
examples/theories/moon_frame.theory.toml: products of x, y, x', y', z', w, U up to degree 4
  stays constant: w
      from even_turn
  stays constant: x^2*w^2 + y^2*w^2 - x'^2 - y'^2 - z'^2 + 2*U
      from motion_x, motion_y, motion_z, rigid, even_turn, with chain taken as mathematics
  nothing else of this form does, except what is made from these
```

The answer is about the products that were tried. Functions such as a logarithm are not tried by themselves; the command names those that it met and left out, and you can add them to `--of`. In [the capsule](../examples/theories/capsule.theory.toml), `--of "log(V/V0),rho,H,1/beta,1/s" --degree 4` finds that the logarithm of the speed and the density of the air have a sum that stays constant.

This search also shows whether an assumption is needed at all. In [the example of a spinning body](../examples/theories/spinning_body.theory.toml), a motor on the first axis changes both energy and angular momentum. One quantity stays constant all the same:

```console
$ ykn theory constant examples/theories/spinning_body.theory.toml --of "I1,I2,I3,w1,w2,w3" --degree 4 --with motor --without start --without extreme
examples/theories/spinning_body.theory.toml: products of I1, I2, I3, w1, w2, w3 up to degree 4 without start and without extreme and with motor
  stays constant: I1*I2*w2^2 + I1*I3*w3^2 - I2^2*w2^2 - I3^2*w3^2
      from axis_2, axis_3
  nothing else of this form does, except what is made from these
```

## What is missing?

When you know that a result does not follow, `missing` looks for what would close the gap. Suppose that the law of gravitation was not in the file:

```console
$ ykn theory missing examples/theories/two_bodies.theory.toml kepler --without gravity
kepler: w^2*a^3 = G*(m1 + m2)
  it does NOT follow without gravity
  it would follow with any one of these:
      the assumption gravity of this file, which was left out
      F1*a^2 = G*m1*m2
...
  each closes the gap; which one is true of nature is not decided here
```

Newton's law came back as the first proposal. The others close the gap too. Which one is true of nature is yours to find out.

## Dropping small terms

"The orbit is nearly a circle" is written `x^2 = 0` with `basis = "truncation"`. That is no equation but a rule for the reckoning: terms with `x^2` in them are dropped. They are not lost. In [the example](../examples/theories/near_circle.theory.toml), the nearest point of an orbit around a flattened planet moves on, and `J2^2` is dropped:

```console
$ ykn theory needs examples/theories/near_circle.theory.toml advance
advance: P = 3/2*n*J2*(R/a)^2
  from circle, swing, flat
...
  needed: flat (truncation): J2^2 = 0
...
      because of what it drops, left - right of the result is -9/4*R^4*k*(k^2 + n^2)*J2^2/(a^4*(k
      + n)^2)
...
```

The last line is exactly what was dropped. When `J2` is known, the error of the approximation can be worked out.

Such a result stays approximate when `using` takes it on to another one. No exact equation and no rate of change is drawn from it, and the dropped term is named among the things that the new result rests on.

## Vectors and fields

Quantities with a direction are written in one line. Add `vector = 3` to the quantity, or `vector = 2` in a plane. From [the example of a satellite](../examples/theories/satellite.theory.toml):

```toml
[quantities]
r = { means = "position from the centre of the planet", unit = "km", vector = 3, varies = true }

[assumptions.gravity]
says = "r'' = -mu*r/norm(r)^3"
basis = "idealization"
means = "only the planet pulls, and it pulls as a point would"

[assumptions.momentum]
says = "h = cross(r, r')"
basis = "definition"

[results.plane]
says = "h' = 0"
means = "the orbit stays in one plane"
```

Around a flattened planet the orbit does not stay in one plane. The output says component by component what happens instead; `h.x` is the `x` component of `h`:

```console
$ ykn theory needs examples/theories/satellite.theory.toml plane
plane: h' = 0
  from gravity
  needed: gravity (idealization): r'' = -mu*r/norm(r)^3
...
        it becomes h.x' = -3*J2*R^2*mu*r.y*r.z/norm(r)^5
        and h.y' = 3*J2*R^2*mu*r.x*r.z/norm(r)^5
        and h.z' = 0
...
```

A field is a quantity that changes with the place, such as a pressure, a temperature or an electric field. It says `field = true`. From [Maxwell's equations](../examples/theories/maxwell.theory.toml):

```toml
[quantities]
E   = { means = "electric field", unit = "V/m", vector = 3, field = true }
rho = { means = "electric charge in a volume", unit = "C/m^3", field = true }

[assumptions.gauss]
says = "div(E) = rho/eps"
basis = "law"

[assumptions.ampere]
says = "curl(B) = mu*(J + eps*E')"
basis = "law"
```

Maxwell added the term `eps*E'` in the last line. Without it, these laws do not give the conservation of charge:

```console
$ ykn theory needs examples/theories/maxwell.theory.toml charge
charge: rho' + div(J) = 0
  from gauss, ampere
...
      with before_maxwell instead: curl(B) = mu*J: the result does NOT follow
        it becomes rho' + div(J) = eps*(E.x_x' + E.y_y' + E.z_z')
...
```

What you can write for vectors and fields:

| Written | Meaning |
|---|---|
| `dot(a, b)`, `cross(a, b)`, `norm(a)` | Dot product, cross product, length |
| `vec(a, b, c)` | A vector from its components |
| `grad(f)`, `div(v)`, `curl(v)`, `lap(f)` | Gradient, divergence, curl, Laplacian |
| `along(v, f)` | How `f` changes for somebody who moves with `v`: (v·∇)f |
| `d(f, x)` | How `f` changes along `x`. For a single quantity `f_x` is short for it, and `f_xx` for doing it twice |

For fields, `constant` looks for something that is not lost, and writes a density together with where it flows. For [a wave in shallow water](../examples/theories/solitary_wave.theory.toml):

```console
$ ykn theory constant examples/theories/solitary_wave.theory.toml --of u,u_x --degree 3
examples/theories/solitary_wave.theory.toml: densities made of products of u, u_x up to degree 3
  is not lost: u
      flows along x: 3*u^2 + u_xx
      from motion
  is not lost: u^2
      flows along x: 4*u^3 + 2*u*u_xx - u_x^2
      from motion
  is not lost: u^3 - 1/2*u_x^2
      flows along x: 9/2*u^4 - 6*u*u_x^2 + 3*u^2*u_xx - u_x*u_xxx + 1/2*u_xx^2
      from motion
  there can be others: a flow was looked for among products of u, u_x, u_xx, u_xxx up to degree 4
```

## Does the code compute the same?

The theory says something of `T`, and the project has a function called `period`. This table ties them together:

```toml
[code.period]
function = "orbits.kepler.period"
gives = "T"
```

`gives` is what the function returns, in the words of the theory. Inputs are recognized by their names; `takes = { mean = "M" }` speaks for one that is called differently. YKN does not run the function. It [reads its source as a formula](reading_code.md), puts in what the inputs are in the theory, and tries to derive what comes out. In `examples/orbits`:

<!-- follow: example -->
```console
$ ykn theory code
theories/kepler.theory.toml: A satellite on an ellipse around the Earth
  follows: code.period: orbits.kepler.period gives T
      T = 2*pi*sqrt(a^3/mu)
      from third_law
...
  agrees, not derived: code.eccentric_anomaly: orbits.kepler.eccentric_anomaly gives E
      E = angle_20 - (angle_20 - e*sin(angle_20) - M)/(1 - e*cos(angle_20))
        the same at 24 points in forty digits, and no derivation was found: its formula is too
          long for algebra
      by the numbers it needs kepler, closed
      claim orbits.kepler.eccentric_anomaly#main is to show it
...
```

Mind the difference between the two. There is a derivation for `period`. `eccentric_anomaly` is a loop that converges in twenty steps. It gives what the theory says at twenty-four points where the assumptions hold, and nothing derives it. So `position` and `speed`, which call it, say "as long as … gives E".

An array of a function is the vector of the same name. For `def acceleration(r, mu)` it is enough to write `gives = "r''"`; the three elements of a NumPy array are the three components. A function that gets the velocity as an argument says `takes = { v = "r'" }`.

When a function is wrong, numbers show it. Turn the cube in the formula for the period into a square:

```diff
--- src/orbits/kepler.py
-    return 2 * math.pi * math.sqrt(a**3 / mu)
+    return 2 * math.pi * math.sqrt(a**2 / mu)
```

```console
$ ykn theory code
theories/kepler.theory.toml: A satellite on an ellipse around the Earth
  does NOT follow: code.period: orbits.kepler.period gives T
      T = 2*pi*sqrt(a^2/mu)
...
```

`ykn check --offline` now fails too. `ykn why orbits.ground.speed` says which laws a function rests on, and `ykn impact third_law` what has to be looked at again when a law does not hold.

## A page, and a second opinion

```sh
ykn theory page examples/theories/jacobi.theory.toml
ykn theory lean examples/theories --output Theories.lean
```

The first command draws a theory for people: every result is a sentence, below it the assumptions it needs, and behind each of them what happens without it. The page is written as `jacobi.html` where you are. If there is a file of that name the command stops; give the name with `--output` to overwrite it. The second one writes the derivations of equations as theorems for Lean. With Lean installed, `lean Theories.lean` checks them without YKN. The theorems of YKN's own examples are in [`formal/Theories.lean`](../formal/Theories.lean) and are built in CI.

## Write your own

```sh
ykn theory new science/lift
ykn theory check science/lift.theory.toml
```

The first command leaves a small example that works. Put your quantities, assumptions and results in its place. Some advice:

- Write the result first and run `check`. If you forgot an assumption, the counterexample shows it.
- Say `sign = "positive"` of a quantity that always is. Divisions and roots rest on it, and without it a result may not follow.
- Give a root such as a distance a name of its own: `r = sqrt(x^2 + y^2)` with `basis = "definition"`.
- Add an identity that is needed (`sin(2*a) = 2*sin(a)*cos(a)`) with `basis = "mathematics"`.
- If you want a root of a quadratic equation, say which one. A condition such as `x > -b/(2*a)` or an earlier result settles it; if nothing does, `missing` writes the condition that would.

To keep theories in a project, name them in `pyproject.toml`. `ykn check --offline` and `ykn doctor` then look at them too:

```toml
[tool.ykn]
theories = ["science"]
```

An assumption can be tied to a note (`note = "orbit.point_masses@1"`) or to a condition that methods use (`condition = "A.point_masses"`). Then `ykn verification assumptions --without A.point_masses` says which claims about code and which results of theories fall together with it.

To see this in a finished project, look at [the forty-nine theorems of Uncertis](../adoption/uncertis_theories.md) (in Turkish).

## Everything that a file can say

Quantity (`[quantities]`):

| Key | What it says |
|---|---|
| `means` | What the quantity is |
| `unit` | Its unit, such as `"kg*m^2/s"`. With units, those of all formulas are checked |
| `sign` | `positive`, `nonnegative`, `nonzero` or `any` (the default) |
| `varies` | `true`: it changes with time. Otherwise it is held constant |
| `time` | `true`: it is the time itself. There is at most one |
| `vector` | How many components it has: `3`, or `2` in a plane. It is the same for all vectors of a theory |
| `field` | `true`: it changes with the place too |
| `place` | `true`: it is a place itself, and is called `x`, `y` or `z`. Needed when a formula speaks of the place |
| `measured` | `true`: `laws` uses it |
| `between` | `[smallest, largest]` in its unit, for a bound on the error. There is no bound when kilometres and metres are mixed |

Assumption (`[assumptions.name]`):

| Key | What it says |
|---|---|
| `says` | The formula, an equation or an inequality |
| `basis` | Why it is made: one of the eight words above |
| `means` | What it means. The page shows this sentence |
| `momentary` | `true`: it holds at one moment only |
| `instead_of` | The assumption that it can take the place of. It is not in force until somebody asks for it |
| `off_by` | How far its two sides can be apart, in the unit of the formula |
| `source` | Where it is from |
| `note` | The note that records it, with its revision: `orbit.point_masses@1` |
| `condition` | The name of a condition that methods use: `A.point_masses` |

Result (`[results.name]`):

| Key | What it says |
|---|---|
| `says` | The formula that should follow |
| `means` | What it means |
| `using` | The assumptions and earlier results to derive it from. Without it, all assumptions in force, and results before it where that is needed |
| `because` | For an inequality only: an expression that is the difference of its two sides and shows its sign, such as `"-(a - b)^2"` |
| `source`, `note` | As for an assumption |

Function (`[code.name]`):

| Key | What it says |
|---|---|
| `function` | Its import name: `orbits.kepler.period` |
| `gives` | What it returns, in the words of the theory. A list for several numbers, a table for named parts: `{ period = "T", rate = "w" }` |
| `takes` | What its inputs and named constants are: `{ mean = "M", state = ["x", "y"] }`. One that is left out is the quantity of the same name |
| `given` | A value for an argument: `{ degree = 3 }`. The function is read for it |
| `using` | As for a result |
| `claim` | The claim that shows a function whose source cannot be read |
| `means` | What it means |

`because` helps when an inequality is not shown by itself. You write that the difference is a sum of squares, and YKN checks that it is and which sign it has.

## What an answer says, and what it does not

| Output | Meaning |
|---|---|
| `follows` | There is a checked derivation |
| `does NOT follow` | There are numbers that satisfy every assumption and break the result |
| `not shown` | There is certainly no derivation that only multiplies and adds; the result may still be true |
| `open` | The search reached its limit |

- **It does not say whether an assumption is true.** *Follows* means: true if the assumptions are.
- **It knows algebra only.** Fractions, roots, a few functions, vectors and the changes of fields are read. There is no integral, and boundary conditions and tensors cannot be written. Directions are straight and at right angles; an equation in spherical coordinates has to be written with `x`, `y` and `z`. Of a sine it knows identities such as those above and that it is at most 1. This is what "no contradiction, as far as algebra knows sin(theta)" in the example of the pendulum means.
- **With time in a theory, a counterexample is an instant.** It gives the values of the quantities and of their rates at that instant.
- **With fields, a counterexample is a point.** Its values satisfy the equations and their changes up to the second. That a solution exists around this point is not shown.
- **It never says *new*.** Whether a law that it finds is known is yours to look up.
