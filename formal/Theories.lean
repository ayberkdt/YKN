/-!
Theorems whose hypotheses are the assumptions of a theory, written by `ykn theory lean`.
Each proof is an identity between polynomials that Lean multiplies out (ADR-0046).
-/

open Lean.Grind

-- the theorems share one field, also those that need less of it
set_option linter.unusedSectionVars false
-- what a result divides by is said to be not 0, also where 1/0 = 0 would do for the proof
set_option linter.unusedVariables false
-- an identity with a hundred terms takes more than a tactic is given
set_option maxHeartbeats 4000000

namespace Theories

variable {Number : Type} [Field Number] [IsCharP Number 0]

/-- What multiplies to 0 and is not 0 leaves 0. -/
theorem cancel {a b : Number} (product : a * b = 0) (nonzero : a ≠ 0) : b = 0 := by
  rcases Field.of_mul_eq_zero product with zero | zero
  · exact absurd zero nonzero
  · exact zero

/-- One factor of a product, when the other one is not 0. -/
theorem solve {a b c : Number} (product : a * b = c) (nonzero : a ≠ 0) : b = c * a⁻¹ := by
  grind

/-- Two things are equal when nothing is left of their difference. -/
theorem equal {a b : Number} (apart : a - b = 0) : a = b := by
  grind

/-- What is left of the difference of two sides, times what both are divided by. -/
theorem put {a b c d w : Number} (apart : a = c * w + b) (done : c = d) : a = b + d * w := by
  grind

/-- The two sides of a result, when nothing is left. -/
theorem same {a b c w : Number} (apart : a = c * w + b) (done : c = 0) : a = b := by
  grind

/-! ## A capsule that comes back through the air -/

namespace capsule

/-- how much speed is lost depends on the density of the air alone -/
theorem slowing
    (H V V' beta g h' rho rho' s : Number)
    -- the air slows the capsule, gravity speeds it up
    (drag : V' = -rho * V^2 * 2⁻¹ * beta⁻¹ + g * s)
    -- gravity is small beside the drag
    (no_gravity : g = 0)
    -- the path is a straight line
    (straight : h' = -V * s)
    -- the air gets thinner with height at a steady rate
    (thin_air : rho' = -rho * h' * H⁻¹)
    -- a formula divides by it
    (nonzero_1 : beta ≠ 0)
    -- a formula divides by it
    (nonzero_2 : H ≠ 0)
    : ((1 * 2⁻¹) * H * V * rho' + V' * beta * s) * V⁻¹ * beta⁻¹ * s⁻¹ = 0 := by
  have zero_1 : ((1 * 2⁻¹) * V^2 * rho - beta * g * s + V' * beta : Number) = 0 := by clear no_gravity straight thin_air; grind
  have zero_2 := no_gravity
  have zero_3 : (V * s + h' : Number) = 0 := by clear drag no_gravity thin_air zero_1 zero_2; grind
  have zero_4 : (H * rho' + h' * rho : Number) = 0 := by clear drag no_gravity straight zero_1 zero_2 zero_3; grind
  have product : (((1 * 2⁻¹) * H * V * rho' + V' * beta * s) : Number) = 0 := by
    have identity : (((1 * 2⁻¹) * H * V * rho' + V' * beta * s) : Number) = (s) * ((1 * 2⁻¹) * V^2 * rho - beta * g * s + V' * beta) + (beta * s^2) * (g) + (-(1 * 2⁻¹) * V * rho) * (V * s + h') + ((1 * 2⁻¹) * V) * (H * rho' + h' * rho) := by clear drag no_gravity straight thin_air zero_1 zero_2 zero_3 zero_4; grind
    rw [identity, zero_1, zero_4, zero_3, zero_2]
    clear drag no_gravity straight thin_air zero_1 zero_2 zero_3 zero_4; grind
  have done : ((1 * 2⁻¹) * H * V * rho' + V' * beta * s : Number) = 0 := product
  clear product drag no_gravity straight thin_air zero_1 zero_2 zero_3 zero_4
  have apart : (((1 * 2⁻¹) * H * V * rho' + V' * beta * s) * V⁻¹ * beta⁻¹ * s⁻¹ : Number) = ((1 * 2⁻¹) * H * V * rho' + V' * beta * s) * (V⁻¹ * beta⁻¹ * s⁻¹) + 0 := by clear done nonzero_2; grind
  exact same apart done

/-- a heavier capsule brakes hardest lower down -/
theorem where_hardest
    (A' H V V' beta g h' rho rho' s : Number)
    -- the air slows the capsule, gravity speeds it up
    (drag : V' = -rho * V^2 * 2⁻¹ * beta⁻¹ + g * s)
    -- gravity is small beside the drag
    (no_gravity : g = 0)
    -- the path is a straight line
    (straight : h' = -V * s)
    -- the air gets thinner with height at a steady rate
    (thin_air : rho' = -rho * h' * H⁻¹)
    -- the rate of change of braking, worked out by YKN
    (braking_rate : -(1 * 2⁻¹) * V^2 * rho' - V * V' * rho + A' * beta = 0)
    -- the deceleration is at its largest
    (hardest : A' = 0)
    -- a formula divides by it
    (nonzero_1 : beta ≠ 0)
    -- a formula divides by it
    (nonzero_2 : H ≠ 0)
    -- because V > 0
    (nonzero_3 : V ≠ 0)
    -- because rho > 0
    (nonzero_4 : rho ≠ 0)
    : rho * H = beta * s := by
  have zero_1 : ((1 * 2⁻¹) * V^2 * rho - beta * g * s + V' * beta : Number) = 0 := by clear no_gravity straight thin_air braking_rate hardest; grind
  have zero_2 := no_gravity
  have zero_3 : (V * s + h' : Number) = 0 := by clear drag no_gravity thin_air braking_rate hardest zero_1 zero_2; grind
  have zero_4 : (H * rho' + h' * rho : Number) = 0 := by clear drag no_gravity straight braking_rate hardest zero_1 zero_2 zero_3; grind
  have zero_5 := braking_rate
  have zero_6 := hardest
  have product : ((rho) * ((V) * ((V) * ((V) * ((H * rho - beta * s))))) : Number) = 0 := by
    have identity : ((rho) * ((V) * ((V) * ((V) * ((H * rho - beta * s))))) : Number) = (2 * H * V * rho) * ((1 * 2⁻¹) * V^2 * rho - beta * g * s + V' * beta) + (2 * H * V * beta * rho * s) * (g) + (-V^2 * beta * rho) * (V * s + h') + (V^2 * beta) * (H * rho' + h' * rho) + (2 * H * beta) * (-(1 * 2⁻¹) * V^2 * rho' - V * V' * rho + A' * beta) + (-2 * H * beta^2) * (A') := by clear drag no_gravity straight thin_air braking_rate hardest zero_1 zero_2 zero_3 zero_4 zero_5 zero_6; grind
    rw [identity, zero_5, zero_1, zero_4, zero_3, zero_6, zero_2]
    clear drag no_gravity straight thin_air braking_rate hardest zero_1 zero_2 zero_3 zero_4 zero_5 zero_6; grind
  have done : (H * rho - beta * s : Number) = 0 := cancel (cancel (cancel (cancel (product) nonzero_4) nonzero_3) nonzero_3) nonzero_3
  clear product drag no_gravity straight thin_air braking_rate hardest zero_1 zero_2 zero_3 zero_4 zero_5 zero_6
  have apart : (rho * H : Number) = (H * rho - beta * s) * (1) + beta * s := by clear done nonzero_1 nonzero_2 nonzero_3 nonzero_4; grind
  exact same apart done

/-- how hard that is does not depend on the capsule -/
theorem how_hard
    (A A' H V V' beta g h' rho rho' s : Number)
    -- the air slows the capsule, gravity speeds it up
    (drag : V' = -rho * V^2 * 2⁻¹ * beta⁻¹ + g * s)
    -- gravity is small beside the drag
    (no_gravity : g = 0)
    -- the path is a straight line
    (straight : h' = -V * s)
    -- the air gets thinner with height at a steady rate
    (thin_air : rho' = -rho * h' * H⁻¹)
    (braking : A = rho * V^2 * 2⁻¹ * beta⁻¹)
    -- the rate of change of braking, worked out by YKN
    (braking_rate : -(1 * 2⁻¹) * V^2 * rho' - V * V' * rho + A' * beta = 0)
    -- the deceleration is at its largest
    (hardest : A' = 0)
    -- a formula divides by it
    (nonzero_1 : beta ≠ 0)
    -- a formula divides by it
    (nonzero_2 : H ≠ 0)
    -- because V > 0
    (nonzero_3 : V ≠ 0)
    -- because rho > 0
    (nonzero_4 : rho ≠ 0)
    : A = V^2 * s * 2⁻¹ * H⁻¹ := by
  have zero_1 : ((1 * 2⁻¹) * V^2 * rho - beta * g * s + V' * beta : Number) = 0 := by clear no_gravity straight thin_air braking braking_rate hardest; grind
  have zero_2 := no_gravity
  have zero_3 : (V * s + h' : Number) = 0 := by clear drag no_gravity thin_air braking braking_rate hardest zero_1 zero_2; grind
  have zero_4 : (H * rho' + h' * rho : Number) = 0 := by clear drag no_gravity straight braking braking_rate hardest zero_1 zero_2 zero_3; grind
  have zero_5 : (-(1 * 2⁻¹) * V^2 * rho + A * beta : Number) = 0 := by clear drag no_gravity straight thin_air braking_rate hardest zero_1 zero_2 zero_3 zero_4; grind
  have zero_6 := braking_rate
  have zero_7 := hardest
  have product : ((rho) * ((rho) * ((V) * ((V) * ((V) * ((-(1 * 2⁻¹) * V^2 * s + A * H)))))) : Number) = 0 := by
    have identity : ((rho) * ((rho) * ((V) * ((V) * ((V) * ((-(1 * 2⁻¹) * V^2 * s + A * H)))))) : Number) = (2 * A * H * V * rho) * ((1 * 2⁻¹) * V^2 * rho - beta * g * s + V' * beta) + (2 * A * H * V * beta * rho * s) * (g) + (-A * V^2 * beta * rho) * (V * s + h') + (A * V^2 * beta) * (H * rho' + h' * rho) + (V^3 * rho * s) * (-(1 * 2⁻¹) * V^2 * rho + A * beta) + (2 * A * H * beta) * (-(1 * 2⁻¹) * V^2 * rho' - V * V' * rho + A' * beta) + (-2 * A * H * beta^2) * (A') := by clear drag no_gravity straight thin_air braking braking_rate hardest zero_1 zero_2 zero_3 zero_4 zero_5 zero_6 zero_7; grind
    rw [identity, zero_6, zero_1, zero_5, zero_4, zero_3, zero_7, zero_2]
    clear drag no_gravity straight thin_air braking braking_rate hardest zero_1 zero_2 zero_3 zero_4 zero_5 zero_6 zero_7; grind
  have done : (-(1 * 2⁻¹) * V^2 * s + A * H : Number) = 0 := cancel (cancel (cancel (cancel (cancel (product) nonzero_4) nonzero_4) nonzero_3) nonzero_3) nonzero_3
  clear product drag no_gravity straight thin_air braking braking_rate hardest zero_1 zero_2 zero_3 zero_4 zero_5 zero_6 zero_7
  have apart : (A : Number) = (-(1 * 2⁻¹) * V^2 * s + A * H) * (H⁻¹) + V^2 * s * 2⁻¹ * H⁻¹ := by clear done nonzero_1 nonzero_3 nonzero_4; grind
  exact same apart done

end capsule

/-! ## A spacecraft that flies past a planet -/

namespace flyby

/-- how far away the spacecraft is, without a root -/
theorem radius
    (a e exp_1 exp_2 r sqrt_3 sqrt_4 x y : Number)
    -- the orbit is a hyperbola with the planet at a focus
    (along : x = a * (e - (exp_2 + exp_1) * 2⁻¹))
    -- the same hyperbola
    (across : y = a * sqrt_3 * ((exp_2 - exp_1) * 2⁻¹))
    (distance : r = sqrt_4)
    -- exp(-F) = exp(F)^(-1)
    (fact_4 : exp_1 * exp_2 - 1 = 0)
    -- sqrt(e^2 - 1)^2 = e^2 - 1
    (fact_5 : -e^2 + sqrt_3^2 + 1 = 0)
    -- sqrt(x^2 + y^2)^2 = x^2 + y^2
    (fact_6 : sqrt_4^2 - x^2 - y^2 = 0)
    -- because a > 0, sqrt(x^2 + y^2) >= 0, r >= 0, 1/2*e*exp(-F) + 1/2*e*exp(F) - 1 > 0
    (nonzero_1 : a * e * exp_1 + a * e * exp_2 - 2 * a + 2 * r ≠ 0)
    : r = a * (e * ((exp_2 + exp_1) * 2⁻¹) - 1) := by
  have zero_1 : (-a * e + (1 * 2⁻¹) * a * exp_1 + (1 * 2⁻¹) * a * exp_2 + x : Number) = 0 := by clear across distance fact_4 fact_5 fact_6; grind
  have zero_2 : ((1 * 2⁻¹) * a * exp_1 * sqrt_3 - (1 * 2⁻¹) * a * exp_2 * sqrt_3 + y : Number) = 0 := by clear along distance fact_4 fact_5 fact_6 zero_1; grind
  have zero_3 : (r - sqrt_4 : Number) = 0 := by clear along across fact_4 fact_5 fact_6 zero_1 zero_2; grind
  have zero_4 := fact_4
  have zero_5 := fact_5
  have zero_6 := fact_6
  have product : ((a * e * exp_1 + a * e * exp_2 - 2 * a + 2 * r) * ((-(1 * 2⁻¹) * a * e * exp_1 - (1 * 2⁻¹) * a * e * exp_2 + a + r)) : Number) = 0 := by
    have identity : ((a * e * exp_1 + a * e * exp_2 - 2 * a + 2 * r) * ((-(1 * 2⁻¹) * a * e * exp_1 - (1 * 2⁻¹) * a * e * exp_2 + a + r)) : Number) = (2 * a * e - a * exp_1 - a * exp_2 + 2 * x) * (-a * e + (1 * 2⁻¹) * a * exp_1 + (1 * 2⁻¹) * a * exp_2 + x) + (-a * exp_1 * sqrt_3 + a * exp_2 * sqrt_3 + 2 * y) * ((1 * 2⁻¹) * a * exp_1 * sqrt_3 - (1 * 2⁻¹) * a * exp_2 * sqrt_3 + y) + (2 * r + 2 * sqrt_4) * (r - sqrt_4) + (-2 * a^2 * e^2 + 2 * a^2) * (exp_1 * exp_2 - 1) + ((1 * 2⁻¹) * a^2 * exp_1^2 - a^2 * exp_1 * exp_2 + (1 * 2⁻¹) * a^2 * exp_2^2) * (-e^2 + sqrt_3^2 + 1) + (2) * (sqrt_4^2 - x^2 - y^2) := by clear along across distance fact_4 fact_5 fact_6 zero_1 zero_2 zero_3 zero_4 zero_5 zero_6; grind
    rw [identity, zero_2, zero_1, zero_6, zero_5, zero_4, zero_3]
    clear along across distance fact_4 fact_5 fact_6 zero_1 zero_2 zero_3 zero_4 zero_5 zero_6; grind
  have done : (-(1 * 2⁻¹) * a * e * exp_1 - (1 * 2⁻¹) * a * e * exp_2 + a + r : Number) = 0 := cancel (product) nonzero_1
  clear product along across distance fact_4 fact_5 fact_6 zero_1 zero_2 zero_3 zero_4 zero_5 zero_6
  have apart : (r : Number) = (-(1 * 2⁻¹) * a * e * exp_1 - (1 * 2⁻¹) * a * e * exp_2 + a + r) * (1) + a * (e * ((exp_2 + exp_1) * 2⁻¹) - 1) := by clear done nonzero_1; grind
  exact same apart done

/-- the vis-viva law of an open orbit: far away it still has the speed sqrt(mu/a) -/
theorem energy
    (F' N' a e exp_1 exp_2 mu n r sqrt_3 sqrt_4 v x' y' : Number)
    -- Kepler's third law, as for an ellipse
    (third_law : n^2 * a^3 = mu)
    -- the rate of change of even, worked out by YKN
    (even_rate : N' - n = 0)
    -- the rate of change of kepler, worked out by YKN
    (kepler_rate : -(1 * 2⁻¹) * F' * e * exp_1 - (1 * 2⁻¹) * F' * e * exp_2 + F' + N' = 0)
    -- the rate of change of along, worked out by YKN
    (along_rate : -(1 * 2⁻¹) * F' * a * exp_1 + (1 * 2⁻¹) * F' * a * exp_2 + x' = 0)
    -- the rate of change of across, worked out by YKN
    (across_rate : -(1 * 2⁻¹) * F' * a * exp_1 * sqrt_3 - (1 * 2⁻¹) * F' * a * exp_2 * sqrt_3 + y' = 0)
    (speed : v = sqrt_4)
    -- how far away the spacecraft is, without a root
    (radius : r = a * (e * ((exp_2 + exp_1) * 2⁻¹) - 1))
    -- exp(-F) = exp(F)^(-1)
    (fact_8 : exp_1 * exp_2 - 1 = 0)
    -- sqrt(e^2 - 1)^2 = e^2 - 1
    (fact_9 : -e^2 + sqrt_3^2 + 1 = 0)
    -- sqrt(x'^2 + y'^2)^2 = x'^2 + y'^2
    (fact_10 : sqrt_4^2 - x'^2 - y'^2 = 0)
    -- the result divides by it
    (nonzero_1 : r ≠ 0)
    -- the result divides by it
    (nonzero_2 : a ≠ 0)
    : v^2 = mu * (2 * r⁻¹ + 1 * a⁻¹) := by
  have zero_1 : (a^3 * n^2 - mu : Number) = 0 := by clear even_rate kepler_rate along_rate across_rate speed radius fact_8 fact_9 fact_10; grind
  have zero_2 := even_rate
  have zero_3 := kepler_rate
  have zero_4 := along_rate
  have zero_5 := across_rate
  have zero_6 : (-sqrt_4 + v : Number) = 0 := by clear third_law even_rate kepler_rate along_rate across_rate radius fact_8 fact_9 fact_10 zero_1 zero_2 zero_3 zero_4 zero_5; grind
  have zero_7 : (-(1 * 2⁻¹) * a * e * exp_1 - (1 * 2⁻¹) * a * e * exp_2 + a + r : Number) = 0 := by clear third_law even_rate kepler_rate along_rate across_rate speed fact_8 fact_9 fact_10 zero_1 zero_2 zero_3 zero_4 zero_5 zero_6; grind
  have zero_8 := fact_8
  have zero_9 := fact_9
  have zero_10 := fact_10
  have product : ((a * r * v^2 - 2 * a * mu - mu * r) : Number) = 0 := by
    have identity : ((a * r * v^2 - 2 * a * mu - mu * r) : Number) = (2 * a + r) * (a^3 * n^2 - mu) + (F' * a^4 * e * exp_1 + F' * a^4 * e * exp_2 + (1 * 2⁻¹) * F' * a^3 * e * exp_1 * r + (1 * 2⁻¹) * F' * a^3 * e * exp_2 * r - 2 * F' * a^4 - F' * a^3 * r + 2 * a^4 * n + a^3 * n * r) * (N' - n) + (-F' * a^4 * e * exp_1 - F' * a^4 * e * exp_2 - (1 * 2⁻¹) * F' * a^3 * e * exp_1 * r - (1 * 2⁻¹) * F' * a^3 * e * exp_2 * r + 2 * F' * a^4 + F' * a^3 * r - 2 * a^4 * n - a^3 * n * r) * (-(1 * 2⁻¹) * F' * e * exp_1 - (1 * 2⁻¹) * F' * e * exp_2 + F' + N') + ((1 * 4⁻¹) * F' * a^3 * e * exp_1^2 - (1 * 4⁻¹) * F' * a^3 * e * exp_2^2 - (1 * 2⁻¹) * F' * a^3 * exp_1 + (1 * 2⁻¹) * F' * a^3 * exp_2 + (1 * 2⁻¹) * a^2 * e * exp_1 * x' + (1 * 2⁻¹) * a^2 * e * exp_2 * x' - a^2 * x') * (-(1 * 2⁻¹) * F' * a * exp_1 + (1 * 2⁻¹) * F' * a * exp_2 + x') + ((1 * 4⁻¹) * F' * a^3 * e * exp_1^2 * sqrt_3 + (1 * 2⁻¹) * F' * a^3 * e * exp_1 * exp_2 * sqrt_3 + (1 * 4⁻¹) * F' * a^3 * e * exp_2^2 * sqrt_3 - (1 * 2⁻¹) * F' * a^3 * exp_1 * sqrt_3 - (1 * 2⁻¹) * F' * a^3 * exp_2 * sqrt_3 + (1 * 2⁻¹) * a^2 * e * exp_1 * y' + (1 * 2⁻¹) * a^2 * e * exp_2 * y' - a^2 * y') * (-(1 * 2⁻¹) * F' * a * exp_1 * sqrt_3 - (1 * 2⁻¹) * F' * a * exp_2 * sqrt_3 + y') + ((1 * 2⁻¹) * a^2 * e * exp_1 * sqrt_4 + (1 * 2⁻¹) * a^2 * e * exp_1 * v + (1 * 2⁻¹) * a^2 * e * exp_2 * sqrt_4 + (1 * 2⁻¹) * a^2 * e * exp_2 * v - a^2 * sqrt_4 - a^2 * v) * (-sqrt_4 + v) + (-(1 * 4⁻¹) * F'^2 * a^3 * e^2 * exp_1^2 - (1 * 4⁻¹) * F'^2 * a^3 * e^2 * exp_2^2 - (1 * 2⁻¹) * F'^2 * a^3 * e^2 + F'^2 * a^3 * e * exp_1 + F'^2 * a^3 * e * exp_2 - F'^2 * a^3 + a * v^2) * (-(1 * 2⁻¹) * a * e * exp_1 - (1 * 2⁻¹) * a * e * exp_2 + a + r) + ((1 * 4⁻¹) * F'^2 * a^4 * e * exp_1 * sqrt_3^2 + (1 * 4⁻¹) * F'^2 * a^4 * e * exp_2 * sqrt_3^2 - (1 * 4⁻¹) * F'^2 * a^4 * e * exp_1 - (1 * 4⁻¹) * F'^2 * a^4 * e * exp_2 - (1 * 2⁻¹) * F'^2 * a^4 * sqrt_3^2 - (1 * 2⁻¹) * F'^2 * a^3 * e^2 * r + (1 * 2⁻¹) * F'^2 * a^4) * (exp_1 * exp_2 - 1) + ((1 * 8⁻¹) * F'^2 * a^4 * e * exp_1^3 + (1 * 8⁻¹) * F'^2 * a^4 * e * exp_1^2 * exp_2 + (1 * 8⁻¹) * F'^2 * a^4 * e * exp_1 * exp_2^2 + (1 * 8⁻¹) * F'^2 * a^4 * e * exp_2^3 + (1 * 4⁻¹) * F'^2 * a^4 * e * exp_1 + (1 * 4⁻¹) * F'^2 * a^4 * e * exp_2 - (1 * 4⁻¹) * F'^2 * a^4 * exp_1^2 - (1 * 4⁻¹) * F'^2 * a^4 * exp_2^2 - (1 * 2⁻¹) * F'^2 * a^4) * (-e^2 + sqrt_3^2 + 1) + ((1 * 2⁻¹) * a^2 * e * exp_1 + (1 * 2⁻¹) * a^2 * e * exp_2 - a^2) * (sqrt_4^2 - x'^2 - y'^2) := by clear third_law even_rate kepler_rate along_rate across_rate speed radius fact_8 fact_9 fact_10 zero_1 zero_2 zero_3 zero_4 zero_5 zero_6 zero_7 zero_8 zero_9 zero_10; grind
    rw [identity, zero_5, zero_3, zero_7, zero_4, zero_10, zero_9, zero_8, zero_1, zero_6, zero_2]
    clear third_law even_rate kepler_rate along_rate across_rate speed radius fact_8 fact_9 fact_10 zero_1 zero_2 zero_3 zero_4 zero_5 zero_6 zero_7 zero_8 zero_9 zero_10; grind
  have done : (a * r * v^2 - 2 * a * mu - mu * r : Number) = 0 := product
  clear product third_law even_rate kepler_rate along_rate across_rate speed radius fact_8 fact_9 fact_10 zero_1 zero_2 zero_3 zero_4 zero_5 zero_6 zero_7 zero_8 zero_9 zero_10
  have apart : (v^2 : Number) = (a * r * v^2 - 2 * a * mu - mu * r) * (a⁻¹ * r⁻¹) + mu * (2 * r⁻¹ + 1 * a⁻¹) := by clear done; grind
  exact same apart done

/-- the line to the planet sweeps equal areas in equal times -/
theorem areas
    (F' N' a e exp_1 exp_2 h mu n sqrt_3 x x' y y' : Number)
    -- Kepler's third law, as for an ellipse
    (third_law : n^2 * a^3 = mu)
    -- the rate of change of even, worked out by YKN
    (even_rate : N' - n = 0)
    -- the rate of change of kepler, worked out by YKN
    (kepler_rate : -(1 * 2⁻¹) * F' * e * exp_1 - (1 * 2⁻¹) * F' * e * exp_2 + F' + N' = 0)
    -- the orbit is a hyperbola with the planet at a focus
    (along : x = a * (e - (exp_2 + exp_1) * 2⁻¹))
    -- the rate of change of along, worked out by YKN
    (along_rate : -(1 * 2⁻¹) * F' * a * exp_1 + (1 * 2⁻¹) * F' * a * exp_2 + x' = 0)
    -- the same hyperbola
    (across : y = a * sqrt_3 * ((exp_2 - exp_1) * 2⁻¹))
    -- the rate of change of across, worked out by YKN
    (across_rate : -(1 * 2⁻¹) * F' * a * exp_1 * sqrt_3 - (1 * 2⁻¹) * F' * a * exp_2 * sqrt_3 + y' = 0)
    (momentum : h = x * y' - y * x')
    -- exp(-F) = exp(F)^(-1)
    (fact_9 : exp_1 * exp_2 - 1 = 0)
    -- sqrt(e^2 - 1)^2 = e^2 - 1
    (fact_10 : -e^2 + sqrt_3^2 + 1 = 0)
    : h^2 = mu * a * (e^2 - 1) := by
  have zero_1 : (a^3 * n^2 - mu : Number) = 0 := by clear even_rate kepler_rate along along_rate across across_rate momentum fact_9 fact_10; grind
  have zero_2 := even_rate
  have zero_3 := kepler_rate
  have zero_4 : (-a * e + (1 * 2⁻¹) * a * exp_1 + (1 * 2⁻¹) * a * exp_2 + x : Number) = 0 := by clear third_law even_rate kepler_rate along_rate across across_rate momentum fact_9 fact_10 zero_1 zero_2 zero_3; grind
  have zero_5 := along_rate
  have zero_6 : ((1 * 2⁻¹) * a * exp_1 * sqrt_3 - (1 * 2⁻¹) * a * exp_2 * sqrt_3 + y : Number) = 0 := by clear third_law even_rate kepler_rate along along_rate across_rate momentum fact_9 fact_10 zero_1 zero_2 zero_3 zero_4 zero_5; grind
  have zero_7 := across_rate
  have zero_8 : (-x * y' + x' * y + h : Number) = 0 := by clear third_law even_rate kepler_rate along along_rate across across_rate fact_9 fact_10 zero_1 zero_2 zero_3 zero_4 zero_5 zero_6 zero_7; grind
  have zero_9 := fact_9
  have zero_10 := fact_10
  have product : ((-a * e^2 * mu + a * mu + h^2) : Number) = 0 := by
    have identity : ((-a * e^2 * mu + a * mu + h^2) : Number) = (a * sqrt_3^2) * (a^3 * n^2 - mu) + (a^4 * n * sqrt_3^2 + a^2 * h * sqrt_3) * (N' - n) + (-a^4 * n * sqrt_3^2 - a^2 * h * sqrt_3) * (-(1 * 2⁻¹) * F' * e * exp_1 - (1 * 2⁻¹) * F' * e * exp_2 + F' + N') + ((1 * 2⁻¹) * F' * a^3 * exp_1 * n * sqrt_3^2 + (1 * 2⁻¹) * F' * a^3 * exp_2 * n * sqrt_3^2 + (1 * 2⁻¹) * F' * a * exp_1 * h * sqrt_3 + (1 * 2⁻¹) * F' * a * exp_2 * h * sqrt_3) * (-a * e + (1 * 2⁻¹) * a * exp_1 + (1 * 2⁻¹) * a * exp_2 + x) + ((1 * 2⁻¹) * a^3 * exp_1 * n * sqrt_3^2 - (1 * 2⁻¹) * a^3 * exp_2 * n * sqrt_3^2 + (1 * 2⁻¹) * a * exp_1 * h * sqrt_3 - (1 * 2⁻¹) * a * exp_2 * h * sqrt_3) * (-(1 * 2⁻¹) * F' * a * exp_1 + (1 * 2⁻¹) * F' * a * exp_2 + x') + (-a^2 * n * sqrt_3 * x' - h * x') * ((1 * 2⁻¹) * a * exp_1 * sqrt_3 - (1 * 2⁻¹) * a * exp_2 * sqrt_3 + y) + (a^2 * n * sqrt_3 * x + h * x) * (-(1 * 2⁻¹) * F' * a * exp_1 * sqrt_3 - (1 * 2⁻¹) * F' * a * exp_2 * sqrt_3 + y') + (a^2 * n * sqrt_3 + h) * (-x * y' + x' * y + h) + (-F' * a^4 * n * sqrt_3^2 - F' * a^2 * h * sqrt_3) * (exp_1 * exp_2 - 1) + (a * mu) * (-e^2 + sqrt_3^2 + 1) := by clear third_law even_rate kepler_rate along along_rate across across_rate momentum fact_9 fact_10 zero_1 zero_2 zero_3 zero_4 zero_5 zero_6 zero_7 zero_8 zero_9 zero_10; grind
    rw [identity, zero_7, zero_6, zero_3, zero_5, zero_4, zero_8, zero_10, zero_9, zero_1, zero_2]
    clear third_law even_rate kepler_rate along along_rate across across_rate momentum fact_9 fact_10 zero_1 zero_2 zero_3 zero_4 zero_5 zero_6 zero_7 zero_8 zero_9 zero_10; grind
  have done : (-a * e^2 * mu + a * mu + h^2 : Number) = 0 := product
  clear product third_law even_rate kepler_rate along along_rate across across_rate momentum fact_9 fact_10 zero_1 zero_2 zero_3 zero_4 zero_5 zero_6 zero_7 zero_8 zero_9 zero_10
  have apart : (h^2 : Number) = (-a * e^2 * mu + a * mu + h^2) * (1) + mu * a * (e^2 - 1) := by clear done; grind
  exact same apart done

end flyby

/-! ## A fluid without friction -/

namespace ideal_fluid

/-- energy of motion only moves from place to place -/
theorem energy
    (p p_x p_y p_z rho rho' rho_x rho_y rho_z v_x v_x' v_x_x v_x_y v_x_z v_y v_y' v_y_x v_y_y v_y_z v_z v_z' v_z_x v_z_y v_z_z : Number)
    -- no fluid is made and none is lost
    (mass : rho' + (rho * v_x_x + rho_x * v_x) + (rho * v_y_y + rho_y * v_y) + (rho * v_z_z + rho_z * v_z) = 0)
    -- only pressure moves the fluid, there is no friction
    (newton_x : rho * (v_x' + v_x * v_x_x + v_y * v_x_y + v_z * v_x_z) = -p_x)
    -- only pressure moves the fluid, there is no friction
    (newton_y : rho * (v_y' + v_x * v_y_x + v_y * v_y_y + v_z * v_y_z) = -p_y)
    -- only pressure moves the fluid, there is no friction
    (newton_z : rho * (v_z' + v_x * v_z_x + v_y * v_z_y + v_z * v_z_z) = -p_z)
    -- the fluid cannot be squeezed
    (incompressible : v_x_x + v_y_y + v_z_z = 0)
    : (rho * v_x * v_x' + rho * v_y * v_y' + rho * v_z * v_z' + (1 * 2⁻¹) * rho' * v_x^2 + (1 * 2⁻¹) * rho' * v_y^2 + (1 * 2⁻¹) * rho' * v_z^2) + ((3 * 2⁻¹) * rho * v_x^2 * v_x_x + rho * v_x * v_y * v_y_x + rho * v_x * v_z * v_z_x + (1 * 2⁻¹) * rho * v_x_x * v_y^2 + (1 * 2⁻¹) * rho * v_x_x * v_z^2 + (1 * 2⁻¹) * rho_x * v_x^3 + (1 * 2⁻¹) * rho_x * v_x * v_y^2 + (1 * 2⁻¹) * rho_x * v_x * v_z^2 + p * v_x_x + p_x * v_x) + ((1 * 2⁻¹) * rho * v_x^2 * v_y_y + rho * v_x * v_x_y * v_y + (3 * 2⁻¹) * rho * v_y^2 * v_y_y + rho * v_y * v_z * v_z_y + (1 * 2⁻¹) * rho * v_y_y * v_z^2 + (1 * 2⁻¹) * rho_y * v_x^2 * v_y + (1 * 2⁻¹) * rho_y * v_y^3 + (1 * 2⁻¹) * rho_y * v_y * v_z^2 + p * v_y_y + p_y * v_y) + ((1 * 2⁻¹) * rho * v_x^2 * v_z_z + rho * v_x * v_x_z * v_z + (1 * 2⁻¹) * rho * v_y^2 * v_z_z + rho * v_y * v_y_z * v_z + (3 * 2⁻¹) * rho * v_z^2 * v_z_z + (1 * 2⁻¹) * rho_z * v_x^2 * v_z + (1 * 2⁻¹) * rho_z * v_y^2 * v_z + (1 * 2⁻¹) * rho_z * v_z^3 + p * v_z_z + p_z * v_z) = 0 := by
  have zero_1 : (rho * v_x_x + rho * v_y_y + rho * v_z_z + rho_x * v_x + rho_y * v_y + rho_z * v_z + rho' : Number) = 0 := by clear newton_x newton_y newton_z incompressible; grind
  have zero_2 : (rho * v_x * v_x_x + rho * v_x_y * v_y + rho * v_x_z * v_z + rho * v_x' + p_x : Number) = 0 := by clear mass newton_y newton_z incompressible zero_1; grind
  have zero_3 : (rho * v_x * v_y_x + rho * v_y * v_y_y + rho * v_y_z * v_z + rho * v_y' + p_y : Number) = 0 := by clear mass newton_x newton_z incompressible zero_1 zero_2; grind
  have zero_4 : (rho * v_x * v_z_x + rho * v_y * v_z_y + rho * v_z * v_z_z + rho * v_z' + p_z : Number) = 0 := by clear mass newton_x newton_y incompressible zero_1 zero_2 zero_3; grind
  have zero_5 := incompressible
  have product : (((3 * 2⁻¹) * rho * v_x^2 * v_x_x + (1 * 2⁻¹) * rho * v_x^2 * v_y_y + (1 * 2⁻¹) * rho * v_x^2 * v_z_z + rho * v_x * v_x_y * v_y + rho * v_x * v_x_z * v_z + rho * v_x * v_y * v_y_x + rho * v_x * v_z * v_z_x + (1 * 2⁻¹) * rho * v_x_x * v_y^2 + (1 * 2⁻¹) * rho * v_x_x * v_z^2 + (3 * 2⁻¹) * rho * v_y^2 * v_y_y + (1 * 2⁻¹) * rho * v_y^2 * v_z_z + rho * v_y * v_y_z * v_z + rho * v_y * v_z * v_z_y + (1 * 2⁻¹) * rho * v_y_y * v_z^2 + (3 * 2⁻¹) * rho * v_z^2 * v_z_z + (1 * 2⁻¹) * rho_x * v_x^3 + (1 * 2⁻¹) * rho_x * v_x * v_y^2 + (1 * 2⁻¹) * rho_x * v_x * v_z^2 + (1 * 2⁻¹) * rho_y * v_x^2 * v_y + (1 * 2⁻¹) * rho_y * v_y^3 + (1 * 2⁻¹) * rho_y * v_y * v_z^2 + (1 * 2⁻¹) * rho_z * v_x^2 * v_z + (1 * 2⁻¹) * rho_z * v_y^2 * v_z + (1 * 2⁻¹) * rho_z * v_z^3 + rho * v_x * v_x' + rho * v_y * v_y' + rho * v_z * v_z' + (1 * 2⁻¹) * rho' * v_x^2 + (1 * 2⁻¹) * rho' * v_y^2 + (1 * 2⁻¹) * rho' * v_z^2 + p * v_x_x + p * v_y_y + p * v_z_z + p_x * v_x + p_y * v_y + p_z * v_z) : Number) = 0 := by
    have identity : (((3 * 2⁻¹) * rho * v_x^2 * v_x_x + (1 * 2⁻¹) * rho * v_x^2 * v_y_y + (1 * 2⁻¹) * rho * v_x^2 * v_z_z + rho * v_x * v_x_y * v_y + rho * v_x * v_x_z * v_z + rho * v_x * v_y * v_y_x + rho * v_x * v_z * v_z_x + (1 * 2⁻¹) * rho * v_x_x * v_y^2 + (1 * 2⁻¹) * rho * v_x_x * v_z^2 + (3 * 2⁻¹) * rho * v_y^2 * v_y_y + (1 * 2⁻¹) * rho * v_y^2 * v_z_z + rho * v_y * v_y_z * v_z + rho * v_y * v_z * v_z_y + (1 * 2⁻¹) * rho * v_y_y * v_z^2 + (3 * 2⁻¹) * rho * v_z^2 * v_z_z + (1 * 2⁻¹) * rho_x * v_x^3 + (1 * 2⁻¹) * rho_x * v_x * v_y^2 + (1 * 2⁻¹) * rho_x * v_x * v_z^2 + (1 * 2⁻¹) * rho_y * v_x^2 * v_y + (1 * 2⁻¹) * rho_y * v_y^3 + (1 * 2⁻¹) * rho_y * v_y * v_z^2 + (1 * 2⁻¹) * rho_z * v_x^2 * v_z + (1 * 2⁻¹) * rho_z * v_y^2 * v_z + (1 * 2⁻¹) * rho_z * v_z^3 + rho * v_x * v_x' + rho * v_y * v_y' + rho * v_z * v_z' + (1 * 2⁻¹) * rho' * v_x^2 + (1 * 2⁻¹) * rho' * v_y^2 + (1 * 2⁻¹) * rho' * v_z^2 + p * v_x_x + p * v_y_y + p * v_z_z + p_x * v_x + p_y * v_y + p_z * v_z) : Number) = ((1 * 2⁻¹) * v_x^2 + (1 * 2⁻¹) * v_y^2 + (1 * 2⁻¹) * v_z^2) * (rho * v_x_x + rho * v_y_y + rho * v_z_z + rho_x * v_x + rho_y * v_y + rho_z * v_z + rho') + (v_x) * (rho * v_x * v_x_x + rho * v_x_y * v_y + rho * v_x_z * v_z + rho * v_x' + p_x) + (v_y) * (rho * v_x * v_y_x + rho * v_y * v_y_y + rho * v_y_z * v_z + rho * v_y' + p_y) + (v_z) * (rho * v_x * v_z_x + rho * v_y * v_z_y + rho * v_z * v_z_z + rho * v_z' + p_z) + (p) * (v_x_x + v_y_y + v_z_z) := by clear mass newton_x newton_y newton_z incompressible zero_1 zero_2 zero_3 zero_4 zero_5; grind
    rw [identity, zero_1, zero_2, zero_3, zero_4, zero_5]
    clear mass newton_x newton_y newton_z incompressible zero_1 zero_2 zero_3 zero_4 zero_5; grind
  have done : ((3 * 2⁻¹) * rho * v_x^2 * v_x_x + (1 * 2⁻¹) * rho * v_x^2 * v_y_y + (1 * 2⁻¹) * rho * v_x^2 * v_z_z + rho * v_x * v_x_y * v_y + rho * v_x * v_x_z * v_z + rho * v_x * v_y * v_y_x + rho * v_x * v_z * v_z_x + (1 * 2⁻¹) * rho * v_x_x * v_y^2 + (1 * 2⁻¹) * rho * v_x_x * v_z^2 + (3 * 2⁻¹) * rho * v_y^2 * v_y_y + (1 * 2⁻¹) * rho * v_y^2 * v_z_z + rho * v_y * v_y_z * v_z + rho * v_y * v_z * v_z_y + (1 * 2⁻¹) * rho * v_y_y * v_z^2 + (3 * 2⁻¹) * rho * v_z^2 * v_z_z + (1 * 2⁻¹) * rho_x * v_x^3 + (1 * 2⁻¹) * rho_x * v_x * v_y^2 + (1 * 2⁻¹) * rho_x * v_x * v_z^2 + (1 * 2⁻¹) * rho_y * v_x^2 * v_y + (1 * 2⁻¹) * rho_y * v_y^3 + (1 * 2⁻¹) * rho_y * v_y * v_z^2 + (1 * 2⁻¹) * rho_z * v_x^2 * v_z + (1 * 2⁻¹) * rho_z * v_y^2 * v_z + (1 * 2⁻¹) * rho_z * v_z^3 + rho * v_x * v_x' + rho * v_y * v_y' + rho * v_z * v_z' + (1 * 2⁻¹) * rho' * v_x^2 + (1 * 2⁻¹) * rho' * v_y^2 + (1 * 2⁻¹) * rho' * v_z^2 + p * v_x_x + p * v_y_y + p * v_z_z + p_x * v_x + p_y * v_y + p_z * v_z : Number) = 0 := product
  clear product mass newton_x newton_y newton_z incompressible zero_1 zero_2 zero_3 zero_4 zero_5
  have apart : (((rho * v_x * v_x' + rho * v_y * v_y' + rho * v_z * v_z' + (1 * 2⁻¹) * rho' * v_x^2 + (1 * 2⁻¹) * rho' * v_y^2 + (1 * 2⁻¹) * rho' * v_z^2) + ((3 * 2⁻¹) * rho * v_x^2 * v_x_x + rho * v_x * v_y * v_y_x + rho * v_x * v_z * v_z_x + (1 * 2⁻¹) * rho * v_x_x * v_y^2 + (1 * 2⁻¹) * rho * v_x_x * v_z^2 + (1 * 2⁻¹) * rho_x * v_x^3 + (1 * 2⁻¹) * rho_x * v_x * v_y^2 + (1 * 2⁻¹) * rho_x * v_x * v_z^2 + p * v_x_x + p_x * v_x) + ((1 * 2⁻¹) * rho * v_x^2 * v_y_y + rho * v_x * v_x_y * v_y + (3 * 2⁻¹) * rho * v_y^2 * v_y_y + rho * v_y * v_z * v_z_y + (1 * 2⁻¹) * rho * v_y_y * v_z^2 + (1 * 2⁻¹) * rho_y * v_x^2 * v_y + (1 * 2⁻¹) * rho_y * v_y^3 + (1 * 2⁻¹) * rho_y * v_y * v_z^2 + p * v_y_y + p_y * v_y) + ((1 * 2⁻¹) * rho * v_x^2 * v_z_z + rho * v_x * v_x_z * v_z + (1 * 2⁻¹) * rho * v_y^2 * v_z_z + rho * v_y * v_y_z * v_z + (3 * 2⁻¹) * rho * v_z^2 * v_z_z + (1 * 2⁻¹) * rho_z * v_x^2 * v_z + (1 * 2⁻¹) * rho_z * v_y^2 * v_z + (1 * 2⁻¹) * rho_z * v_z^3 + p * v_z_z + p_z * v_z)) : Number) = ((3 * 2⁻¹) * rho * v_x^2 * v_x_x + (1 * 2⁻¹) * rho * v_x^2 * v_y_y + (1 * 2⁻¹) * rho * v_x^2 * v_z_z + rho * v_x * v_x_y * v_y + rho * v_x * v_x_z * v_z + rho * v_x * v_y * v_y_x + rho * v_x * v_z * v_z_x + (1 * 2⁻¹) * rho * v_x_x * v_y^2 + (1 * 2⁻¹) * rho * v_x_x * v_z^2 + (3 * 2⁻¹) * rho * v_y^2 * v_y_y + (1 * 2⁻¹) * rho * v_y^2 * v_z_z + rho * v_y * v_y_z * v_z + rho * v_y * v_z * v_z_y + (1 * 2⁻¹) * rho * v_y_y * v_z^2 + (3 * 2⁻¹) * rho * v_z^2 * v_z_z + (1 * 2⁻¹) * rho_x * v_x^3 + (1 * 2⁻¹) * rho_x * v_x * v_y^2 + (1 * 2⁻¹) * rho_x * v_x * v_z^2 + (1 * 2⁻¹) * rho_y * v_x^2 * v_y + (1 * 2⁻¹) * rho_y * v_y^3 + (1 * 2⁻¹) * rho_y * v_y * v_z^2 + (1 * 2⁻¹) * rho_z * v_x^2 * v_z + (1 * 2⁻¹) * rho_z * v_y^2 * v_z + (1 * 2⁻¹) * rho_z * v_z^3 + rho * v_x * v_x' + rho * v_y * v_y' + rho * v_z * v_z' + (1 * 2⁻¹) * rho' * v_x^2 + (1 * 2⁻¹) * rho' * v_y^2 + (1 * 2⁻¹) * rho' * v_z^2 + p * v_x_x + p * v_y_y + p * v_z_z + p_x * v_x + p_y * v_y + p_z * v_z) * (1) + 0 := by clear done; grind
  exact same apart done

/-- where the fluid does not turn it does not begin to (x component) -/
theorem helmholtz.x
    (p_yz rho rho_y rho_z v_x v_x_x v_x_y v_x_z v_y v_y' v_y_x v_y_xz v_y_y v_y_yz v_y_z v_y_z' v_y_zz v_z v_z' v_z_x v_z_xy v_z_y v_z_y' v_z_yy v_z_yz v_z_z w_x w_x' w_x_x w_x_y w_x_z w_y w_z : Number)
    -- how newton.y changes along z, worked out by YKN
    (newton_y_along_z : rho * v_x * v_y_xz + rho * v_x_z * v_y_x + rho * v_y * v_y_yz + rho * v_y_y * v_y_z + rho * v_y_z * v_z_z + rho * v_y_zz * v_z + rho_z * v_x * v_y_x + rho_z * v_y * v_y_y + rho_z * v_y_z * v_z + rho * v_y_z' + rho_z * v_y' + p_yz = 0)
    -- how newton.z changes along y, worked out by YKN
    (newton_z_along_y : rho * v_x * v_z_xy + rho * v_x_y * v_z_x + rho * v_y * v_z_yy + rho * v_y_y * v_z_y + rho * v_z * v_z_yz + rho * v_z_y * v_z_z + rho_y * v_x * v_z_x + rho_y * v_y * v_z_y + rho_y * v_z * v_z_z + rho * v_z_y' + rho_y * v_z' + p_yz = 0)
    -- the fluid cannot be squeezed
    (incompressible : v_x_x + v_y_y + v_z_z = 0)
    -- the density is the same everywhere
    (even_density_y : rho_y = 0)
    -- the density is the same everywhere
    (even_density_z : rho_z = 0)
    (vorticity_x : w_x = v_z_y - v_y_z)
    -- the rate of change of vorticity.x, worked out by YKN
    (vorticity_x_rate : v_y_z' - v_z_y' + w_x' = 0)
    -- how vorticity.x changes along x, worked out by YKN
    (vorticity_x_along_x : v_y_xz - v_z_xy + w_x_x = 0)
    -- how vorticity.x changes along y, worked out by YKN
    (vorticity_x_along_y : v_y_yz - v_z_yy + w_x_y = 0)
    -- how vorticity.x changes along z, worked out by YKN
    (vorticity_x_along_z : v_y_zz - v_z_yz + w_x_z = 0)
    (vorticity_y : w_y = v_x_z - v_z_x)
    (vorticity_z : w_z = v_y_x - v_x_y)
    -- because rho > 0
    (nonzero_1 : rho ≠ 0)
    : w_x' + v_x * w_x_x + v_y * w_x_y + v_z * w_x_z = w_x * v_x_x + w_y * v_x_y + w_z * v_x_z := by
  have zero_1 := newton_y_along_z
  have zero_2 := newton_z_along_y
  have zero_3 := incompressible
  have zero_4 := even_density_y
  have zero_5 := even_density_z
  have zero_6 : (v_y_z - v_z_y + w_x : Number) = 0 := by clear newton_y_along_z newton_z_along_y incompressible even_density_y even_density_z vorticity_x_rate vorticity_x_along_x vorticity_x_along_y vorticity_x_along_z vorticity_y vorticity_z zero_1 zero_2 zero_3 zero_4 zero_5; grind
  have zero_7 := vorticity_x_rate
  have zero_8 := vorticity_x_along_x
  have zero_9 := vorticity_x_along_y
  have zero_10 := vorticity_x_along_z
  have zero_11 : (-v_x_z + v_z_x + w_y : Number) = 0 := by clear newton_y_along_z newton_z_along_y incompressible even_density_y even_density_z vorticity_x vorticity_x_rate vorticity_x_along_x vorticity_x_along_y vorticity_x_along_z vorticity_z zero_1 zero_2 zero_3 zero_4 zero_5 zero_6 zero_7 zero_8 zero_9 zero_10; grind
  have zero_12 : (v_x_y - v_y_x + w_z : Number) = 0 := by clear newton_y_along_z newton_z_along_y incompressible even_density_y even_density_z vorticity_x vorticity_x_rate vorticity_x_along_x vorticity_x_along_y vorticity_x_along_z vorticity_y zero_1 zero_2 zero_3 zero_4 zero_5 zero_6 zero_7 zero_8 zero_9 zero_10 zero_11; grind
  have product : ((rho) * ((v_x * w_x_x - v_x_x * w_x - v_x_y * w_y - v_x_z * w_z + v_y * w_x_y + v_z * w_x_z + w_x')) : Number) = 0 := by
    have identity : ((rho) * ((v_x * w_x_x - v_x_x * w_x - v_x_y * w_y - v_x_z * w_z + v_y * w_x_y + v_z * w_x_z + w_x')) : Number) = (-1) * (rho * v_x * v_y_xz + rho * v_x_z * v_y_x + rho * v_y * v_y_yz + rho * v_y_y * v_y_z + rho * v_y_z * v_z_z + rho * v_y_zz * v_z + rho_z * v_x * v_y_x + rho_z * v_y * v_y_y + rho_z * v_y_z * v_z + rho * v_y_z' + rho_z * v_y' + p_yz) + (1) * (rho * v_x * v_z_xy + rho * v_x_y * v_z_x + rho * v_y * v_z_yy + rho * v_y_y * v_z_y + rho * v_z * v_z_yz + rho * v_z_y * v_z_z + rho_y * v_x * v_z_x + rho_y * v_y * v_z_y + rho_y * v_z * v_z_z + rho * v_z_y' + rho_y * v_z' + p_yz) + (-rho * w_x) * (v_x_x + v_y_y + v_z_z) + (-v_x * v_z_x - v_y * v_z_y - v_z * v_z_z - v_z') * (rho_y) + (v_x * v_y_x + v_y * v_y_y + v_y_z * v_z + v_y') * (rho_z) + (rho * v_y_y + rho * v_z_z) * (v_y_z - v_z_y + w_x) + (rho) * (v_y_z' - v_z_y' + w_x') + (rho * v_x) * (v_y_xz - v_z_xy + w_x_x) + (rho * v_y) * (v_y_yz - v_z_yy + w_x_y) + (rho * v_z) * (v_y_zz - v_z_yz + w_x_z) + (-rho * v_x_y) * (-v_x_z + v_z_x + w_y) + (-rho * v_x_z) * (v_x_y - v_y_x + w_z) := by clear newton_y_along_z newton_z_along_y incompressible even_density_y even_density_z vorticity_x vorticity_x_rate vorticity_x_along_x vorticity_x_along_y vorticity_x_along_z vorticity_y vorticity_z zero_1 zero_2 zero_3 zero_4 zero_5 zero_6 zero_7 zero_8 zero_9 zero_10 zero_11 zero_12; grind
    rw [identity, zero_1, zero_2, zero_8, zero_9, zero_10, zero_7, zero_3, zero_11, zero_6, zero_12, zero_4, zero_5]
    clear newton_y_along_z newton_z_along_y incompressible even_density_y even_density_z vorticity_x vorticity_x_rate vorticity_x_along_x vorticity_x_along_y vorticity_x_along_z vorticity_y vorticity_z zero_1 zero_2 zero_3 zero_4 zero_5 zero_6 zero_7 zero_8 zero_9 zero_10 zero_11 zero_12; grind
  have done : (v_x * w_x_x - v_x_x * w_x - v_x_y * w_y - v_x_z * w_z + v_y * w_x_y + v_z * w_x_z + w_x' : Number) = 0 := cancel (product) nonzero_1
  clear product newton_y_along_z newton_z_along_y incompressible even_density_y even_density_z vorticity_x vorticity_x_rate vorticity_x_along_x vorticity_x_along_y vorticity_x_along_z vorticity_y vorticity_z zero_1 zero_2 zero_3 zero_4 zero_5 zero_6 zero_7 zero_8 zero_9 zero_10 zero_11 zero_12
  have apart : ((w_x' + v_x * w_x_x + v_y * w_x_y + v_z * w_x_z) : Number) = (v_x * w_x_x - v_x_x * w_x - v_x_y * w_y - v_x_z * w_z + v_y * w_x_y + v_z * w_x_z + w_x') * (1) + (w_x * v_x_x + w_y * v_x_y + w_z * v_x_z) := by clear done nonzero_1; grind
  exact same apart done

/-- where the fluid does not turn it does not begin to (y component) -/
theorem helmholtz.y
    (p_xz rho rho_x rho_z v_x v_x' v_x_x v_x_xz v_x_y v_x_yz v_x_z v_x_z' v_x_zz v_y v_y_x v_y_y v_y_z v_z v_z' v_z_x v_z_x' v_z_xx v_z_xy v_z_xz v_z_y v_z_z w_x w_y w_y' w_y_x w_y_y w_y_z w_z : Number)
    -- how newton.x changes along z, worked out by YKN
    (newton_x_along_z : rho * v_x * v_x_xz + rho * v_x_x * v_x_z + rho * v_x_y * v_y_z + rho * v_x_yz * v_y + rho * v_x_z * v_z_z + rho * v_x_zz * v_z + rho_z * v_x * v_x_x + rho_z * v_x_y * v_y + rho_z * v_x_z * v_z + rho * v_x_z' + rho_z * v_x' + p_xz = 0)
    -- how newton.z changes along x, worked out by YKN
    (newton_z_along_x : rho * v_x * v_z_xx + rho * v_x_x * v_z_x + rho * v_y * v_z_xy + rho * v_y_x * v_z_y + rho * v_z * v_z_xz + rho * v_z_x * v_z_z + rho_x * v_x * v_z_x + rho_x * v_y * v_z_y + rho_x * v_z * v_z_z + rho * v_z_x' + rho_x * v_z' + p_xz = 0)
    -- the fluid cannot be squeezed
    (incompressible : v_x_x + v_y_y + v_z_z = 0)
    -- the density is the same everywhere
    (even_density_x : rho_x = 0)
    -- the density is the same everywhere
    (even_density_z : rho_z = 0)
    (vorticity_x : w_x = v_z_y - v_y_z)
    (vorticity_y : w_y = v_x_z - v_z_x)
    -- the rate of change of vorticity.y, worked out by YKN
    (vorticity_y_rate : -v_x_z' + v_z_x' + w_y' = 0)
    -- how vorticity.y changes along x, worked out by YKN
    (vorticity_y_along_x : -v_x_xz + v_z_xx + w_y_x = 0)
    -- how vorticity.y changes along y, worked out by YKN
    (vorticity_y_along_y : -v_x_yz + v_z_xy + w_y_y = 0)
    -- how vorticity.y changes along z, worked out by YKN
    (vorticity_y_along_z : -v_x_zz + v_z_xz + w_y_z = 0)
    (vorticity_z : w_z = v_y_x - v_x_y)
    -- because rho > 0
    (nonzero_1 : rho ≠ 0)
    : w_y' + v_x * w_y_x + v_y * w_y_y + v_z * w_y_z = w_x * v_y_x + w_y * v_y_y + w_z * v_y_z := by
  have zero_1 := newton_x_along_z
  have zero_2 := newton_z_along_x
  have zero_3 := incompressible
  have zero_4 := even_density_x
  have zero_5 := even_density_z
  have zero_6 : (v_y_z - v_z_y + w_x : Number) = 0 := by clear newton_x_along_z newton_z_along_x incompressible even_density_x even_density_z vorticity_y vorticity_y_rate vorticity_y_along_x vorticity_y_along_y vorticity_y_along_z vorticity_z zero_1 zero_2 zero_3 zero_4 zero_5; grind
  have zero_7 : (-v_x_z + v_z_x + w_y : Number) = 0 := by clear newton_x_along_z newton_z_along_x incompressible even_density_x even_density_z vorticity_x vorticity_y_rate vorticity_y_along_x vorticity_y_along_y vorticity_y_along_z vorticity_z zero_1 zero_2 zero_3 zero_4 zero_5 zero_6; grind
  have zero_8 := vorticity_y_rate
  have zero_9 := vorticity_y_along_x
  have zero_10 := vorticity_y_along_y
  have zero_11 := vorticity_y_along_z
  have zero_12 : (v_x_y - v_y_x + w_z : Number) = 0 := by clear newton_x_along_z newton_z_along_x incompressible even_density_x even_density_z vorticity_x vorticity_y vorticity_y_rate vorticity_y_along_x vorticity_y_along_y vorticity_y_along_z zero_1 zero_2 zero_3 zero_4 zero_5 zero_6 zero_7 zero_8 zero_9 zero_10 zero_11; grind
  have product : ((rho) * ((v_x * w_y_x + v_y * w_y_y - v_y_x * w_x - v_y_y * w_y - v_y_z * w_z + v_z * w_y_z + w_y')) : Number) = 0 := by
    have identity : ((rho) * ((v_x * w_y_x + v_y * w_y_y - v_y_x * w_x - v_y_y * w_y - v_y_z * w_z + v_z * w_y_z + w_y')) : Number) = (1) * (rho * v_x * v_x_xz + rho * v_x_x * v_x_z + rho * v_x_y * v_y_z + rho * v_x_yz * v_y + rho * v_x_z * v_z_z + rho * v_x_zz * v_z + rho_z * v_x * v_x_x + rho_z * v_x_y * v_y + rho_z * v_x_z * v_z + rho * v_x_z' + rho_z * v_x' + p_xz) + (-1) * (rho * v_x * v_z_xx + rho * v_x_x * v_z_x + rho * v_y * v_z_xy + rho * v_y_x * v_z_y + rho * v_z * v_z_xz + rho * v_z_x * v_z_z + rho_x * v_x * v_z_x + rho_x * v_y * v_z_y + rho_x * v_z * v_z_z + rho * v_z_x' + rho_x * v_z' + p_xz) + (-rho * w_y) * (v_x_x + v_y_y + v_z_z) + (v_x * v_z_x + v_y * v_z_y + v_z * v_z_z + v_z') * (rho_x) + (-v_x * v_x_x - v_x_y * v_y - v_x_z * v_z - v_x') * (rho_z) + (-rho * v_y_x) * (v_y_z - v_z_y + w_x) + (rho * v_x_x + rho * v_z_z) * (-v_x_z + v_z_x + w_y) + (rho) * (-v_x_z' + v_z_x' + w_y') + (rho * v_x) * (-v_x_xz + v_z_xx + w_y_x) + (rho * v_y) * (-v_x_yz + v_z_xy + w_y_y) + (rho * v_z) * (-v_x_zz + v_z_xz + w_y_z) + (-rho * v_y_z) * (v_x_y - v_y_x + w_z) := by clear newton_x_along_z newton_z_along_x incompressible even_density_x even_density_z vorticity_x vorticity_y vorticity_y_rate vorticity_y_along_x vorticity_y_along_y vorticity_y_along_z vorticity_z zero_1 zero_2 zero_3 zero_4 zero_5 zero_6 zero_7 zero_8 zero_9 zero_10 zero_11 zero_12; grind
    rw [identity, zero_1, zero_2, zero_9, zero_10, zero_11, zero_8, zero_3, zero_7, zero_6, zero_12, zero_4, zero_5]
    clear newton_x_along_z newton_z_along_x incompressible even_density_x even_density_z vorticity_x vorticity_y vorticity_y_rate vorticity_y_along_x vorticity_y_along_y vorticity_y_along_z vorticity_z zero_1 zero_2 zero_3 zero_4 zero_5 zero_6 zero_7 zero_8 zero_9 zero_10 zero_11 zero_12; grind
  have done : (v_x * w_y_x + v_y * w_y_y - v_y_x * w_x - v_y_y * w_y - v_y_z * w_z + v_z * w_y_z + w_y' : Number) = 0 := cancel (product) nonzero_1
  clear product newton_x_along_z newton_z_along_x incompressible even_density_x even_density_z vorticity_x vorticity_y vorticity_y_rate vorticity_y_along_x vorticity_y_along_y vorticity_y_along_z vorticity_z zero_1 zero_2 zero_3 zero_4 zero_5 zero_6 zero_7 zero_8 zero_9 zero_10 zero_11 zero_12
  have apart : ((w_y' + v_x * w_y_x + v_y * w_y_y + v_z * w_y_z) : Number) = (v_x * w_y_x + v_y * w_y_y - v_y_x * w_x - v_y_y * w_y - v_y_z * w_z + v_z * w_y_z + w_y') * (1) + (w_x * v_y_x + w_y * v_y_y + w_z * v_y_z) := by clear done nonzero_1; grind
  exact same apart done

/-- where the fluid does not turn it does not begin to (z component) -/
theorem helmholtz.z
    (p_xy rho rho_x rho_y v_x v_x' v_x_x v_x_xy v_x_y v_x_y' v_x_yy v_x_yz v_x_z v_y v_y' v_y_x v_y_x' v_y_xx v_y_xy v_y_xz v_y_y v_y_z v_z v_z_x v_z_y v_z_z w_x w_y w_z w_z' w_z_x w_z_y w_z_z : Number)
    -- how newton.x changes along y, worked out by YKN
    (newton_x_along_y : rho * v_x * v_x_xy + rho * v_x_x * v_x_y + rho * v_x_y * v_y_y + rho * v_x_yy * v_y + rho * v_x_yz * v_z + rho * v_x_z * v_z_y + rho_y * v_x * v_x_x + rho_y * v_x_y * v_y + rho_y * v_x_z * v_z + rho * v_x_y' + rho_y * v_x' + p_xy = 0)
    -- how newton.y changes along x, worked out by YKN
    (newton_y_along_x : rho * v_x * v_y_xx + rho * v_x_x * v_y_x + rho * v_y * v_y_xy + rho * v_y_x * v_y_y + rho * v_y_xz * v_z + rho * v_y_z * v_z_x + rho_x * v_x * v_y_x + rho_x * v_y * v_y_y + rho_x * v_y_z * v_z + rho * v_y_x' + rho_x * v_y' + p_xy = 0)
    -- the fluid cannot be squeezed
    (incompressible : v_x_x + v_y_y + v_z_z = 0)
    -- the density is the same everywhere
    (even_density_x : rho_x = 0)
    -- the density is the same everywhere
    (even_density_y : rho_y = 0)
    (vorticity_x : w_x = v_z_y - v_y_z)
    (vorticity_y : w_y = v_x_z - v_z_x)
    (vorticity_z : w_z = v_y_x - v_x_y)
    -- the rate of change of vorticity.z, worked out by YKN
    (vorticity_z_rate : v_x_y' - v_y_x' + w_z' = 0)
    -- how vorticity.z changes along x, worked out by YKN
    (vorticity_z_along_x : v_x_xy - v_y_xx + w_z_x = 0)
    -- how vorticity.z changes along y, worked out by YKN
    (vorticity_z_along_y : v_x_yy - v_y_xy + w_z_y = 0)
    -- how vorticity.z changes along z, worked out by YKN
    (vorticity_z_along_z : v_x_yz - v_y_xz + w_z_z = 0)
    -- because rho > 0
    (nonzero_1 : rho ≠ 0)
    : w_z' + v_x * w_z_x + v_y * w_z_y + v_z * w_z_z = w_x * v_z_x + w_y * v_z_y + w_z * v_z_z := by
  have zero_1 := newton_x_along_y
  have zero_2 := newton_y_along_x
  have zero_3 := incompressible
  have zero_4 := even_density_x
  have zero_5 := even_density_y
  have zero_6 : (v_y_z - v_z_y + w_x : Number) = 0 := by clear newton_x_along_y newton_y_along_x incompressible even_density_x even_density_y vorticity_y vorticity_z vorticity_z_rate vorticity_z_along_x vorticity_z_along_y vorticity_z_along_z zero_1 zero_2 zero_3 zero_4 zero_5; grind
  have zero_7 : (-v_x_z + v_z_x + w_y : Number) = 0 := by clear newton_x_along_y newton_y_along_x incompressible even_density_x even_density_y vorticity_x vorticity_z vorticity_z_rate vorticity_z_along_x vorticity_z_along_y vorticity_z_along_z zero_1 zero_2 zero_3 zero_4 zero_5 zero_6; grind
  have zero_8 : (v_x_y - v_y_x + w_z : Number) = 0 := by clear newton_x_along_y newton_y_along_x incompressible even_density_x even_density_y vorticity_x vorticity_y vorticity_z_rate vorticity_z_along_x vorticity_z_along_y vorticity_z_along_z zero_1 zero_2 zero_3 zero_4 zero_5 zero_6 zero_7; grind
  have zero_9 := vorticity_z_rate
  have zero_10 := vorticity_z_along_x
  have zero_11 := vorticity_z_along_y
  have zero_12 := vorticity_z_along_z
  have product : ((rho) * ((v_x * w_z_x + v_y * w_z_y + v_z * w_z_z - v_z_x * w_x - v_z_y * w_y - v_z_z * w_z + w_z')) : Number) = 0 := by
    have identity : ((rho) * ((v_x * w_z_x + v_y * w_z_y + v_z * w_z_z - v_z_x * w_x - v_z_y * w_y - v_z_z * w_z + w_z')) : Number) = (-1) * (rho * v_x * v_x_xy + rho * v_x_x * v_x_y + rho * v_x_y * v_y_y + rho * v_x_yy * v_y + rho * v_x_yz * v_z + rho * v_x_z * v_z_y + rho_y * v_x * v_x_x + rho_y * v_x_y * v_y + rho_y * v_x_z * v_z + rho * v_x_y' + rho_y * v_x' + p_xy) + (1) * (rho * v_x * v_y_xx + rho * v_x_x * v_y_x + rho * v_y * v_y_xy + rho * v_y_x * v_y_y + rho * v_y_xz * v_z + rho * v_y_z * v_z_x + rho_x * v_x * v_y_x + rho_x * v_y * v_y_y + rho_x * v_y_z * v_z + rho * v_y_x' + rho_x * v_y' + p_xy) + (-rho * w_z) * (v_x_x + v_y_y + v_z_z) + (-v_x * v_y_x - v_y * v_y_y - v_y_z * v_z - v_y') * (rho_x) + (v_x * v_x_x + v_x_y * v_y + v_x_z * v_z + v_x') * (rho_y) + (-rho * v_z_x) * (v_y_z - v_z_y + w_x) + (-rho * v_z_y) * (-v_x_z + v_z_x + w_y) + (rho * v_x_x + rho * v_y_y) * (v_x_y - v_y_x + w_z) + (rho) * (v_x_y' - v_y_x' + w_z') + (rho * v_x) * (v_x_xy - v_y_xx + w_z_x) + (rho * v_y) * (v_x_yy - v_y_xy + w_z_y) + (rho * v_z) * (v_x_yz - v_y_xz + w_z_z) := by clear newton_x_along_y newton_y_along_x incompressible even_density_x even_density_y vorticity_x vorticity_y vorticity_z vorticity_z_rate vorticity_z_along_x vorticity_z_along_y vorticity_z_along_z zero_1 zero_2 zero_3 zero_4 zero_5 zero_6 zero_7 zero_8 zero_9 zero_10 zero_11 zero_12; grind
    rw [identity, zero_1, zero_2, zero_10, zero_11, zero_12, zero_9, zero_3, zero_7, zero_6, zero_8, zero_4, zero_5]
    clear newton_x_along_y newton_y_along_x incompressible even_density_x even_density_y vorticity_x vorticity_y vorticity_z vorticity_z_rate vorticity_z_along_x vorticity_z_along_y vorticity_z_along_z zero_1 zero_2 zero_3 zero_4 zero_5 zero_6 zero_7 zero_8 zero_9 zero_10 zero_11 zero_12; grind
  have done : (v_x * w_z_x + v_y * w_z_y + v_z * w_z_z - v_z_x * w_x - v_z_y * w_y - v_z_z * w_z + w_z' : Number) = 0 := cancel (product) nonzero_1
  clear product newton_x_along_y newton_y_along_x incompressible even_density_x even_density_y vorticity_x vorticity_y vorticity_z vorticity_z_rate vorticity_z_along_x vorticity_z_along_y vorticity_z_along_z zero_1 zero_2 zero_3 zero_4 zero_5 zero_6 zero_7 zero_8 zero_9 zero_10 zero_11 zero_12
  have apart : ((w_z' + v_x * w_z_x + v_y * w_z_y + v_z * w_z_z) : Number) = (v_x * w_z_x + v_y * w_z_y + v_z * w_z_z - v_z_x * w_x - v_z_y * w_y - v_z_z * w_z + w_z') * (1) + (w_x * v_z_x + w_y * v_z_y + w_z * v_z_z) := by clear done nonzero_1; grind
  exact same apart done

/-- along the way of the fluid, pressure falls where speed rises -/
theorem bernoulli
    (p p_x p_y p_z rho rho_x rho_y rho_z v_x v_x' v_x_x v_x_y v_x_z v_y v_y' v_y_x v_y_y v_y_z v_z v_z' v_z_x v_z_y v_z_z : Number)
    -- only pressure moves the fluid, there is no friction
    (newton_x : rho * (v_x' + v_x * v_x_x + v_y * v_x_y + v_z * v_x_z) = -p_x)
    -- only pressure moves the fluid, there is no friction
    (newton_y : rho * (v_y' + v_x * v_y_x + v_y * v_y_y + v_z * v_y_z) = -p_y)
    -- only pressure moves the fluid, there is no friction
    (newton_z : rho * (v_z' + v_x * v_z_x + v_y * v_z_y + v_z * v_z_z) = -p_z)
    -- the density is the same everywhere
    (even_density_x : rho_x = 0)
    -- the density is the same everywhere
    (even_density_y : rho_y = 0)
    -- the density is the same everywhere
    (even_density_z : rho_z = 0)
    -- the flow stays as it is
    (steady_x : v_x' = 0)
    -- the flow stays as it is
    (steady_y : v_y' = 0)
    -- the flow stays as it is
    (steady_z : v_z' = 0)
    -- the result divides by it
    (nonzero_1 : rho ≠ 0)
    : v_x * ((rho^2 * v_x * v_x_x + rho^2 * v_y * v_y_x + rho^2 * v_z * v_z_x - p * rho_x + p_x * rho) * rho⁻¹^2) + v_y * ((rho^2 * v_x * v_x_y + rho^2 * v_y * v_y_y + rho^2 * v_z * v_z_y - p * rho_y + p_y * rho) * rho⁻¹^2) + v_z * ((rho^2 * v_x * v_x_z + rho^2 * v_y * v_y_z + rho^2 * v_z * v_z_z - p * rho_z + p_z * rho) * rho⁻¹^2) = 0 := by
  have zero_1 : (rho * v_x * v_x_x + rho * v_x_y * v_y + rho * v_x_z * v_z + rho * v_x' + p_x : Number) = 0 := by clear newton_y newton_z even_density_x even_density_y even_density_z steady_x steady_y steady_z; grind
  have zero_2 : (rho * v_x * v_y_x + rho * v_y * v_y_y + rho * v_y_z * v_z + rho * v_y' + p_y : Number) = 0 := by clear newton_x newton_z even_density_x even_density_y even_density_z steady_x steady_y steady_z zero_1; grind
  have zero_3 : (rho * v_x * v_z_x + rho * v_y * v_z_y + rho * v_z * v_z_z + rho * v_z' + p_z : Number) = 0 := by clear newton_x newton_y even_density_x even_density_y even_density_z steady_x steady_y steady_z zero_1 zero_2; grind
  have zero_4 := even_density_x
  have zero_5 := even_density_y
  have zero_6 := even_density_z
  have zero_7 := steady_x
  have zero_8 := steady_y
  have zero_9 := steady_z
  have product : ((rho^2 * v_x^2 * v_x_x + rho^2 * v_x * v_x_y * v_y + rho^2 * v_x * v_x_z * v_z + rho^2 * v_x * v_y * v_y_x + rho^2 * v_x * v_z * v_z_x + rho^2 * v_y^2 * v_y_y + rho^2 * v_y * v_y_z * v_z + rho^2 * v_y * v_z * v_z_y + rho^2 * v_z^2 * v_z_z - p * rho_x * v_x - p * rho_y * v_y - p * rho_z * v_z + p_x * rho * v_x + p_y * rho * v_y + p_z * rho * v_z) : Number) = 0 := by
    have identity : ((rho^2 * v_x^2 * v_x_x + rho^2 * v_x * v_x_y * v_y + rho^2 * v_x * v_x_z * v_z + rho^2 * v_x * v_y * v_y_x + rho^2 * v_x * v_z * v_z_x + rho^2 * v_y^2 * v_y_y + rho^2 * v_y * v_y_z * v_z + rho^2 * v_y * v_z * v_z_y + rho^2 * v_z^2 * v_z_z - p * rho_x * v_x - p * rho_y * v_y - p * rho_z * v_z + p_x * rho * v_x + p_y * rho * v_y + p_z * rho * v_z) : Number) = (rho * v_x) * (rho * v_x * v_x_x + rho * v_x_y * v_y + rho * v_x_z * v_z + rho * v_x' + p_x) + (rho * v_y) * (rho * v_x * v_y_x + rho * v_y * v_y_y + rho * v_y_z * v_z + rho * v_y' + p_y) + (rho * v_z) * (rho * v_x * v_z_x + rho * v_y * v_z_y + rho * v_z * v_z_z + rho * v_z' + p_z) + (-p * v_x) * (rho_x) + (-p * v_y) * (rho_y) + (-p * v_z) * (rho_z) + (-rho^2 * v_x) * (v_x') + (-rho^2 * v_y) * (v_y') + (-rho^2 * v_z) * (v_z') := by clear newton_x newton_y newton_z even_density_x even_density_y even_density_z steady_x steady_y steady_z zero_1 zero_2 zero_3 zero_4 zero_5 zero_6 zero_7 zero_8 zero_9; grind
    rw [identity, zero_1, zero_2, zero_3, zero_4, zero_5, zero_6, zero_7, zero_8, zero_9]
    clear newton_x newton_y newton_z even_density_x even_density_y even_density_z steady_x steady_y steady_z zero_1 zero_2 zero_3 zero_4 zero_5 zero_6 zero_7 zero_8 zero_9; grind
  have done : (rho^2 * v_x^2 * v_x_x + rho^2 * v_x * v_x_y * v_y + rho^2 * v_x * v_x_z * v_z + rho^2 * v_x * v_y * v_y_x + rho^2 * v_x * v_z * v_z_x + rho^2 * v_y^2 * v_y_y + rho^2 * v_y * v_y_z * v_z + rho^2 * v_y * v_z * v_z_y + rho^2 * v_z^2 * v_z_z - p * rho_x * v_x - p * rho_y * v_y - p * rho_z * v_z + p_x * rho * v_x + p_y * rho * v_y + p_z * rho * v_z : Number) = 0 := product
  clear product newton_x newton_y newton_z even_density_x even_density_y even_density_z steady_x steady_y steady_z zero_1 zero_2 zero_3 zero_4 zero_5 zero_6 zero_7 zero_8 zero_9
  have apart : ((v_x * ((rho^2 * v_x * v_x_x + rho^2 * v_y * v_y_x + rho^2 * v_z * v_z_x - p * rho_x + p_x * rho) * rho⁻¹^2) + v_y * ((rho^2 * v_x * v_x_y + rho^2 * v_y * v_y_y + rho^2 * v_z * v_z_y - p * rho_y + p_y * rho) * rho⁻¹^2) + v_z * ((rho^2 * v_x * v_x_z + rho^2 * v_y * v_y_z + rho^2 * v_z * v_z_z - p * rho_z + p_z * rho) * rho⁻¹^2)) : Number) = (rho^2 * v_x^2 * v_x_x + rho^2 * v_x * v_x_y * v_y + rho^2 * v_x * v_x_z * v_z + rho^2 * v_x * v_y * v_y_x + rho^2 * v_x * v_z * v_z_x + rho^2 * v_y^2 * v_y_y + rho^2 * v_y * v_y_z * v_z + rho^2 * v_y * v_z * v_z_y + rho^2 * v_z^2 * v_z_z - p * rho_x * v_x - p * rho_y * v_y - p * rho_z * v_z + p_x * rho * v_x + p_y * rho * v_y + p_z * rho * v_z) * (rho⁻¹^2) + 0 := by clear done; grind
  exact same apart done

end ideal_fluid

/-! ## A small body near two large ones, in the frame that turns with them -/

namespace jacobi

/-- the Jacobi constant stays constant -/
theorem jacobi
    (m1 m2 r1 r1' r2 r2' sqrt_1 sqrt_2 w w' x x' x'' x1 x1' x2 x2' y y' y'' z z' z'' : Number)
    (distance_1 : r1 = sqrt_1)
    -- the rate of change of distance_1, worked out by YKN
    (distance_1_rate : r1' * sqrt_1 - x * x' + x * x1' + x' * x1 - x1 * x1' - y * y' - z * z' = 0)
    (distance_2 : r2 = sqrt_2)
    -- the rate of change of distance_2, worked out by YKN
    (distance_2_rate : r2' * sqrt_2 - x * x' + x * x2' + x' * x2 - x2 * x2' - y * y' - z * z' = 0)
    -- along the line of the large bodies, only they pull, and the frame adds the other terms
    (motion_x : x'' = 2 * w * y' + w' * y + w^2 * x - m1 * (x - x1) * r1⁻¹^3 - m2 * (x - x2) * r2⁻¹^3)
    -- and so it is across that line
    (motion_y : y'' = -2 * w * x' - w' * x + w^2 * y - m1 * y * r1⁻¹^3 - m2 * y * r2⁻¹^3)
    -- above the plane the frame adds nothing
    (motion_z : z'' = -m1 * z * r1⁻¹^3 - m2 * z * r2⁻¹^3)
    -- the large bodies move on circles, so the frame turns evenly
    (even_turn : w' = 0)
    -- for the same reason the first one rests in the frame
    (fixed_1 : x1' = 0)
    -- and so does the second
    (fixed_2 : x2' = 0)
    -- a formula divides by it
    (nonzero_1 : r1 ≠ 0)
    -- a formula divides by it
    (nonzero_2 : r2 ≠ 0)
    : (-r1^2 * r2^2 * w^2 * x * x' - r1^2 * r2^2 * w^2 * y * y' - r1^2 * r2^2 * w * w' * x^2 - r1^2 * r2^2 * w * w' * y^2 + r1^2 * r2^2 * x' * x'' + r1^2 * r2^2 * y' * y'' + r1^2 * r2^2 * z' * z'' + m1 * r1' * r2^2 + m2 * r1^2 * r2') * r1⁻¹^2 * r2⁻¹^2 = 0 := by
  have zero_1 : (r1 - sqrt_1 : Number) = 0 := by clear distance_1_rate distance_2 distance_2_rate motion_x motion_y motion_z even_turn fixed_1 fixed_2; grind
  have zero_2 := distance_1_rate
  have zero_3 : (r2 - sqrt_2 : Number) = 0 := by clear distance_1 distance_1_rate distance_2_rate motion_x motion_y motion_z even_turn fixed_1 fixed_2 zero_1 zero_2; grind
  have zero_4 := distance_2_rate
  have zero_5 : (-r1^3 * r2^3 * w^2 * x - 2 * r1^3 * r2^3 * w * y' - r1^3 * r2^3 * w' * y + r1^3 * r2^3 * x'' + m1 * r2^3 * x - m1 * r2^3 * x1 + m2 * r1^3 * x - m2 * r1^3 * x2 : Number) = 0 := by clear distance_1 distance_1_rate distance_2 distance_2_rate motion_y motion_z even_turn fixed_1 fixed_2 zero_1 zero_2 zero_3 zero_4; grind
  have zero_6 : (-r1^3 * r2^3 * w^2 * y + 2 * r1^3 * r2^3 * w * x' + r1^3 * r2^3 * w' * x + r1^3 * r2^3 * y'' + m1 * r2^3 * y + m2 * r1^3 * y : Number) = 0 := by clear distance_1 distance_1_rate distance_2 distance_2_rate motion_x motion_z even_turn fixed_1 fixed_2 zero_1 zero_2 zero_3 zero_4 zero_5; grind
  have zero_7 : (r1^3 * r2^3 * z'' + m1 * r2^3 * z + m2 * r1^3 * z : Number) = 0 := by clear distance_1 distance_1_rate distance_2 distance_2_rate motion_x motion_y even_turn fixed_1 fixed_2 zero_1 zero_2 zero_3 zero_4 zero_5 zero_6; grind
  have zero_8 := even_turn
  have zero_9 := fixed_1
  have zero_10 := fixed_2
  have product : ((r2) * ((r1) * ((-r1^2 * r2^2 * w^2 * x * x' - r1^2 * r2^2 * w^2 * y * y' - r1^2 * r2^2 * w * w' * x^2 - r1^2 * r2^2 * w * w' * y^2 + r1^2 * r2^2 * x' * x'' + r1^2 * r2^2 * y' * y'' + r1^2 * r2^2 * z' * z'' + m1 * r1' * r2^2 + m2 * r1^2 * r2'))) : Number) = 0 := by
    have identity : ((r2) * ((r1) * ((-r1^2 * r2^2 * w^2 * x * x' - r1^2 * r2^2 * w^2 * y * y' - r1^2 * r2^2 * w * w' * x^2 - r1^2 * r2^2 * w * w' * y^2 + r1^2 * r2^2 * x' * x'' + r1^2 * r2^2 * y' * y'' + r1^2 * r2^2 * z' * z'' + m1 * r1' * r2^2 + m2 * r1^2 * r2'))) : Number) = (m1 * r1' * r2^3) * (r1 - sqrt_1) + (m1 * r2^3) * (r1' * sqrt_1 - x * x' + x * x1' + x' * x1 - x1 * x1' - y * y' - z * z') + (m2 * r1^3 * r2') * (r2 - sqrt_2) + (m2 * r1^3) * (r2' * sqrt_2 - x * x' + x * x2' + x' * x2 - x2 * x2' - y * y' - z * z') + (x') * (-r1^3 * r2^3 * w^2 * x - 2 * r1^3 * r2^3 * w * y' - r1^3 * r2^3 * w' * y + r1^3 * r2^3 * x'' + m1 * r2^3 * x - m1 * r2^3 * x1 + m2 * r1^3 * x - m2 * r1^3 * x2) + (y') * (-r1^3 * r2^3 * w^2 * y + 2 * r1^3 * r2^3 * w * x' + r1^3 * r2^3 * w' * x + r1^3 * r2^3 * y'' + m1 * r2^3 * y + m2 * r1^3 * y) + (z') * (r1^3 * r2^3 * z'' + m1 * r2^3 * z + m2 * r1^3 * z) + (-r1^3 * r2^3 * w * x^2 - r1^3 * r2^3 * w * y^2 - r1^3 * r2^3 * x * y' + r1^3 * r2^3 * x' * y) * (w') + (-m1 * r2^3 * x + m1 * r2^3 * x1) * (x1') + (-m2 * r1^3 * x + m2 * r1^3 * x2) * (x2') := by clear distance_1 distance_1_rate distance_2 distance_2_rate motion_x motion_y motion_z even_turn fixed_1 fixed_2 zero_1 zero_2 zero_3 zero_4 zero_5 zero_6 zero_7 zero_8 zero_9 zero_10; grind
    rw [identity, zero_5, zero_6, zero_2, zero_4, zero_7, zero_1, zero_3, zero_9, zero_10, zero_8]
    clear distance_1 distance_1_rate distance_2 distance_2_rate motion_x motion_y motion_z even_turn fixed_1 fixed_2 zero_1 zero_2 zero_3 zero_4 zero_5 zero_6 zero_7 zero_8 zero_9 zero_10; grind
  have done : (-r1^2 * r2^2 * w^2 * x * x' - r1^2 * r2^2 * w^2 * y * y' - r1^2 * r2^2 * w * w' * x^2 - r1^2 * r2^2 * w * w' * y^2 + r1^2 * r2^2 * x' * x'' + r1^2 * r2^2 * y' * y'' + r1^2 * r2^2 * z' * z'' + m1 * r1' * r2^2 + m2 * r1^2 * r2' : Number) = 0 := cancel (cancel (product) nonzero_2) nonzero_1
  clear product distance_1 distance_1_rate distance_2 distance_2_rate motion_x motion_y motion_z even_turn fixed_1 fixed_2 zero_1 zero_2 zero_3 zero_4 zero_5 zero_6 zero_7 zero_8 zero_9 zero_10
  have apart : ((-r1^2 * r2^2 * w^2 * x * x' - r1^2 * r2^2 * w^2 * y * y' - r1^2 * r2^2 * w * w' * x^2 - r1^2 * r2^2 * w * w' * y^2 + r1^2 * r2^2 * x' * x'' + r1^2 * r2^2 * y' * y'' + r1^2 * r2^2 * z' * z'' + m1 * r1' * r2^2 + m2 * r1^2 * r2') * r1⁻¹^2 * r2⁻¹^2 : Number) = (-r1^2 * r2^2 * w^2 * x * x' - r1^2 * r2^2 * w^2 * y * y' - r1^2 * r2^2 * w * w' * x^2 - r1^2 * r2^2 * w * w' * y^2 + r1^2 * r2^2 * x' * x'' + r1^2 * r2^2 * y' * y'' + r1^2 * r2^2 * z' * z'' + m1 * r1' * r2^2 + m2 * r1^2 * r2') * (r1⁻¹^2 * r2⁻¹^2) + 0 := by clear done; grind
  exact same apart done

end jacobi

/-! ## Electric and magnetic fields in empty space with charges -/

namespace maxwell

/-- no charge is made and none is lost -/
theorem charge
    (B_x_yz B_y_xz B_z_xy E_x_x' E_y_y' E_z_z' J_x_x J_y_y J_z_z eps mu rho' : Number)
    -- the rate of change of gauss, worked out by YKN
    (gauss_rate : E_x_x' * eps + E_y_y' * eps + E_z_z' * eps - rho' = 0)
    -- how ampere.x changes along x, worked out by YKN
    (ampere_x_along_x : -E_x_x' * eps * mu - J_x_x * mu - B_y_xz + B_z_xy = 0)
    -- how ampere.y changes along y, worked out by YKN
    (ampere_y_along_y : -E_y_y' * eps * mu - J_y_y * mu + B_x_yz - B_z_xy = 0)
    -- how ampere.z changes along z, worked out by YKN
    (ampere_z_along_z : -E_z_z' * eps * mu - J_z_z * mu - B_x_yz + B_y_xz = 0)
    -- because mu > 0
    (nonzero_1 : mu ≠ 0)
    : rho' + J_x_x + J_y_y + J_z_z = 0 := by
  have zero_1 := gauss_rate
  have zero_2 := ampere_x_along_x
  have zero_3 := ampere_y_along_y
  have zero_4 := ampere_z_along_z
  have product : ((mu) * ((J_x_x + J_y_y + J_z_z + rho')) : Number) = 0 := by
    have identity : ((mu) * ((J_x_x + J_y_y + J_z_z + rho')) : Number) = (-mu) * (E_x_x' * eps + E_y_y' * eps + E_z_z' * eps - rho') + (-1) * (-E_x_x' * eps * mu - J_x_x * mu - B_y_xz + B_z_xy) + (-1) * (-E_y_y' * eps * mu - J_y_y * mu + B_x_yz - B_z_xy) + (-1) * (-E_z_z' * eps * mu - J_z_z * mu - B_x_yz + B_y_xz) := by clear gauss_rate ampere_x_along_x ampere_y_along_y ampere_z_along_z zero_1 zero_2 zero_3 zero_4; grind
    rw [identity, zero_1, zero_2, zero_3, zero_4]
    clear gauss_rate ampere_x_along_x ampere_y_along_y ampere_z_along_z zero_1 zero_2 zero_3 zero_4; grind
  have done : (J_x_x + J_y_y + J_z_z + rho' : Number) = 0 := cancel (product) nonzero_1
  clear product gauss_rate ampere_x_along_x ampere_y_along_y ampere_z_along_z zero_1 zero_2 zero_3 zero_4
  have apart : ((rho' + J_x_x + J_y_y + J_z_z) : Number) = (J_x_x + J_y_y + J_z_z + rho') * (1) + 0 := by clear done nonzero_1; grind
  exact same apart done

/-- the fields lose the energy that they give to the charges -/
theorem energy
    (B_x B_x' B_x_y B_x_z B_y B_y' B_y_x B_y_z B_z B_z' B_z_x B_z_y E_x E_x' E_x_y E_x_z E_y E_y' E_y_x E_y_z E_z E_z' E_z_x E_z_y J_x J_y J_z S_x_x S_y_y S_z_z eps mu u' : Number)
    -- a changing magnetic field makes an electric one
    (faraday_x : E_z_y - E_y_z = -B_x')
    -- a changing magnetic field makes an electric one
    (faraday_y : E_x_z - E_z_x = -B_y')
    -- a changing magnetic field makes an electric one
    (faraday_z : E_y_x - E_x_y = -B_z')
    -- currents and changing electric fields make a magnetic one
    (ampere_x : B_z_y - B_y_z = mu * (J_x + eps * E_x'))
    -- currents and changing electric fields make a magnetic one
    (ampere_y : B_x_z - B_z_x = mu * (J_y + eps * E_y'))
    -- currents and changing electric fields make a magnetic one
    (ampere_z : B_y_x - B_x_y = mu * (J_z + eps * E_z'))
    -- how flow.x changes along x, worked out by YKN
    (flow_x_along_x : B_y * E_z_x + B_y_x * E_z - B_z * E_y_x - B_z_x * E_y + S_x_x * mu = 0)
    -- how flow.y changes along y, worked out by YKN
    (flow_y_along_y : -B_x * E_z_y - B_x_y * E_z + B_z * E_x_y + B_z_y * E_x + S_y_y * mu = 0)
    -- how flow.z changes along z, worked out by YKN
    (flow_z_along_z : B_x * E_y_z + B_x_z * E_y - B_y * E_x_z - B_y_z * E_x + S_z_z * mu = 0)
    -- the rate of change of density, worked out by YKN
    (density_rate : -E_x * E_x' * eps * mu - E_y * E_y' * eps * mu - E_z * E_z' * eps * mu - B_x * B_x' - B_y * B_y' - B_z * B_z' + mu * u' = 0)
    -- because mu > 0
    (nonzero_1 : mu ≠ 0)
    : u' + S_x_x + S_y_y + S_z_z = -(J_x * E_x + J_y * E_y + J_z * E_z) := by
  have zero_1 : (B_x' - E_y_z + E_z_y : Number) = 0 := by clear faraday_y faraday_z ampere_x ampere_y ampere_z flow_x_along_x flow_y_along_y flow_z_along_z density_rate; grind
  have zero_2 : (B_y' + E_x_z - E_z_x : Number) = 0 := by clear faraday_x faraday_z ampere_x ampere_y ampere_z flow_x_along_x flow_y_along_y flow_z_along_z density_rate zero_1; grind
  have zero_3 : (B_z' - E_x_y + E_y_x : Number) = 0 := by clear faraday_x faraday_y ampere_x ampere_y ampere_z flow_x_along_x flow_y_along_y flow_z_along_z density_rate zero_1 zero_2; grind
  have zero_4 : (-E_x' * eps * mu - J_x * mu - B_y_z + B_z_y : Number) = 0 := by clear faraday_x faraday_y faraday_z ampere_y ampere_z flow_x_along_x flow_y_along_y flow_z_along_z density_rate zero_1 zero_2 zero_3; grind
  have zero_5 : (-E_y' * eps * mu - J_y * mu + B_x_z - B_z_x : Number) = 0 := by clear faraday_x faraday_y faraday_z ampere_x ampere_z flow_x_along_x flow_y_along_y flow_z_along_z density_rate zero_1 zero_2 zero_3 zero_4; grind
  have zero_6 : (-E_z' * eps * mu - J_z * mu - B_x_y + B_y_x : Number) = 0 := by clear faraday_x faraday_y faraday_z ampere_x ampere_y flow_x_along_x flow_y_along_y flow_z_along_z density_rate zero_1 zero_2 zero_3 zero_4 zero_5; grind
  have zero_7 := flow_x_along_x
  have zero_8 := flow_y_along_y
  have zero_9 := flow_z_along_z
  have zero_10 := density_rate
  have product : ((mu) * ((E_x * J_x + E_y * J_y + E_z * J_z + S_x_x + S_y_y + S_z_z + u')) : Number) = 0 := by
    have identity : ((mu) * ((E_x * J_x + E_y * J_y + E_z * J_z + S_x_x + S_y_y + S_z_z + u')) : Number) = (B_x) * (B_x' - E_y_z + E_z_y) + (B_y) * (B_y' + E_x_z - E_z_x) + (B_z) * (B_z' - E_x_y + E_y_x) + (-E_x) * (-E_x' * eps * mu - J_x * mu - B_y_z + B_z_y) + (-E_y) * (-E_y' * eps * mu - J_y * mu + B_x_z - B_z_x) + (-E_z) * (-E_z' * eps * mu - J_z * mu - B_x_y + B_y_x) + (1) * (B_y * E_z_x + B_y_x * E_z - B_z * E_y_x - B_z_x * E_y + S_x_x * mu) + (1) * (-B_x * E_z_y - B_x_y * E_z + B_z * E_x_y + B_z_y * E_x + S_y_y * mu) + (1) * (B_x * E_y_z + B_x_z * E_y - B_y * E_x_z - B_y_z * E_x + S_z_z * mu) + (1) * (-E_x * E_x' * eps * mu - E_y * E_y' * eps * mu - E_z * E_z' * eps * mu - B_x * B_x' - B_y * B_y' - B_z * B_z' + mu * u') := by clear faraday_x faraday_y faraday_z ampere_x ampere_y ampere_z flow_x_along_x flow_y_along_y flow_z_along_z density_rate zero_1 zero_2 zero_3 zero_4 zero_5 zero_6 zero_7 zero_8 zero_9 zero_10; grind
    rw [identity, zero_10, zero_8, zero_7, zero_9, zero_4, zero_5, zero_6, zero_1, zero_2, zero_3]
    clear faraday_x faraday_y faraday_z ampere_x ampere_y ampere_z flow_x_along_x flow_y_along_y flow_z_along_z density_rate zero_1 zero_2 zero_3 zero_4 zero_5 zero_6 zero_7 zero_8 zero_9 zero_10; grind
  have done : (E_x * J_x + E_y * J_y + E_z * J_z + S_x_x + S_y_y + S_z_z + u' : Number) = 0 := cancel (product) nonzero_1
  clear product faraday_x faraday_y faraday_z ampere_x ampere_y ampere_z flow_x_along_x flow_y_along_y flow_z_along_z density_rate zero_1 zero_2 zero_3 zero_4 zero_5 zero_6 zero_7 zero_8 zero_9 zero_10
  have apart : ((u' + S_x_x + S_y_y + S_z_z) : Number) = (E_x * J_x + E_y * J_y + E_z * J_z + S_x_x + S_y_y + S_z_z + u') * (1) + (-(J_x * E_x + J_y * E_y + J_z * E_z)) := by clear done nonzero_1; grind
  exact same apart done

/-- the force on the charges and the momentum of the fields come from their tension (x component) -/
theorem momentum.x
    (B_x B_x_x B_x_y B_x_z B_y B_y' B_y_x B_y_y B_z B_z' B_z_x B_z_z E_x E_x_x E_x_y E_x_z E_y E_y' E_y_x E_y_y E_z E_z' E_z_x E_z_z J_y J_z eps mu rho u_x : Number)
    -- electric fields begin and end at charges
    (gauss : E_x_x + E_y_y + E_z_z = rho * eps⁻¹)
    -- magnetic fields begin and end nowhere
    (no_poles : B_x_x + B_y_y + B_z_z = 0)
    -- a changing magnetic field makes an electric one
    (faraday_y : E_x_z - E_z_x = -B_y')
    -- a changing magnetic field makes an electric one
    (faraday_z : E_y_x - E_x_y = -B_z')
    -- currents and changing electric fields make a magnetic one
    (ampere_y : B_x_z - B_z_x = mu * (J_y + eps * E_y'))
    -- currents and changing electric fields make a magnetic one
    (ampere_z : B_y_x - B_x_y = mu * (J_z + eps * E_z'))
    -- how density changes along x, worked out by YKN
    (density_along_x : -E_x * E_x_x * eps * mu - E_y * E_y_x * eps * mu - E_z * E_z_x * eps * mu - B_x * B_x_x - B_y * B_y_x - B_z * B_z_x + mu * u_x = 0)
    -- a formula divides by it
    (nonzero_1 : eps ≠ 0)
    -- the result divides by it
    (nonzero_2 : mu ≠ 0)
    : rho * E_x + J_y * B_z - J_z * B_y + eps * (-B_y * E_z' - B_y' * E_z + B_z * E_y' + B_z' * E_y) = eps * ((E_x_x + E_y_y + E_z_z) * E_x + E_x * E_x_x + E_y * E_x_y + E_z * E_x_z) + ((B_x_x + B_y_y + B_z_z) * B_x + B_x * B_x_x + B_y * B_x_y + B_z * B_x_z) * mu⁻¹ - u_x := by
  have zero_1 : (E_x_x * eps + E_y_y * eps + E_z_z * eps - rho : Number) = 0 := by clear no_poles faraday_y faraday_z ampere_y ampere_z density_along_x; grind
  have zero_2 := no_poles
  have zero_3 : (B_y' + E_x_z - E_z_x : Number) = 0 := by clear gauss no_poles faraday_z ampere_y ampere_z density_along_x zero_1 zero_2; grind
  have zero_4 : (B_z' - E_x_y + E_y_x : Number) = 0 := by clear gauss no_poles faraday_y ampere_y ampere_z density_along_x zero_1 zero_2 zero_3; grind
  have zero_5 : (-E_y' * eps * mu - J_y * mu + B_x_z - B_z_x : Number) = 0 := by clear gauss no_poles faraday_y faraday_z ampere_z density_along_x zero_1 zero_2 zero_3 zero_4; grind
  have zero_6 : (-E_z' * eps * mu - J_z * mu - B_x_y + B_y_x : Number) = 0 := by clear gauss no_poles faraday_y faraday_z ampere_y density_along_x zero_1 zero_2 zero_3 zero_4 zero_5; grind
  have zero_7 := density_along_x
  have product : ((-B_y * E_z' * eps * mu - B_y' * E_z * eps * mu + B_z * E_y' * eps * mu + B_z' * E_y * eps * mu - 2 * E_x * E_x_x * eps * mu - E_x * E_y_y * eps * mu - E_x * E_z_z * eps * mu - E_x_y * E_y * eps * mu - E_x_z * E_z * eps * mu - B_y * J_z * mu + B_z * J_y * mu + E_x * mu * rho - 2 * B_x * B_x_x - B_x * B_y_y - B_x * B_z_z - B_x_y * B_y - B_x_z * B_z + mu * u_x) : Number) = 0 := by
    have identity : ((-B_y * E_z' * eps * mu - B_y' * E_z * eps * mu + B_z * E_y' * eps * mu + B_z' * E_y * eps * mu - 2 * E_x * E_x_x * eps * mu - E_x * E_y_y * eps * mu - E_x * E_z_z * eps * mu - E_x_y * E_y * eps * mu - E_x_z * E_z * eps * mu - B_y * J_z * mu + B_z * J_y * mu + E_x * mu * rho - 2 * B_x * B_x_x - B_x * B_y_y - B_x * B_z_z - B_x_y * B_y - B_x_z * B_z + mu * u_x) : Number) = (-E_x * mu) * (E_x_x * eps + E_y_y * eps + E_z_z * eps - rho) + (-B_x) * (B_x_x + B_y_y + B_z_z) + (-E_z * eps * mu) * (B_y' + E_x_z - E_z_x) + (E_y * eps * mu) * (B_z' - E_x_y + E_y_x) + (-B_z) * (-E_y' * eps * mu - J_y * mu + B_x_z - B_z_x) + (B_y) * (-E_z' * eps * mu - J_z * mu - B_x_y + B_y_x) + (1) * (-E_x * E_x_x * eps * mu - E_y * E_y_x * eps * mu - E_z * E_z_x * eps * mu - B_x * B_x_x - B_y * B_y_x - B_z * B_z_x + mu * u_x) := by clear gauss no_poles faraday_y faraday_z ampere_y ampere_z density_along_x zero_1 zero_2 zero_3 zero_4 zero_5 zero_6 zero_7; grind
    rw [identity, zero_7, zero_1, zero_5, zero_6, zero_2, zero_3, zero_4]
    clear gauss no_poles faraday_y faraday_z ampere_y ampere_z density_along_x zero_1 zero_2 zero_3 zero_4 zero_5 zero_6 zero_7; grind
  have done : (-B_y * E_z' * eps * mu - B_y' * E_z * eps * mu + B_z * E_y' * eps * mu + B_z' * E_y * eps * mu - 2 * E_x * E_x_x * eps * mu - E_x * E_y_y * eps * mu - E_x * E_z_z * eps * mu - E_x_y * E_y * eps * mu - E_x_z * E_z * eps * mu - B_y * J_z * mu + B_z * J_y * mu + E_x * mu * rho - 2 * B_x * B_x_x - B_x * B_y_y - B_x * B_z_z - B_x_y * B_y - B_x_z * B_z + mu * u_x : Number) = 0 := product
  clear product gauss no_poles faraday_y faraday_z ampere_y ampere_z density_along_x zero_1 zero_2 zero_3 zero_4 zero_5 zero_6 zero_7
  have apart : ((rho * E_x + J_y * B_z - J_z * B_y + eps * (-B_y * E_z' - B_y' * E_z + B_z * E_y' + B_z' * E_y)) : Number) = (-B_y * E_z' * eps * mu - B_y' * E_z * eps * mu + B_z * E_y' * eps * mu + B_z' * E_y * eps * mu - 2 * E_x * E_x_x * eps * mu - E_x * E_y_y * eps * mu - E_x * E_z_z * eps * mu - E_x_y * E_y * eps * mu - E_x_z * E_z * eps * mu - B_y * J_z * mu + B_z * J_y * mu + E_x * mu * rho - 2 * B_x * B_x_x - B_x * B_y_y - B_x * B_z_z - B_x_y * B_y - B_x_z * B_z + mu * u_x) * (mu⁻¹) + (eps * ((E_x_x + E_y_y + E_z_z) * E_x + E_x * E_x_x + E_y * E_x_y + E_z * E_x_z) + ((B_x_x + B_y_y + B_z_z) * B_x + B_x * B_x_x + B_y * B_x_y + B_z * B_x_z) * mu⁻¹ - u_x) := by clear done nonzero_1; grind
  exact same apart done

/-- the force on the charges and the momentum of the fields come from their tension (y component) -/
theorem momentum.y
    (B_x B_x' B_x_x B_x_y B_y B_y_x B_y_y B_y_z B_z B_z' B_z_y B_z_z E_x E_x' E_x_x E_x_y E_y E_y_x E_y_y E_y_z E_z E_z' E_z_y E_z_z J_x J_z eps mu rho u_y : Number)
    -- electric fields begin and end at charges
    (gauss : E_x_x + E_y_y + E_z_z = rho * eps⁻¹)
    -- magnetic fields begin and end nowhere
    (no_poles : B_x_x + B_y_y + B_z_z = 0)
    -- a changing magnetic field makes an electric one
    (faraday_x : E_z_y - E_y_z = -B_x')
    -- a changing magnetic field makes an electric one
    (faraday_z : E_y_x - E_x_y = -B_z')
    -- currents and changing electric fields make a magnetic one
    (ampere_x : B_z_y - B_y_z = mu * (J_x + eps * E_x'))
    -- currents and changing electric fields make a magnetic one
    (ampere_z : B_y_x - B_x_y = mu * (J_z + eps * E_z'))
    -- how density changes along y, worked out by YKN
    (density_along_y : -E_x * E_x_y * eps * mu - E_y * E_y_y * eps * mu - E_z * E_z_y * eps * mu - B_x * B_x_y - B_y * B_y_y - B_z * B_z_y + mu * u_y = 0)
    -- a formula divides by it
    (nonzero_1 : eps ≠ 0)
    -- the result divides by it
    (nonzero_2 : mu ≠ 0)
    : rho * E_y + J_z * B_x - J_x * B_z + eps * (B_x * E_z' + B_x' * E_z - B_z * E_x' - B_z' * E_x) = eps * ((E_x_x + E_y_y + E_z_z) * E_y + E_x * E_y_x + E_y * E_y_y + E_z * E_y_z) + ((B_x_x + B_y_y + B_z_z) * B_y + B_x * B_y_x + B_y * B_y_y + B_z * B_y_z) * mu⁻¹ - u_y := by
  have zero_1 : (E_x_x * eps + E_y_y * eps + E_z_z * eps - rho : Number) = 0 := by clear no_poles faraday_x faraday_z ampere_x ampere_z density_along_y; grind
  have zero_2 := no_poles
  have zero_3 : (B_x' - E_y_z + E_z_y : Number) = 0 := by clear gauss no_poles faraday_z ampere_x ampere_z density_along_y zero_1 zero_2; grind
  have zero_4 : (B_z' - E_x_y + E_y_x : Number) = 0 := by clear gauss no_poles faraday_x ampere_x ampere_z density_along_y zero_1 zero_2 zero_3; grind
  have zero_5 : (-E_x' * eps * mu - J_x * mu - B_y_z + B_z_y : Number) = 0 := by clear gauss no_poles faraday_x faraday_z ampere_z density_along_y zero_1 zero_2 zero_3 zero_4; grind
  have zero_6 : (-E_z' * eps * mu - J_z * mu - B_x_y + B_y_x : Number) = 0 := by clear gauss no_poles faraday_x faraday_z ampere_x density_along_y zero_1 zero_2 zero_3 zero_4 zero_5; grind
  have zero_7 := density_along_y
  have product : ((B_x * E_z' * eps * mu + B_x' * E_z * eps * mu - B_z * E_x' * eps * mu - B_z' * E_x * eps * mu - E_x * E_y_x * eps * mu - E_x_x * E_y * eps * mu - 2 * E_y * E_y_y * eps * mu - E_y * E_z_z * eps * mu - E_y_z * E_z * eps * mu + B_x * J_z * mu - B_z * J_x * mu + E_y * mu * rho - B_x * B_y_x - B_x_x * B_y - 2 * B_y * B_y_y - B_y * B_z_z - B_y_z * B_z + mu * u_y) : Number) = 0 := by
    have identity : ((B_x * E_z' * eps * mu + B_x' * E_z * eps * mu - B_z * E_x' * eps * mu - B_z' * E_x * eps * mu - E_x * E_y_x * eps * mu - E_x_x * E_y * eps * mu - 2 * E_y * E_y_y * eps * mu - E_y * E_z_z * eps * mu - E_y_z * E_z * eps * mu + B_x * J_z * mu - B_z * J_x * mu + E_y * mu * rho - B_x * B_y_x - B_x_x * B_y - 2 * B_y * B_y_y - B_y * B_z_z - B_y_z * B_z + mu * u_y) : Number) = (-E_y * mu) * (E_x_x * eps + E_y_y * eps + E_z_z * eps - rho) + (-B_y) * (B_x_x + B_y_y + B_z_z) + (E_z * eps * mu) * (B_x' - E_y_z + E_z_y) + (-E_x * eps * mu) * (B_z' - E_x_y + E_y_x) + (B_z) * (-E_x' * eps * mu - J_x * mu - B_y_z + B_z_y) + (-B_x) * (-E_z' * eps * mu - J_z * mu - B_x_y + B_y_x) + (1) * (-E_x * E_x_y * eps * mu - E_y * E_y_y * eps * mu - E_z * E_z_y * eps * mu - B_x * B_x_y - B_y * B_y_y - B_z * B_z_y + mu * u_y) := by clear gauss no_poles faraday_x faraday_z ampere_x ampere_z density_along_y zero_1 zero_2 zero_3 zero_4 zero_5 zero_6 zero_7; grind
    rw [identity, zero_7, zero_1, zero_5, zero_6, zero_2, zero_3, zero_4]
    clear gauss no_poles faraday_x faraday_z ampere_x ampere_z density_along_y zero_1 zero_2 zero_3 zero_4 zero_5 zero_6 zero_7; grind
  have done : (B_x * E_z' * eps * mu + B_x' * E_z * eps * mu - B_z * E_x' * eps * mu - B_z' * E_x * eps * mu - E_x * E_y_x * eps * mu - E_x_x * E_y * eps * mu - 2 * E_y * E_y_y * eps * mu - E_y * E_z_z * eps * mu - E_y_z * E_z * eps * mu + B_x * J_z * mu - B_z * J_x * mu + E_y * mu * rho - B_x * B_y_x - B_x_x * B_y - 2 * B_y * B_y_y - B_y * B_z_z - B_y_z * B_z + mu * u_y : Number) = 0 := product
  clear product gauss no_poles faraday_x faraday_z ampere_x ampere_z density_along_y zero_1 zero_2 zero_3 zero_4 zero_5 zero_6 zero_7
  have apart : ((rho * E_y + J_z * B_x - J_x * B_z + eps * (B_x * E_z' + B_x' * E_z - B_z * E_x' - B_z' * E_x)) : Number) = (B_x * E_z' * eps * mu + B_x' * E_z * eps * mu - B_z * E_x' * eps * mu - B_z' * E_x * eps * mu - E_x * E_y_x * eps * mu - E_x_x * E_y * eps * mu - 2 * E_y * E_y_y * eps * mu - E_y * E_z_z * eps * mu - E_y_z * E_z * eps * mu + B_x * J_z * mu - B_z * J_x * mu + E_y * mu * rho - B_x * B_y_x - B_x_x * B_y - 2 * B_y * B_y_y - B_y * B_z_z - B_y_z * B_z + mu * u_y) * (mu⁻¹) + (eps * ((E_x_x + E_y_y + E_z_z) * E_y + E_x * E_y_x + E_y * E_y_y + E_z * E_y_z) + ((B_x_x + B_y_y + B_z_z) * B_y + B_x * B_y_x + B_y * B_y_y + B_z * B_y_z) * mu⁻¹ - u_y) := by clear done nonzero_1; grind
  exact same apart done

/-- the force on the charges and the momentum of the fields come from their tension (z component) -/
theorem momentum.z
    (B_x B_x' B_x_x B_x_z B_y B_y' B_y_y B_y_z B_z B_z_x B_z_y B_z_z E_x E_x' E_x_x E_x_z E_y E_y' E_y_y E_y_z E_z E_z_x E_z_y E_z_z J_x J_y eps mu rho u_z : Number)
    -- electric fields begin and end at charges
    (gauss : E_x_x + E_y_y + E_z_z = rho * eps⁻¹)
    -- magnetic fields begin and end nowhere
    (no_poles : B_x_x + B_y_y + B_z_z = 0)
    -- a changing magnetic field makes an electric one
    (faraday_x : E_z_y - E_y_z = -B_x')
    -- a changing magnetic field makes an electric one
    (faraday_y : E_x_z - E_z_x = -B_y')
    -- currents and changing electric fields make a magnetic one
    (ampere_x : B_z_y - B_y_z = mu * (J_x + eps * E_x'))
    -- currents and changing electric fields make a magnetic one
    (ampere_y : B_x_z - B_z_x = mu * (J_y + eps * E_y'))
    -- how density changes along z, worked out by YKN
    (density_along_z : -E_x * E_x_z * eps * mu - E_y * E_y_z * eps * mu - E_z * E_z_z * eps * mu - B_x * B_x_z - B_y * B_y_z - B_z * B_z_z + mu * u_z = 0)
    -- a formula divides by it
    (nonzero_1 : eps ≠ 0)
    -- the result divides by it
    (nonzero_2 : mu ≠ 0)
    : rho * E_z + J_x * B_y - J_y * B_x + eps * (-B_x * E_y' - B_x' * E_y + B_y * E_x' + B_y' * E_x) = eps * ((E_x_x + E_y_y + E_z_z) * E_z + E_x * E_z_x + E_y * E_z_y + E_z * E_z_z) + ((B_x_x + B_y_y + B_z_z) * B_z + B_x * B_z_x + B_y * B_z_y + B_z * B_z_z) * mu⁻¹ - u_z := by
  have zero_1 : (E_x_x * eps + E_y_y * eps + E_z_z * eps - rho : Number) = 0 := by clear no_poles faraday_x faraday_y ampere_x ampere_y density_along_z; grind
  have zero_2 := no_poles
  have zero_3 : (B_x' - E_y_z + E_z_y : Number) = 0 := by clear gauss no_poles faraday_y ampere_x ampere_y density_along_z zero_1 zero_2; grind
  have zero_4 : (B_y' + E_x_z - E_z_x : Number) = 0 := by clear gauss no_poles faraday_x ampere_x ampere_y density_along_z zero_1 zero_2 zero_3; grind
  have zero_5 : (-E_x' * eps * mu - J_x * mu - B_y_z + B_z_y : Number) = 0 := by clear gauss no_poles faraday_x faraday_y ampere_y density_along_z zero_1 zero_2 zero_3 zero_4; grind
  have zero_6 : (-E_y' * eps * mu - J_y * mu + B_x_z - B_z_x : Number) = 0 := by clear gauss no_poles faraday_x faraday_y ampere_x density_along_z zero_1 zero_2 zero_3 zero_4 zero_5; grind
  have zero_7 := density_along_z
  have product : ((-B_x * E_y' * eps * mu - B_x' * E_y * eps * mu + B_y * E_x' * eps * mu + B_y' * E_x * eps * mu - E_x * E_z_x * eps * mu - E_x_x * E_z * eps * mu - E_y * E_z_y * eps * mu - E_y_y * E_z * eps * mu - 2 * E_z * E_z_z * eps * mu - B_x * J_y * mu + B_y * J_x * mu + E_z * mu * rho - B_x * B_z_x - B_x_x * B_z - B_y * B_z_y - B_y_y * B_z - 2 * B_z * B_z_z + mu * u_z) : Number) = 0 := by
    have identity : ((-B_x * E_y' * eps * mu - B_x' * E_y * eps * mu + B_y * E_x' * eps * mu + B_y' * E_x * eps * mu - E_x * E_z_x * eps * mu - E_x_x * E_z * eps * mu - E_y * E_z_y * eps * mu - E_y_y * E_z * eps * mu - 2 * E_z * E_z_z * eps * mu - B_x * J_y * mu + B_y * J_x * mu + E_z * mu * rho - B_x * B_z_x - B_x_x * B_z - B_y * B_z_y - B_y_y * B_z - 2 * B_z * B_z_z + mu * u_z) : Number) = (-E_z * mu) * (E_x_x * eps + E_y_y * eps + E_z_z * eps - rho) + (-B_z) * (B_x_x + B_y_y + B_z_z) + (-E_y * eps * mu) * (B_x' - E_y_z + E_z_y) + (E_x * eps * mu) * (B_y' + E_x_z - E_z_x) + (-B_y) * (-E_x' * eps * mu - J_x * mu - B_y_z + B_z_y) + (B_x) * (-E_y' * eps * mu - J_y * mu + B_x_z - B_z_x) + (1) * (-E_x * E_x_z * eps * mu - E_y * E_y_z * eps * mu - E_z * E_z_z * eps * mu - B_x * B_x_z - B_y * B_y_z - B_z * B_z_z + mu * u_z) := by clear gauss no_poles faraday_x faraday_y ampere_x ampere_y density_along_z zero_1 zero_2 zero_3 zero_4 zero_5 zero_6 zero_7; grind
    rw [identity, zero_7, zero_1, zero_5, zero_6, zero_2, zero_3, zero_4]
    clear gauss no_poles faraday_x faraday_y ampere_x ampere_y density_along_z zero_1 zero_2 zero_3 zero_4 zero_5 zero_6 zero_7; grind
  have done : (-B_x * E_y' * eps * mu - B_x' * E_y * eps * mu + B_y * E_x' * eps * mu + B_y' * E_x * eps * mu - E_x * E_z_x * eps * mu - E_x_x * E_z * eps * mu - E_y * E_z_y * eps * mu - E_y_y * E_z * eps * mu - 2 * E_z * E_z_z * eps * mu - B_x * J_y * mu + B_y * J_x * mu + E_z * mu * rho - B_x * B_z_x - B_x_x * B_z - B_y * B_z_y - B_y_y * B_z - 2 * B_z * B_z_z + mu * u_z : Number) = 0 := product
  clear product gauss no_poles faraday_x faraday_y ampere_x ampere_y density_along_z zero_1 zero_2 zero_3 zero_4 zero_5 zero_6 zero_7
  have apart : ((rho * E_z + J_x * B_y - J_y * B_x + eps * (-B_x * E_y' - B_x' * E_y + B_y * E_x' + B_y' * E_x)) : Number) = (-B_x * E_y' * eps * mu - B_x' * E_y * eps * mu + B_y * E_x' * eps * mu + B_y' * E_x * eps * mu - E_x * E_z_x * eps * mu - E_x_x * E_z * eps * mu - E_y * E_z_y * eps * mu - E_y_y * E_z * eps * mu - 2 * E_z * E_z_z * eps * mu - B_x * J_y * mu + B_y * J_x * mu + E_z * mu * rho - B_x * B_z_x - B_x_x * B_z - B_y * B_z_y - B_y_y * B_z - 2 * B_z * B_z_z + mu * u_z) * (mu⁻¹) + (eps * ((E_x_x + E_y_y + E_z_z) * E_z + E_x * E_z_x + E_y * E_z_y + E_z * E_z_z) + ((B_x_x + B_y_y + B_z_z) * B_z + B_x * B_z_x + B_y * B_z_y + B_z * B_z_z) * mu⁻¹ - u_z) := by clear done nonzero_1; grind
  exact same apart done

/-- the electric field moves as a wave, at the speed of light (x component) -/
theorem waves.x
    (B_y_z' B_z_y' E_x'' E_x_xx E_x_yy E_x_zz E_y_xy E_z_xz J_x' eps mu rho_x : Number)
    -- how gauss changes along x, worked out by YKN
    (gauss_along_x : E_x_xx * eps + E_y_xy * eps + E_z_xz * eps - rho_x = 0)
    -- how faraday.y changes along z, worked out by YKN
    (faraday_y_along_z : B_y_z' + E_x_zz - E_z_xz = 0)
    -- how faraday.z changes along y, worked out by YKN
    (faraday_z_along_y : B_z_y' - E_x_yy + E_y_xy = 0)
    -- the rate of change of ampere.x, worked out by YKN
    (ampere_x_rate : -E_x'' * eps * mu - J_x' * mu - B_y_z' + B_z_y' = 0)
    -- the result divides by it
    (nonzero_1 : eps ≠ 0)
    : E_x_xx + E_x_yy + E_x_zz = mu * eps * E_x'' + mu * J_x' + rho_x * eps⁻¹ := by
  have zero_1 := gauss_along_x
  have zero_2 := faraday_y_along_z
  have zero_3 := faraday_z_along_y
  have zero_4 := ampere_x_rate
  have product : ((-E_x'' * eps^2 * mu - J_x' * eps * mu + E_x_xx * eps + E_x_yy * eps + E_x_zz * eps - rho_x) : Number) = 0 := by
    have identity : ((-E_x'' * eps^2 * mu - J_x' * eps * mu + E_x_xx * eps + E_x_yy * eps + E_x_zz * eps - rho_x) : Number) = (1) * (E_x_xx * eps + E_y_xy * eps + E_z_xz * eps - rho_x) + (eps) * (B_y_z' + E_x_zz - E_z_xz) + (-eps) * (B_z_y' - E_x_yy + E_y_xy) + (eps) * (-E_x'' * eps * mu - J_x' * mu - B_y_z' + B_z_y') := by clear gauss_along_x faraday_y_along_z faraday_z_along_y ampere_x_rate zero_1 zero_2 zero_3 zero_4; grind
    rw [identity, zero_1, zero_4, zero_2, zero_3]
    clear gauss_along_x faraday_y_along_z faraday_z_along_y ampere_x_rate zero_1 zero_2 zero_3 zero_4; grind
  have done : (-E_x'' * eps^2 * mu - J_x' * eps * mu + E_x_xx * eps + E_x_yy * eps + E_x_zz * eps - rho_x : Number) = 0 := product
  clear product gauss_along_x faraday_y_along_z faraday_z_along_y ampere_x_rate zero_1 zero_2 zero_3 zero_4
  have apart : ((E_x_xx + E_x_yy + E_x_zz) : Number) = (-E_x'' * eps^2 * mu - J_x' * eps * mu + E_x_xx * eps + E_x_yy * eps + E_x_zz * eps - rho_x) * (eps⁻¹) + (mu * eps * E_x'' + mu * J_x' + rho_x * eps⁻¹) := by clear done; grind
  exact same apart done

/-- the electric field moves as a wave, at the speed of light (y component) -/
theorem waves.y
    (B_x_z' B_z_x' E_x_xy E_y'' E_y_xx E_y_yy E_y_zz E_z_yz J_y' eps mu rho_y : Number)
    -- how gauss changes along y, worked out by YKN
    (gauss_along_y : E_x_xy * eps + E_y_yy * eps + E_z_yz * eps - rho_y = 0)
    -- how faraday.x changes along z, worked out by YKN
    (faraday_x_along_z : B_x_z' - E_y_zz + E_z_yz = 0)
    -- how faraday.z changes along x, worked out by YKN
    (faraday_z_along_x : B_z_x' - E_x_xy + E_y_xx = 0)
    -- the rate of change of ampere.y, worked out by YKN
    (ampere_y_rate : -E_y'' * eps * mu - J_y' * mu + B_x_z' - B_z_x' = 0)
    -- the result divides by it
    (nonzero_1 : eps ≠ 0)
    : E_y_xx + E_y_yy + E_y_zz = mu * eps * E_y'' + mu * J_y' + rho_y * eps⁻¹ := by
  have zero_1 := gauss_along_y
  have zero_2 := faraday_x_along_z
  have zero_3 := faraday_z_along_x
  have zero_4 := ampere_y_rate
  have product : ((-E_y'' * eps^2 * mu - J_y' * eps * mu + E_y_xx * eps + E_y_yy * eps + E_y_zz * eps - rho_y) : Number) = 0 := by
    have identity : ((-E_y'' * eps^2 * mu - J_y' * eps * mu + E_y_xx * eps + E_y_yy * eps + E_y_zz * eps - rho_y) : Number) = (1) * (E_x_xy * eps + E_y_yy * eps + E_z_yz * eps - rho_y) + (-eps) * (B_x_z' - E_y_zz + E_z_yz) + (eps) * (B_z_x' - E_x_xy + E_y_xx) + (eps) * (-E_y'' * eps * mu - J_y' * mu + B_x_z' - B_z_x') := by clear gauss_along_y faraday_x_along_z faraday_z_along_x ampere_y_rate zero_1 zero_2 zero_3 zero_4; grind
    rw [identity, zero_1, zero_4, zero_2, zero_3]
    clear gauss_along_y faraday_x_along_z faraday_z_along_x ampere_y_rate zero_1 zero_2 zero_3 zero_4; grind
  have done : (-E_y'' * eps^2 * mu - J_y' * eps * mu + E_y_xx * eps + E_y_yy * eps + E_y_zz * eps - rho_y : Number) = 0 := product
  clear product gauss_along_y faraday_x_along_z faraday_z_along_x ampere_y_rate zero_1 zero_2 zero_3 zero_4
  have apart : ((E_y_xx + E_y_yy + E_y_zz) : Number) = (-E_y'' * eps^2 * mu - J_y' * eps * mu + E_y_xx * eps + E_y_yy * eps + E_y_zz * eps - rho_y) * (eps⁻¹) + (mu * eps * E_y'' + mu * J_y' + rho_y * eps⁻¹) := by clear done; grind
  exact same apart done

/-- the electric field moves as a wave, at the speed of light (z component) -/
theorem waves.z
    (B_x_y' B_y_x' E_x_xz E_y_yz E_z'' E_z_xx E_z_yy E_z_zz J_z' eps mu rho_z : Number)
    -- how gauss changes along z, worked out by YKN
    (gauss_along_z : E_x_xz * eps + E_y_yz * eps + E_z_zz * eps - rho_z = 0)
    -- how faraday.x changes along y, worked out by YKN
    (faraday_x_along_y : B_x_y' - E_y_yz + E_z_yy = 0)
    -- how faraday.y changes along x, worked out by YKN
    (faraday_y_along_x : B_y_x' + E_x_xz - E_z_xx = 0)
    -- the rate of change of ampere.z, worked out by YKN
    (ampere_z_rate : -E_z'' * eps * mu - J_z' * mu - B_x_y' + B_y_x' = 0)
    -- the result divides by it
    (nonzero_1 : eps ≠ 0)
    : E_z_xx + E_z_yy + E_z_zz = mu * eps * E_z'' + mu * J_z' + rho_z * eps⁻¹ := by
  have zero_1 := gauss_along_z
  have zero_2 := faraday_x_along_y
  have zero_3 := faraday_y_along_x
  have zero_4 := ampere_z_rate
  have product : ((-E_z'' * eps^2 * mu - J_z' * eps * mu + E_z_xx * eps + E_z_yy * eps + E_z_zz * eps - rho_z) : Number) = 0 := by
    have identity : ((-E_z'' * eps^2 * mu - J_z' * eps * mu + E_z_xx * eps + E_z_yy * eps + E_z_zz * eps - rho_z) : Number) = (1) * (E_x_xz * eps + E_y_yz * eps + E_z_zz * eps - rho_z) + (eps) * (B_x_y' - E_y_yz + E_z_yy) + (-eps) * (B_y_x' + E_x_xz - E_z_xx) + (eps) * (-E_z'' * eps * mu - J_z' * mu - B_x_y' + B_y_x') := by clear gauss_along_z faraday_x_along_y faraday_y_along_x ampere_z_rate zero_1 zero_2 zero_3 zero_4; grind
    rw [identity, zero_1, zero_4, zero_2, zero_3]
    clear gauss_along_z faraday_x_along_y faraday_y_along_x ampere_z_rate zero_1 zero_2 zero_3 zero_4; grind
  have done : (-E_z'' * eps^2 * mu - J_z' * eps * mu + E_z_xx * eps + E_z_yy * eps + E_z_zz * eps - rho_z : Number) = 0 := product
  clear product gauss_along_z faraday_x_along_y faraday_y_along_x ampere_z_rate zero_1 zero_2 zero_3 zero_4
  have apart : ((E_z_xx + E_z_yy + E_z_zz) : Number) = (-E_z'' * eps^2 * mu - J_z' * eps * mu + E_z_xx * eps + E_z_yy * eps + E_z_zz * eps - rho_z) * (eps⁻¹) + (mu * eps * E_z'' + mu * J_z' + rho_z * eps⁻¹) := by clear done; grind
  exact same apart done

end maxwell

/-! ## An orbiter around the Moon, in the frame that turns with it -/

namespace moon_frame

/-- a Jacobi integral for any gravity field that is fixed in the frame -/
theorem integral
    (U' Ut Ux Uy Uz w w' x x' x'' y y' y'' z' z'' : Number)
    -- along x only the Moon pulls, and the frame adds the other terms
    (motion_x : x'' = 2 * w * y' + w' * y + w^2 * x + Ux)
    -- and so it is along y
    (motion_y : y'' = -2 * w * x' - w' * x + w^2 * y + Uy)
    -- along the axis the frame adds nothing, because the axis is fixed
    (motion_z : z'' = Uz)
    -- the chain rule along the orbit
    (chain : U' = Ux * x' + Uy * y' + Uz * z' + Ut)
    -- the field is fixed in the frame: no tides
    (rigid : Ut = 0)
    -- the Moon turns evenly: no libration in longitude
    (even_turn : w' = 0)
    : (-w^2 * x * x' - w^2 * y * y' - w * w' * x^2 - w * w' * y^2 + x' * x'' + y' * y'' + z' * z'' - U') = 0 := by
  have zero_1 : (-w^2 * x - 2 * w * y' - w' * y - Ux + x'' : Number) = 0 := by clear motion_y motion_z chain rigid even_turn; grind
  have zero_2 : (-w^2 * y + 2 * w * x' + w' * x - Uy + y'' : Number) = 0 := by clear motion_x motion_z chain rigid even_turn zero_1; grind
  have zero_3 : (-Uz + z'' : Number) = 0 := by clear motion_x motion_y chain rigid even_turn zero_1 zero_2; grind
  have zero_4 : (-Ux * x' - Uy * y' - Uz * z' + U' - Ut : Number) = 0 := by clear motion_x motion_y motion_z rigid even_turn zero_1 zero_2 zero_3; grind
  have zero_5 := rigid
  have zero_6 := even_turn
  have product : ((-w^2 * x * x' - w^2 * y * y' - w * w' * x^2 - w * w' * y^2 + x' * x'' + y' * y'' + z' * z'' - U') : Number) = 0 := by
    have identity : ((-w^2 * x * x' - w^2 * y * y' - w * w' * x^2 - w * w' * y^2 + x' * x'' + y' * y'' + z' * z'' - U') : Number) = (x') * (-w^2 * x - 2 * w * y' - w' * y - Ux + x'') + (y') * (-w^2 * y + 2 * w * x' + w' * x - Uy + y'') + (z') * (-Uz + z'') + (-1) * (-Ux * x' - Uy * y' - Uz * z' + U' - Ut) + (-1) * (Ut) + (-w * x^2 - w * y^2 - x * y' + x' * y) * (w') := by clear motion_x motion_y motion_z chain rigid even_turn zero_1 zero_2 zero_3 zero_4 zero_5 zero_6; grind
    rw [identity, zero_1, zero_2, zero_4, zero_3, zero_5, zero_6]
    clear motion_x motion_y motion_z chain rigid even_turn zero_1 zero_2 zero_3 zero_4 zero_5 zero_6; grind
  have done : (-w^2 * x * x' - w^2 * y * y' - w * w' * x^2 - w * w' * y^2 + x' * x'' + y' * y'' + z' * z'' - U' : Number) = 0 := product
  clear product motion_x motion_y motion_z chain rigid even_turn zero_1 zero_2 zero_3 zero_4 zero_5 zero_6
  have apart : ((-w^2 * x * x' - w^2 * y * y' - w * w' * x^2 - w * w' * y^2 + x' * x'' + y' * y'' + z' * z'' - U') : Number) = (-w^2 * x * x' - w^2 * y * y' - w * w' * x^2 - w * w' * y^2 + x' * x'' + y' * y'' + z' * z'' - U') * (1) + 0 := by clear done; grind
  exact same apart done

end moon_frame

/-! ## A nearly circular orbit above the equator of a flattened planet -/

namespace near_circle

/-- the distance swings about the circle like a spring -/
theorem frequency
    (J2 R a h mu r r'' x x'' : Number)
    (offset : r = a * (1 + x))
    -- the rate of change of offset, worked out by YKN
    (offset_rate_rate : -a * x'' + r'' = 0)
    -- only the planet pulls, with its flattening, and the orbit lies above the equator
    (radial : r'' = h^2 * r⁻¹^3 - mu * r⁻¹^2 - 3 * 2⁻¹ * mu * J2 * R^2 * r⁻¹^4)
    -- the angular momentum is that of the circle
    (circle : h^2 = mu * a * (1 + 3 * 2⁻¹ * J2 * (R * a⁻¹)^2))
    -- a formula divides by it
    (nonzero_1 : r ≠ 0)
    -- a formula divides by it
    (nonzero_2 : a ≠ 0)
    : x'' = -mu * a⁻¹^3 * (1 - 3 * 2⁻¹ * J2 * (R * a⁻¹)^2) * x + (-(3 * 2⁻¹) * J2 * R^2 * a^4 * mu * x^2 - (3 * 2⁻¹) * J2 * R^2 * a^3 * mu * r * x^2 - (3 * 2⁻¹) * J2 * R^2 * a^2 * mu * r^2 * x^2 - (3 * 2⁻¹) * J2 * R^2 * a * mu * r^3 * x^2 + a^5 * mu * r * x^2 + a^4 * mu * r^2 * x^2 + a^3 * mu * r^3 * x^2) * r⁻¹^4 * a⁻¹^5 := by
  have zero_1 : (-a * x - a + r : Number) = 0 := by clear offset_rate_rate radial circle; grind
  have zero_2 := offset_rate_rate
  have zero_3 : (r^4 * r'' + (3 * 2⁻¹) * J2 * R^2 * mu - h^2 * r + mu * r^2 : Number) = 0 := by clear offset offset_rate_rate circle zero_1 zero_2; grind
  have zero_4 : (-(3 * 2⁻¹) * J2 * R^2 * mu - a^2 * mu + a * h^2 : Number) = 0 := by clear offset offset_rate_rate radial zero_1 zero_2 zero_3; grind
  have product : (((r) * ((r) * ((r) * ((r) * ((a^5 * x'' - (3 * 2⁻¹) * J2 * R^2 * mu * x + a^2 * mu * x))))) - (-(3 * 2⁻¹) * J2 * R^2 * a^4 * mu * x^2 - (3 * 2⁻¹) * J2 * R^2 * a^3 * mu * r * x^2 - (3 * 2⁻¹) * J2 * R^2 * a^2 * mu * r^2 * x^2 - (3 * 2⁻¹) * J2 * R^2 * a * mu * r^3 * x^2 + a^5 * mu * r * x^2 + a^4 * mu * r^2 * x^2 + a^3 * mu * r^3 * x^2)) : Number) = 0 := by
    have identity : (((r) * ((r) * ((r) * ((r) * ((a^5 * x'' - (3 * 2⁻¹) * J2 * R^2 * mu * x + a^2 * mu * x))))) - (-(3 * 2⁻¹) * J2 * R^2 * a^4 * mu * x^2 - (3 * 2⁻¹) * J2 * R^2 * a^3 * mu * r * x^2 - (3 * 2⁻¹) * J2 * R^2 * a^2 * mu * r^2 * x^2 - (3 * 2⁻¹) * J2 * R^2 * a * mu * r^3 * x^2 + a^5 * mu * r * x^2 + a^4 * mu * r^2 * x^2 + a^3 * mu * r^3 * x^2)) : Number) = (-(3 * 2⁻¹) * J2 * R^2 * a^3 * mu * x - (3 * 2⁻¹) * J2 * R^2 * a^2 * mu * r * x - (3 * 2⁻¹) * J2 * R^2 * a * mu * r^2 * x - (3 * 2⁻¹) * J2 * R^2 * mu * r^3 * x + a^4 * mu * r * x + a^3 * mu * r^2 * x + a^2 * mu * r^3 * x - a^5 * mu + a^4 * h^2 - a^4 * mu * r) * (-a * x - a + r) + (-a^4 * r^4) * (-a * x'' + r'') + (a^4) * (r^4 * r'' + (3 * 2⁻¹) * J2 * R^2 * mu - h^2 * r + mu * r^2) + (a^4 * x + a^4) * (-(3 * 2⁻¹) * J2 * R^2 * mu - a^2 * mu + a * h^2) := by clear offset offset_rate_rate radial circle zero_1 zero_2 zero_3 zero_4; grind
    rw [identity, zero_3, zero_4, zero_1, zero_2]
    clear offset offset_rate_rate radial circle zero_1 zero_2 zero_3 zero_4; grind
  have done : (a^5 * x'' - (3 * 2⁻¹) * J2 * R^2 * mu * x + a^2 * mu * x : Number) = (((((-(3 * 2⁻¹) * J2 * R^2 * a^4 * mu * x^2 - (3 * 2⁻¹) * J2 * R^2 * a^3 * mu * r * x^2 - (3 * 2⁻¹) * J2 * R^2 * a^2 * mu * r^2 * x^2 - (3 * 2⁻¹) * J2 * R^2 * a * mu * r^3 * x^2 + a^5 * mu * r * x^2 + a^4 * mu * r^2 * x^2 + a^3 * mu * r^3 * x^2) * r⁻¹) * r⁻¹) * r⁻¹) * r⁻¹) := solve (solve (solve (solve (equal (product)) nonzero_1) nonzero_1) nonzero_1) nonzero_1
  clear product offset offset_rate_rate radial circle zero_1 zero_2 zero_3 zero_4
  have apart : (x'' : Number) = (a^5 * x'' - (3 * 2⁻¹) * J2 * R^2 * mu * x + a^2 * mu * x) * (a⁻¹^5) + (-mu * a⁻¹^3 * (1 - 3 * 2⁻¹ * J2 * (R * a⁻¹)^2) * x) := by clear done nonzero_1; grind
  refine (put apart done).trans (congrArg ((-mu * a⁻¹^3 * (1 - 3 * 2⁻¹ * J2 * (R * a⁻¹)^2) * x) + ·) ?_)
  clear done apart nonzero_1 nonzero_2
  generalize a⁻¹ = over_1
  generalize r⁻¹ = over_2
  grind

/-- the nearest point of the orbit moves forward -/
theorem advance
    (J2 P R a h k mu n : Number)
    (turn : n = h * a⁻¹^2)
    -- the nearest point moves on by what the swing lags behind in one turn
    (shift : P = n - k)
    -- the angular momentum is that of the circle
    (circle : h^2 = mu * a * (1 + 3 * 2⁻¹ * J2 * (R * a⁻¹)^2))
    -- the swing has the frequency that the first result gives
    (swing : k^2 = mu * a⁻¹^3 * (1 - 3 * 2⁻¹ * J2 * (R * a⁻¹)^2))
    -- a formula divides by it
    (nonzero_1 : a ≠ 0)
    -- because n > 0, k > 0
    (nonzero_2 : k + n ≠ 0)
    : P = 3 * 2⁻¹ * n * J2 * (R * a⁻¹)^2 + ((9 * 4⁻¹) * J2^2 * P^3 * R^4 - (27 * 4⁻¹) * J2^2 * P^2 * R^4 * n + 9 * J2^2 * P * R^4 * n^2 - (9 * 2⁻¹) * J2^2 * R^4 * n^3) * a⁻¹^4 * (k + n)⁻¹^2 := by
  have zero_1 : (a^2 * n - h : Number) = 0 := by clear shift circle swing; grind
  have zero_2 : (P + k - n : Number) = 0 := by clear turn circle swing zero_1; grind
  have zero_3 : (-(3 * 2⁻¹) * J2 * R^2 * mu - a^2 * mu + a * h^2 : Number) = 0 := by clear turn shift swing zero_1 zero_2; grind
  have zero_4 : (a^5 * k^2 + (3 * 2⁻¹) * J2 * R^2 * mu - a^2 * mu : Number) = 0 := by clear turn shift circle zero_1 zero_2 zero_3; grind
  have product : ((a) * ((a) * ((a) * ((a) * ((a) * (((k + n) * ((k + n) * ((a) * ((a) * ((-(3 * 2⁻¹) * J2 * R^2 * n + P * a^2))))) - ((9 * 4⁻¹) * J2^2 * P^3 * R^4 - (27 * 4⁻¹) * J2^2 * P^2 * R^4 * n + 9 * J2^2 * P * R^4 * n^2 - (9 * 2⁻¹) * J2^2 * R^4 * n^3))))))) : Number) = 0 := by
    have identity : ((a) * ((a) * ((a) * ((a) * ((a) * (((k + n) * ((k + n) * ((a) * ((a) * ((-(3 * 2⁻¹) * J2 * R^2 * n + P * a^2))))) - ((9 * 4⁻¹) * J2^2 * P^3 * R^4 - (27 * 4⁻¹) * J2^2 * P^2 * R^4 * n + 9 * J2^2 * P * R^4 * n^2 - (9 * 2⁻¹) * J2^2 * R^4 * n^3))))))) : Number) = (-(9 * 4⁻¹) * J2^2 * P * R^4 * a^3 * n + (9 * 4⁻¹) * J2^2 * R^4 * a^3 * n^2 + 3 * J2 * P * R^2 * a^5 * n - (9 * 2⁻¹) * J2 * R^2 * a^5 * n^2 - (9 * 4⁻¹) * J2^2 * P * R^4 * a * h + (9 * 4⁻¹) * J2^2 * R^4 * a * h * n - P * a^7 * n + 2 * a^7 * n^2 + 3 * J2 * P * R^2 * a^3 * h - (9 * 2⁻¹) * J2 * R^2 * a^3 * h * n - P * a^5 * h + 2 * a^5 * h * n) * (a^2 * n - h) + (-(9 * 4⁻¹) * J2^2 * P^2 * R^4 * a^5 + (9 * 4⁻¹) * J2^2 * P * R^4 * a^5 * k + (9 * 2⁻¹) * J2^2 * P * R^4 * a^5 * n - (9 * 4⁻¹) * J2^2 * R^4 * a^5 * k * n - (9 * 4⁻¹) * J2^2 * R^4 * a^5 * n^2 - 3 * J2 * R^2 * a^7 * n^2 + 2 * a^9 * k * n + 2 * a^9 * n^2) * (P + k - n) + (-(9 * 4⁻¹) * J2^2 * P * R^4 + (9 * 4⁻¹) * J2^2 * R^4 * n + 3 * J2 * P * R^2 * a^2 - (9 * 2⁻¹) * J2 * R^2 * a^2 * n - P * a^4 + 2 * a^4 * n) * (-(3 * 2⁻¹) * J2 * R^2 * mu - a^2 * mu + a * h^2) + (-(9 * 4⁻¹) * J2^2 * P * R^4 + (9 * 4⁻¹) * J2^2 * R^4 * n - (3 * 2⁻¹) * J2 * R^2 * a^2 * n + P * a^4 - 2 * a^4 * n) * (a^5 * k^2 + (3 * 2⁻¹) * J2 * R^2 * mu - a^2 * mu) := by clear turn shift circle swing zero_1 zero_2 zero_3 zero_4; grind
    rw [identity, zero_4, zero_3, zero_1, zero_2]
    clear turn shift circle swing zero_1 zero_2 zero_3 zero_4; grind
  have done : (-(3 * 2⁻¹) * J2 * R^2 * n + P * a^2 : Number) = ((((((9 * 4⁻¹) * J2^2 * P^3 * R^4 - (27 * 4⁻¹) * J2^2 * P^2 * R^4 * n + 9 * J2^2 * P * R^4 * n^2 - (9 * 2⁻¹) * J2^2 * R^4 * n^3) * (k + n)⁻¹) * (k + n)⁻¹) * a⁻¹) * a⁻¹) := solve (solve (solve (solve (equal (cancel (cancel (cancel (cancel (cancel (product) nonzero_1) nonzero_1) nonzero_1) nonzero_1) nonzero_1)) nonzero_2) nonzero_2) nonzero_1) nonzero_1
  clear product turn shift circle swing zero_1 zero_2 zero_3 zero_4
  have apart : (P : Number) = (-(3 * 2⁻¹) * J2 * R^2 * n + P * a^2) * (a⁻¹^2) + 3 * 2⁻¹ * n * J2 * (R * a⁻¹)^2 := by clear done nonzero_2; grind
  refine (put apart done).trans (congrArg (3 * 2⁻¹ * n * J2 * (R * a⁻¹)^2 + ·) ?_)
  clear done apart nonzero_1 nonzero_2
  generalize a⁻¹ = over_1
  generalize (k + n)⁻¹ = over_2
  grind

end near_circle

/-! ## A pendulum that swings a little -/

namespace pendulum

/-- the frequency does not depend on how far the pendulum swings -/
theorem frequency
    (L acc d g s theta w : Number)
    (arc : d = L * theta)
    -- the part of gravity along the arc; no friction
    (fall : acc = g * s)
    -- the displacement follows a sine in time
    (swing : acc = d * w^2)
    -- the sine of an angle is off by at most a sixth of its cube
    (small_angle : s = theta)
    -- because theta > 0
    (nonzero_1 : theta ≠ 0)
    : w^2 * L = g := by
  have zero_1 : (-L * theta + d : Number) = 0 := by clear fall swing small_angle; grind
  have zero_2 : (-g * s + acc : Number) = 0 := by clear arc swing small_angle zero_1; grind
  have zero_3 : (-d * w^2 + acc : Number) = 0 := by clear arc fall small_angle zero_1 zero_2; grind
  have zero_4 : (s - theta : Number) = 0 := by clear arc fall swing zero_1 zero_2 zero_3; grind
  have product : ((theta) * ((L * w^2 - g)) : Number) = 0 := by
    have identity : ((theta) * ((L * w^2 - g)) : Number) = (-w^2) * (-L * theta + d) + (1) * (-g * s + acc) + (-1) * (-d * w^2 + acc) + (g) * (s - theta) := by clear arc fall swing small_angle zero_1 zero_2 zero_3 zero_4; grind
    rw [identity, zero_1, zero_3, zero_2, zero_4]
    clear arc fall swing small_angle zero_1 zero_2 zero_3 zero_4; grind
  have done : (L * w^2 - g : Number) = 0 := cancel (product) nonzero_1
  clear product arc fall swing small_angle zero_1 zero_2 zero_3 zero_4
  have apart : (w^2 * L : Number) = (L * w^2 - g) * (1) + g := by clear done nonzero_1; grind
  exact same apart done

end pendulum

/-! ## A particle as a wave -/

namespace quantum_wave

/-- the particle is not lost, it only moves -/
theorem somewhere
    (P' V a a' a_xx a_yy a_zz b b' b_xx b_yy b_zz hbar j_x_x j_y_y j_z_z m : Number)
    -- Schroedinger's equation, its imaginary part
    (real_part : hbar * a' = -hbar^2 * 2⁻¹ * m⁻¹ * (b_xx + b_yy + b_zz) + V * b)
    -- Schroedinger's equation, its real part
    (imaginary_part : hbar * b' = hbar^2 * 2⁻¹ * m⁻¹ * (a_xx + a_yy + a_zz) - V * a)
    -- the rate of change of probability, worked out by YKN
    (probability_rate : -2 * a * a' - 2 * b * b' + P' = 0)
    -- how current.x changes along x, worked out by YKN
    (current_x_along_x : -a * b_xx * hbar + a_xx * b * hbar + j_x_x * m = 0)
    -- how current.y changes along y, worked out by YKN
    (current_y_along_y : -a * b_yy * hbar + a_yy * b * hbar + j_y_y * m = 0)
    -- how current.z changes along z, worked out by YKN
    (current_z_along_z : -a * b_zz * hbar + a_zz * b * hbar + j_z_z * m = 0)
    -- a formula divides by it
    (nonzero_1 : m ≠ 0)
    -- because hbar > 0
    (nonzero_2 : hbar ≠ 0)
    : P' + j_x_x + j_y_y + j_z_z = 0 := by
  have zero_1 : (-V * b * m + a' * hbar * m + (1 * 2⁻¹) * b_xx * hbar^2 + (1 * 2⁻¹) * b_yy * hbar^2 + (1 * 2⁻¹) * b_zz * hbar^2 : Number) = 0 := by clear imaginary_part probability_rate current_x_along_x current_y_along_y current_z_along_z; grind
  have zero_2 : (V * a * m - (1 * 2⁻¹) * a_xx * hbar^2 - (1 * 2⁻¹) * a_yy * hbar^2 - (1 * 2⁻¹) * a_zz * hbar^2 + b' * hbar * m : Number) = 0 := by clear real_part probability_rate current_x_along_x current_y_along_y current_z_along_z zero_1; grind
  have zero_3 := probability_rate
  have zero_4 := current_x_along_x
  have zero_5 := current_y_along_y
  have zero_6 := current_z_along_z
  have product : ((m) * ((hbar) * ((P' + j_x_x + j_y_y + j_z_z))) : Number) = 0 := by
    have identity : ((m) * ((hbar) * ((P' + j_x_x + j_y_y + j_z_z))) : Number) = (2 * a) * (-V * b * m + a' * hbar * m + (1 * 2⁻¹) * b_xx * hbar^2 + (1 * 2⁻¹) * b_yy * hbar^2 + (1 * 2⁻¹) * b_zz * hbar^2) + (2 * b) * (V * a * m - (1 * 2⁻¹) * a_xx * hbar^2 - (1 * 2⁻¹) * a_yy * hbar^2 - (1 * 2⁻¹) * a_zz * hbar^2 + b' * hbar * m) + (hbar * m) * (-2 * a * a' - 2 * b * b' + P') + (hbar) * (-a * b_xx * hbar + a_xx * b * hbar + j_x_x * m) + (hbar) * (-a * b_yy * hbar + a_yy * b * hbar + j_y_y * m) + (hbar) * (-a * b_zz * hbar + a_zz * b * hbar + j_z_z * m) := by clear real_part imaginary_part probability_rate current_x_along_x current_y_along_y current_z_along_z zero_1 zero_2 zero_3 zero_4 zero_5 zero_6; grind
    rw [identity, zero_1, zero_2, zero_4, zero_5, zero_6, zero_3]
    clear real_part imaginary_part probability_rate current_x_along_x current_y_along_y current_z_along_z zero_1 zero_2 zero_3 zero_4 zero_5 zero_6; grind
  have done : (P' + j_x_x + j_y_y + j_z_z : Number) = 0 := cancel (cancel (product) nonzero_1) nonzero_2
  clear product real_part imaginary_part probability_rate current_x_along_x current_y_along_y current_z_along_z zero_1 zero_2 zero_3 zero_4 zero_5 zero_6
  have apart : ((P' + j_x_x + j_y_y + j_z_z) : Number) = (P' + j_x_x + j_y_y + j_z_z) * (1) + 0 := by clear done nonzero_1 nonzero_2; grind
  exact same apart done

end quantum_wave

/-! ## A satellite in space -/

namespace satellite

/-- the orbit stays in one plane (x component) -/
theorem plane.x
    (h_x' mu norm_1 r_y r_y'' r_z r_z'' : Number)
    -- only the planet pulls, and it pulls as a point would
    (gravity_y : r_y'' = -mu * r_y * norm_1⁻¹^3)
    -- only the planet pulls, and it pulls as a point would
    (gravity_z : r_z'' = -mu * r_z * norm_1⁻¹^3)
    -- the rate of change of momentum.x, worked out by YKN
    (momentum_x_rate : -r_y * r_z'' + r_y'' * r_z + h_x' = 0)
    -- a formula divides by it
    (nonzero_1 : norm_1 ≠ 0)
    : h_x' = 0 := by
  have zero_1 : (norm_1^3 * r_y'' + mu * r_y : Number) = 0 := by clear gravity_z momentum_x_rate; grind
  have zero_2 : (norm_1^3 * r_z'' + mu * r_z : Number) = 0 := by clear gravity_y momentum_x_rate zero_1; grind
  have zero_3 := momentum_x_rate
  have product : ((norm_1) * ((norm_1) * ((norm_1) * ((h_x')))) : Number) = 0 := by
    have identity : ((norm_1) * ((norm_1) * ((norm_1) * ((h_x')))) : Number) = (-r_z) * (norm_1^3 * r_y'' + mu * r_y) + (r_y) * (norm_1^3 * r_z'' + mu * r_z) + (norm_1^3) * (-r_y * r_z'' + r_y'' * r_z + h_x') := by clear gravity_y gravity_z momentum_x_rate zero_1 zero_2 zero_3; grind
    rw [identity, zero_3, zero_1, zero_2]
    clear gravity_y gravity_z momentum_x_rate zero_1 zero_2 zero_3; grind
  have done : (h_x' : Number) = 0 := cancel (cancel (cancel (product) nonzero_1) nonzero_1) nonzero_1
  clear product gravity_y gravity_z momentum_x_rate zero_1 zero_2 zero_3
  have apart : (h_x' : Number) = (h_x') * (1) + 0 := by clear done nonzero_1; grind
  exact same apart done

/-- the orbit stays in one plane (y component) -/
theorem plane.y
    (h_y' mu norm_1 r_x r_x'' r_z r_z'' : Number)
    -- only the planet pulls, and it pulls as a point would
    (gravity_x : r_x'' = -mu * r_x * norm_1⁻¹^3)
    -- only the planet pulls, and it pulls as a point would
    (gravity_z : r_z'' = -mu * r_z * norm_1⁻¹^3)
    -- the rate of change of momentum.y, worked out by YKN
    (momentum_y_rate : r_x * r_z'' - r_x'' * r_z + h_y' = 0)
    -- a formula divides by it
    (nonzero_1 : norm_1 ≠ 0)
    : h_y' = 0 := by
  have zero_1 : (norm_1^3 * r_x'' + mu * r_x : Number) = 0 := by clear gravity_z momentum_y_rate; grind
  have zero_2 : (norm_1^3 * r_z'' + mu * r_z : Number) = 0 := by clear gravity_x momentum_y_rate zero_1; grind
  have zero_3 := momentum_y_rate
  have product : ((norm_1) * ((norm_1) * ((norm_1) * ((h_y')))) : Number) = 0 := by
    have identity : ((norm_1) * ((norm_1) * ((norm_1) * ((h_y')))) : Number) = (r_z) * (norm_1^3 * r_x'' + mu * r_x) + (-r_x) * (norm_1^3 * r_z'' + mu * r_z) + (norm_1^3) * (r_x * r_z'' - r_x'' * r_z + h_y') := by clear gravity_x gravity_z momentum_y_rate zero_1 zero_2 zero_3; grind
    rw [identity, zero_3, zero_1, zero_2]
    clear gravity_x gravity_z momentum_y_rate zero_1 zero_2 zero_3; grind
  have done : (h_y' : Number) = 0 := cancel (cancel (cancel (product) nonzero_1) nonzero_1) nonzero_1
  clear product gravity_x gravity_z momentum_y_rate zero_1 zero_2 zero_3
  have apart : (h_y' : Number) = (h_y') * (1) + 0 := by clear done nonzero_1; grind
  exact same apart done

/-- the orbit stays in one plane (z component) -/
theorem plane.z
    (h_z' mu norm_1 r_x r_x'' r_y r_y'' : Number)
    -- only the planet pulls, and it pulls as a point would
    (gravity_x : r_x'' = -mu * r_x * norm_1⁻¹^3)
    -- only the planet pulls, and it pulls as a point would
    (gravity_y : r_y'' = -mu * r_y * norm_1⁻¹^3)
    -- the rate of change of momentum.z, worked out by YKN
    (momentum_z_rate : -r_x * r_y'' + r_x'' * r_y + h_z' = 0)
    -- a formula divides by it
    (nonzero_1 : norm_1 ≠ 0)
    : h_z' = 0 := by
  have zero_1 : (norm_1^3 * r_x'' + mu * r_x : Number) = 0 := by clear gravity_y momentum_z_rate; grind
  have zero_2 : (norm_1^3 * r_y'' + mu * r_y : Number) = 0 := by clear gravity_x momentum_z_rate zero_1; grind
  have zero_3 := momentum_z_rate
  have product : ((norm_1) * ((norm_1) * ((norm_1) * ((h_z')))) : Number) = 0 := by
    have identity : ((norm_1) * ((norm_1) * ((norm_1) * ((h_z')))) : Number) = (-r_y) * (norm_1^3 * r_x'' + mu * r_x) + (r_x) * (norm_1^3 * r_y'' + mu * r_y) + (norm_1^3) * (-r_x * r_y'' + r_x'' * r_y + h_z') := by clear gravity_x gravity_y momentum_z_rate zero_1 zero_2 zero_3; grind
    rw [identity, zero_3, zero_1, zero_2]
    clear gravity_x gravity_y momentum_z_rate zero_1 zero_2 zero_3; grind
  have done : (h_z' : Number) = 0 := cancel (cancel (cancel (product) nonzero_1) nonzero_1) nonzero_1
  clear product gravity_x gravity_y momentum_z_rate zero_1 zero_2 zero_3
  have apart : (h_z' : Number) = (h_z') * (1) + 0 := by clear done nonzero_1; grind
  exact same apart done

/-- the energy stays constant -/
theorem energy
    (mu norm_1 r_x r_x' r_x'' r_y r_y' r_y'' r_z r_z' r_z'' : Number)
    -- only the planet pulls, and it pulls as a point would
    (gravity_x : r_x'' = -mu * r_x * norm_1⁻¹^3)
    -- only the planet pulls, and it pulls as a point would
    (gravity_y : r_y'' = -mu * r_y * norm_1⁻¹^3)
    -- only the planet pulls, and it pulls as a point would
    (gravity_z : r_z'' = -mu * r_z * norm_1⁻¹^3)
    -- a formula divides by it
    (nonzero_1 : norm_1 ≠ 0)
    : (norm_1^3 * r_x' * r_x'' + norm_1^3 * r_y' * r_y'' + norm_1^3 * r_z' * r_z'' + mu * r_x * r_x' + mu * r_y * r_y' + mu * r_z * r_z') * norm_1⁻¹^3 = 0 := by
  have zero_1 : (norm_1^3 * r_x'' + mu * r_x : Number) = 0 := by clear gravity_y gravity_z; grind
  have zero_2 : (norm_1^3 * r_y'' + mu * r_y : Number) = 0 := by clear gravity_x gravity_z zero_1; grind
  have zero_3 : (norm_1^3 * r_z'' + mu * r_z : Number) = 0 := by clear gravity_x gravity_y zero_1 zero_2; grind
  have product : ((norm_1^3 * r_x' * r_x'' + norm_1^3 * r_y' * r_y'' + norm_1^3 * r_z' * r_z'' + mu * r_x * r_x' + mu * r_y * r_y' + mu * r_z * r_z') : Number) = 0 := by
    have identity : ((norm_1^3 * r_x' * r_x'' + norm_1^3 * r_y' * r_y'' + norm_1^3 * r_z' * r_z'' + mu * r_x * r_x' + mu * r_y * r_y' + mu * r_z * r_z') : Number) = (r_x') * (norm_1^3 * r_x'' + mu * r_x) + (r_y') * (norm_1^3 * r_y'' + mu * r_y) + (r_z') * (norm_1^3 * r_z'' + mu * r_z) := by clear gravity_x gravity_y gravity_z zero_1 zero_2 zero_3; grind
    rw [identity, zero_1, zero_2, zero_3]
    clear gravity_x gravity_y gravity_z zero_1 zero_2 zero_3; grind
  have done : (norm_1^3 * r_x' * r_x'' + norm_1^3 * r_y' * r_y'' + norm_1^3 * r_z' * r_z'' + mu * r_x * r_x' + mu * r_y * r_y' + mu * r_z * r_z' : Number) = 0 := product
  clear product gravity_x gravity_y gravity_z zero_1 zero_2 zero_3
  have apart : ((norm_1^3 * r_x' * r_x'' + norm_1^3 * r_y' * r_y'' + norm_1^3 * r_z' * r_z'' + mu * r_x * r_x' + mu * r_y * r_y' + mu * r_z * r_z') * norm_1⁻¹^3 : Number) = (norm_1^3 * r_x' * r_x'' + norm_1^3 * r_y' * r_y'' + norm_1^3 * r_z' * r_z'' + mu * r_x * r_x' + mu * r_y * r_y' + mu * r_z * r_z') * (norm_1⁻¹^3) + 0 := by clear done; grind
  exact same apart done

/-- the orbit keeps its shape and its nearest point (x component) -/
theorem shape.x
    (e_x e_x' h_y h_y' h_z h_z' mu norm_1 r_x r_x' r_x'' r_y r_y' r_y'' r_z r_z' r_z'' : Number)
    -- only the planet pulls, and it pulls as a point would
    (gravity_x : r_x'' = -mu * r_x * norm_1⁻¹^3)
    -- only the planet pulls, and it pulls as a point would
    (gravity_y : r_y'' = -mu * r_y * norm_1⁻¹^3)
    -- only the planet pulls, and it pulls as a point would
    (gravity_z : r_z'' = -mu * r_z * norm_1⁻¹^3)
    (momentum_y : h_y = r_z * r_x' - r_x * r_z')
    -- the rate of change of momentum.y, worked out by YKN
    (momentum_y_rate : r_x * r_z'' - r_x'' * r_z + h_y' = 0)
    (momentum_z : h_z = r_x * r_y' - r_y * r_x')
    -- the rate of change of momentum.z, worked out by YKN
    (momentum_z_rate : -r_x * r_y'' + r_x'' * r_y + h_z' = 0)
    (eccentricity_x : e_x = (r_y' * h_z - r_z' * h_y) * mu⁻¹ - r_x * norm_1⁻¹)
    -- the rate of change of eccentricity.x, worked out by YKN
    (eccentricity_x_rate : e_x * mu * r_x * r_x' + e_x * mu * r_y * r_y' + e_x * mu * r_z * r_z' + e_x' * mu * norm_1^2 + h_y * norm_1^2 * r_z'' + h_y * r_x * r_x' * r_z' + h_y * r_y * r_y' * r_z' + h_y * r_z * r_z'^2 + h_y' * norm_1^2 * r_z' - h_z * norm_1^2 * r_y'' - h_z * r_x * r_x' * r_y' - h_z * r_y * r_y'^2 - h_z * r_y' * r_z * r_z' - h_z' * norm_1^2 * r_y' + mu * norm_1 * r_x' = 0)
    -- norm(r)^2 = r.x^2 + r.y^2 + r.z^2
    (fact_10 : norm_1^2 - r_x^2 - r_y^2 - r_z^2 = 0)
    -- a formula divides by it
    (nonzero_1 : norm_1 ≠ 0)
    -- a formula divides by it
    (nonzero_2 : mu ≠ 0)
    : e_x' = 0 := by
  have zero_1 : (norm_1^3 * r_x'' + mu * r_x : Number) = 0 := by clear gravity_y gravity_z momentum_y momentum_y_rate momentum_z momentum_z_rate eccentricity_x eccentricity_x_rate fact_10; grind
  have zero_2 : (norm_1^3 * r_y'' + mu * r_y : Number) = 0 := by clear gravity_x gravity_z momentum_y momentum_y_rate momentum_z momentum_z_rate eccentricity_x eccentricity_x_rate fact_10 zero_1; grind
  have zero_3 : (norm_1^3 * r_z'' + mu * r_z : Number) = 0 := by clear gravity_x gravity_y momentum_y momentum_y_rate momentum_z momentum_z_rate eccentricity_x eccentricity_x_rate fact_10 zero_1 zero_2; grind
  have zero_4 : (r_x * r_z' - r_x' * r_z + h_y : Number) = 0 := by clear gravity_x gravity_y gravity_z momentum_y_rate momentum_z momentum_z_rate eccentricity_x eccentricity_x_rate fact_10 zero_1 zero_2 zero_3; grind
  have zero_5 := momentum_y_rate
  have zero_6 : (-r_x * r_y' + r_x' * r_y + h_z : Number) = 0 := by clear gravity_x gravity_y gravity_z momentum_y momentum_y_rate momentum_z_rate eccentricity_x eccentricity_x_rate fact_10 zero_1 zero_2 zero_3 zero_4 zero_5; grind
  have zero_7 := momentum_z_rate
  have zero_8 : (e_x * mu * norm_1 + h_y * norm_1 * r_z' - h_z * norm_1 * r_y' + mu * r_x : Number) = 0 := by clear gravity_x gravity_y gravity_z momentum_y momentum_y_rate momentum_z momentum_z_rate eccentricity_x_rate fact_10 zero_1 zero_2 zero_3 zero_4 zero_5 zero_6 zero_7; grind
  have zero_9 := eccentricity_x_rate
  have zero_10 := fact_10
  have product : ((norm_1) * ((norm_1) * ((norm_1) * ((mu) * ((e_x'))))) : Number) = 0 := by
    have identity : ((norm_1) * ((norm_1) * ((norm_1) * ((mu) * ((e_x'))))) : Number) = (-r_y * r_y' - r_z * r_z') * (norm_1^3 * r_x'' + mu * r_x) + (2 * r_x * r_y' - r_x' * r_y) * (norm_1^3 * r_y'' + mu * r_y) + (2 * r_x * r_z' - r_x' * r_z) * (norm_1^3 * r_z'' + mu * r_z) + (-norm_1^3 * r_z'') * (r_x * r_z' - r_x' * r_z + h_y) + (-norm_1^3 * r_z') * (r_x * r_z'' - r_x'' * r_z + h_y') + (norm_1^3 * r_y'') * (-r_x * r_y' + r_x' * r_y + h_z) + (norm_1^3 * r_y') * (-r_x * r_y'' + r_x'' * r_y + h_z') + (-r_x * r_x' - r_y * r_y' - r_z * r_z') * (e_x * mu * norm_1 + h_y * norm_1 * r_z' - h_z * norm_1 * r_y' + mu * r_x) + (norm_1) * (e_x * mu * r_x * r_x' + e_x * mu * r_y * r_y' + e_x * mu * r_z * r_z' + e_x' * mu * norm_1^2 + h_y * norm_1^2 * r_z'' + h_y * r_x * r_x' * r_z' + h_y * r_y * r_y' * r_z' + h_y * r_z * r_z'^2 + h_y' * norm_1^2 * r_z' - h_z * norm_1^2 * r_y'' - h_z * r_x * r_x' * r_y' - h_z * r_y * r_y'^2 - h_z * r_y' * r_z * r_z' - h_z' * norm_1^2 * r_y' + mu * norm_1 * r_x') + (-mu * r_x') * (norm_1^2 - r_x^2 - r_y^2 - r_z^2) := by clear gravity_x gravity_y gravity_z momentum_y momentum_y_rate momentum_z momentum_z_rate eccentricity_x eccentricity_x_rate fact_10 zero_1 zero_2 zero_3 zero_4 zero_5 zero_6 zero_7 zero_8 zero_9 zero_10; grind
    rw [identity, zero_9, zero_8, zero_7, zero_5, zero_10, zero_6, zero_4, zero_1, zero_2, zero_3]
    clear gravity_x gravity_y gravity_z momentum_y momentum_y_rate momentum_z momentum_z_rate eccentricity_x eccentricity_x_rate fact_10 zero_1 zero_2 zero_3 zero_4 zero_5 zero_6 zero_7 zero_8 zero_9 zero_10; grind
  have done : (e_x' : Number) = 0 := cancel (cancel (cancel (cancel (product) nonzero_1) nonzero_1) nonzero_1) nonzero_2
  clear product gravity_x gravity_y gravity_z momentum_y momentum_y_rate momentum_z momentum_z_rate eccentricity_x eccentricity_x_rate fact_10 zero_1 zero_2 zero_3 zero_4 zero_5 zero_6 zero_7 zero_8 zero_9 zero_10
  have apart : (e_x' : Number) = (e_x') * (1) + 0 := by clear done nonzero_1 nonzero_2; grind
  exact same apart done

/-- the orbit keeps its shape and its nearest point (y component) -/
theorem shape.y
    (e_y e_y' h_x h_x' h_z h_z' mu norm_1 r_x r_x' r_x'' r_y r_y' r_y'' r_z r_z' r_z'' : Number)
    -- only the planet pulls, and it pulls as a point would
    (gravity_x : r_x'' = -mu * r_x * norm_1⁻¹^3)
    -- only the planet pulls, and it pulls as a point would
    (gravity_y : r_y'' = -mu * r_y * norm_1⁻¹^3)
    -- only the planet pulls, and it pulls as a point would
    (gravity_z : r_z'' = -mu * r_z * norm_1⁻¹^3)
    (momentum_x : h_x = r_y * r_z' - r_z * r_y')
    -- the rate of change of momentum.x, worked out by YKN
    (momentum_x_rate : -r_y * r_z'' + r_y'' * r_z + h_x' = 0)
    (momentum_z : h_z = r_x * r_y' - r_y * r_x')
    -- the rate of change of momentum.z, worked out by YKN
    (momentum_z_rate : -r_x * r_y'' + r_x'' * r_y + h_z' = 0)
    (eccentricity_y : e_y = (r_z' * h_x - r_x' * h_z) * mu⁻¹ - r_y * norm_1⁻¹)
    -- the rate of change of eccentricity.y, worked out by YKN
    (eccentricity_y_rate : e_y * mu * r_x * r_x' + e_y * mu * r_y * r_y' + e_y * mu * r_z * r_z' + e_y' * mu * norm_1^2 - h_x * norm_1^2 * r_z'' - h_x * r_x * r_x' * r_z' - h_x * r_y * r_y' * r_z' - h_x * r_z * r_z'^2 - h_x' * norm_1^2 * r_z' + h_z * norm_1^2 * r_x'' + h_z * r_x * r_x'^2 + h_z * r_x' * r_y * r_y' + h_z * r_x' * r_z * r_z' + h_z' * norm_1^2 * r_x' + mu * norm_1 * r_y' = 0)
    -- norm(r)^2 = r.x^2 + r.y^2 + r.z^2
    (fact_10 : norm_1^2 - r_x^2 - r_y^2 - r_z^2 = 0)
    -- a formula divides by it
    (nonzero_1 : norm_1 ≠ 0)
    -- a formula divides by it
    (nonzero_2 : mu ≠ 0)
    : e_y' = 0 := by
  have zero_1 : (norm_1^3 * r_x'' + mu * r_x : Number) = 0 := by clear gravity_y gravity_z momentum_x momentum_x_rate momentum_z momentum_z_rate eccentricity_y eccentricity_y_rate fact_10; grind
  have zero_2 : (norm_1^3 * r_y'' + mu * r_y : Number) = 0 := by clear gravity_x gravity_z momentum_x momentum_x_rate momentum_z momentum_z_rate eccentricity_y eccentricity_y_rate fact_10 zero_1; grind
  have zero_3 : (norm_1^3 * r_z'' + mu * r_z : Number) = 0 := by clear gravity_x gravity_y momentum_x momentum_x_rate momentum_z momentum_z_rate eccentricity_y eccentricity_y_rate fact_10 zero_1 zero_2; grind
  have zero_4 : (-r_y * r_z' + r_y' * r_z + h_x : Number) = 0 := by clear gravity_x gravity_y gravity_z momentum_x_rate momentum_z momentum_z_rate eccentricity_y eccentricity_y_rate fact_10 zero_1 zero_2 zero_3; grind
  have zero_5 := momentum_x_rate
  have zero_6 : (-r_x * r_y' + r_x' * r_y + h_z : Number) = 0 := by clear gravity_x gravity_y gravity_z momentum_x momentum_x_rate momentum_z_rate eccentricity_y eccentricity_y_rate fact_10 zero_1 zero_2 zero_3 zero_4 zero_5; grind
  have zero_7 := momentum_z_rate
  have zero_8 : (e_y * mu * norm_1 - h_x * norm_1 * r_z' + h_z * norm_1 * r_x' + mu * r_y : Number) = 0 := by clear gravity_x gravity_y gravity_z momentum_x momentum_x_rate momentum_z momentum_z_rate eccentricity_y_rate fact_10 zero_1 zero_2 zero_3 zero_4 zero_5 zero_6 zero_7; grind
  have zero_9 := eccentricity_y_rate
  have zero_10 := fact_10
  have product : ((norm_1) * ((norm_1) * ((norm_1) * ((mu) * ((e_y'))))) : Number) = 0 := by
    have identity : ((norm_1) * ((norm_1) * ((norm_1) * ((mu) * ((e_y'))))) : Number) = (-r_x * r_y' + 2 * r_x' * r_y) * (norm_1^3 * r_x'' + mu * r_x) + (-r_x * r_x' - r_z * r_z') * (norm_1^3 * r_y'' + mu * r_y) + (2 * r_y * r_z' - r_y' * r_z) * (norm_1^3 * r_z'' + mu * r_z) + (norm_1^3 * r_z'') * (-r_y * r_z' + r_y' * r_z + h_x) + (norm_1^3 * r_z') * (-r_y * r_z'' + r_y'' * r_z + h_x') + (-norm_1^3 * r_x'') * (-r_x * r_y' + r_x' * r_y + h_z) + (-norm_1^3 * r_x') * (-r_x * r_y'' + r_x'' * r_y + h_z') + (-r_x * r_x' - r_y * r_y' - r_z * r_z') * (e_y * mu * norm_1 - h_x * norm_1 * r_z' + h_z * norm_1 * r_x' + mu * r_y) + (norm_1) * (e_y * mu * r_x * r_x' + e_y * mu * r_y * r_y' + e_y * mu * r_z * r_z' + e_y' * mu * norm_1^2 - h_x * norm_1^2 * r_z'' - h_x * r_x * r_x' * r_z' - h_x * r_y * r_y' * r_z' - h_x * r_z * r_z'^2 - h_x' * norm_1^2 * r_z' + h_z * norm_1^2 * r_x'' + h_z * r_x * r_x'^2 + h_z * r_x' * r_y * r_y' + h_z * r_x' * r_z * r_z' + h_z' * norm_1^2 * r_x' + mu * norm_1 * r_y') + (-mu * r_y') * (norm_1^2 - r_x^2 - r_y^2 - r_z^2) := by clear gravity_x gravity_y gravity_z momentum_x momentum_x_rate momentum_z momentum_z_rate eccentricity_y eccentricity_y_rate fact_10 zero_1 zero_2 zero_3 zero_4 zero_5 zero_6 zero_7 zero_8 zero_9 zero_10; grind
    rw [identity, zero_9, zero_8, zero_5, zero_7, zero_10, zero_4, zero_6, zero_1, zero_2, zero_3]
    clear gravity_x gravity_y gravity_z momentum_x momentum_x_rate momentum_z momentum_z_rate eccentricity_y eccentricity_y_rate fact_10 zero_1 zero_2 zero_3 zero_4 zero_5 zero_6 zero_7 zero_8 zero_9 zero_10; grind
  have done : (e_y' : Number) = 0 := cancel (cancel (cancel (cancel (product) nonzero_1) nonzero_1) nonzero_1) nonzero_2
  clear product gravity_x gravity_y gravity_z momentum_x momentum_x_rate momentum_z momentum_z_rate eccentricity_y eccentricity_y_rate fact_10 zero_1 zero_2 zero_3 zero_4 zero_5 zero_6 zero_7 zero_8 zero_9 zero_10
  have apart : (e_y' : Number) = (e_y') * (1) + 0 := by clear done nonzero_1 nonzero_2; grind
  exact same apart done

/-- the orbit keeps its shape and its nearest point (z component) -/
theorem shape.z
    (e_z e_z' h_x h_x' h_y h_y' mu norm_1 r_x r_x' r_x'' r_y r_y' r_y'' r_z r_z' r_z'' : Number)
    -- only the planet pulls, and it pulls as a point would
    (gravity_x : r_x'' = -mu * r_x * norm_1⁻¹^3)
    -- only the planet pulls, and it pulls as a point would
    (gravity_y : r_y'' = -mu * r_y * norm_1⁻¹^3)
    -- only the planet pulls, and it pulls as a point would
    (gravity_z : r_z'' = -mu * r_z * norm_1⁻¹^3)
    (momentum_x : h_x = r_y * r_z' - r_z * r_y')
    -- the rate of change of momentum.x, worked out by YKN
    (momentum_x_rate : -r_y * r_z'' + r_y'' * r_z + h_x' = 0)
    (momentum_y : h_y = r_z * r_x' - r_x * r_z')
    -- the rate of change of momentum.y, worked out by YKN
    (momentum_y_rate : r_x * r_z'' - r_x'' * r_z + h_y' = 0)
    (eccentricity_z : e_z = (r_x' * h_y - r_y' * h_x) * mu⁻¹ - r_z * norm_1⁻¹)
    -- the rate of change of eccentricity.z, worked out by YKN
    (eccentricity_z_rate : e_z * mu * r_x * r_x' + e_z * mu * r_y * r_y' + e_z * mu * r_z * r_z' + e_z' * mu * norm_1^2 + h_x * norm_1^2 * r_y'' + h_x * r_x * r_x' * r_y' + h_x * r_y * r_y'^2 + h_x * r_y' * r_z * r_z' + h_x' * norm_1^2 * r_y' - h_y * norm_1^2 * r_x'' - h_y * r_x * r_x'^2 - h_y * r_x' * r_y * r_y' - h_y * r_x' * r_z * r_z' - h_y' * norm_1^2 * r_x' + mu * norm_1 * r_z' = 0)
    -- norm(r)^2 = r.x^2 + r.y^2 + r.z^2
    (fact_10 : norm_1^2 - r_x^2 - r_y^2 - r_z^2 = 0)
    -- a formula divides by it
    (nonzero_1 : norm_1 ≠ 0)
    -- a formula divides by it
    (nonzero_2 : mu ≠ 0)
    : e_z' = 0 := by
  have zero_1 : (norm_1^3 * r_x'' + mu * r_x : Number) = 0 := by clear gravity_y gravity_z momentum_x momentum_x_rate momentum_y momentum_y_rate eccentricity_z eccentricity_z_rate fact_10; grind
  have zero_2 : (norm_1^3 * r_y'' + mu * r_y : Number) = 0 := by clear gravity_x gravity_z momentum_x momentum_x_rate momentum_y momentum_y_rate eccentricity_z eccentricity_z_rate fact_10 zero_1; grind
  have zero_3 : (norm_1^3 * r_z'' + mu * r_z : Number) = 0 := by clear gravity_x gravity_y momentum_x momentum_x_rate momentum_y momentum_y_rate eccentricity_z eccentricity_z_rate fact_10 zero_1 zero_2; grind
  have zero_4 : (-r_y * r_z' + r_y' * r_z + h_x : Number) = 0 := by clear gravity_x gravity_y gravity_z momentum_x_rate momentum_y momentum_y_rate eccentricity_z eccentricity_z_rate fact_10 zero_1 zero_2 zero_3; grind
  have zero_5 := momentum_x_rate
  have zero_6 : (r_x * r_z' - r_x' * r_z + h_y : Number) = 0 := by clear gravity_x gravity_y gravity_z momentum_x momentum_x_rate momentum_y_rate eccentricity_z eccentricity_z_rate fact_10 zero_1 zero_2 zero_3 zero_4 zero_5; grind
  have zero_7 := momentum_y_rate
  have zero_8 : (e_z * mu * norm_1 + h_x * norm_1 * r_y' - h_y * norm_1 * r_x' + mu * r_z : Number) = 0 := by clear gravity_x gravity_y gravity_z momentum_x momentum_x_rate momentum_y momentum_y_rate eccentricity_z_rate fact_10 zero_1 zero_2 zero_3 zero_4 zero_5 zero_6 zero_7; grind
  have zero_9 := eccentricity_z_rate
  have zero_10 := fact_10
  have product : ((norm_1) * ((norm_1) * ((norm_1) * ((mu) * ((e_z'))))) : Number) = 0 := by
    have identity : ((norm_1) * ((norm_1) * ((norm_1) * ((mu) * ((e_z'))))) : Number) = (-r_x * r_z' + 2 * r_x' * r_z) * (norm_1^3 * r_x'' + mu * r_x) + (-r_y * r_z' + 2 * r_y' * r_z) * (norm_1^3 * r_y'' + mu * r_y) + (-r_x * r_x' - r_y * r_y') * (norm_1^3 * r_z'' + mu * r_z) + (-norm_1^3 * r_y'') * (-r_y * r_z' + r_y' * r_z + h_x) + (-norm_1^3 * r_y') * (-r_y * r_z'' + r_y'' * r_z + h_x') + (norm_1^3 * r_x'') * (r_x * r_z' - r_x' * r_z + h_y) + (norm_1^3 * r_x') * (r_x * r_z'' - r_x'' * r_z + h_y') + (-r_x * r_x' - r_y * r_y' - r_z * r_z') * (e_z * mu * norm_1 + h_x * norm_1 * r_y' - h_y * norm_1 * r_x' + mu * r_z) + (norm_1) * (e_z * mu * r_x * r_x' + e_z * mu * r_y * r_y' + e_z * mu * r_z * r_z' + e_z' * mu * norm_1^2 + h_x * norm_1^2 * r_y'' + h_x * r_x * r_x' * r_y' + h_x * r_y * r_y'^2 + h_x * r_y' * r_z * r_z' + h_x' * norm_1^2 * r_y' - h_y * norm_1^2 * r_x'' - h_y * r_x * r_x'^2 - h_y * r_x' * r_y * r_y' - h_y * r_x' * r_z * r_z' - h_y' * norm_1^2 * r_x' + mu * norm_1 * r_z') + (-mu * r_z') * (norm_1^2 - r_x^2 - r_y^2 - r_z^2) := by clear gravity_x gravity_y gravity_z momentum_x momentum_x_rate momentum_y momentum_y_rate eccentricity_z eccentricity_z_rate fact_10 zero_1 zero_2 zero_3 zero_4 zero_5 zero_6 zero_7 zero_8 zero_9 zero_10; grind
    rw [identity, zero_9, zero_8, zero_5, zero_7, zero_10, zero_4, zero_6, zero_1, zero_2, zero_3]
    clear gravity_x gravity_y gravity_z momentum_x momentum_x_rate momentum_y momentum_y_rate eccentricity_z eccentricity_z_rate fact_10 zero_1 zero_2 zero_3 zero_4 zero_5 zero_6 zero_7 zero_8 zero_9 zero_10; grind
  have done : (e_z' : Number) = 0 := cancel (cancel (cancel (cancel (product) nonzero_1) nonzero_1) nonzero_1) nonzero_2
  clear product gravity_x gravity_y gravity_z momentum_x momentum_x_rate momentum_y momentum_y_rate eccentricity_z eccentricity_z_rate fact_10 zero_1 zero_2 zero_3 zero_4 zero_5 zero_6 zero_7 zero_8 zero_9 zero_10
  have apart : (e_z' : Number) = (e_z') * (1) + 0 := by clear done nonzero_1 nonzero_2; grind
  exact same apart done

/-- the distance follows the equation of an ellipse -/
theorem conic
    (e_x e_y e_z h_x h_y h_z mu norm_1 r_x r_x' r_y r_y' r_z r_z' : Number)
    (momentum_x : h_x = r_y * r_z' - r_z * r_y')
    (momentum_y : h_y = r_z * r_x' - r_x * r_z')
    (momentum_z : h_z = r_x * r_y' - r_y * r_x')
    (eccentricity_x : e_x = (r_y' * h_z - r_z' * h_y) * mu⁻¹ - r_x * norm_1⁻¹)
    (eccentricity_y : e_y = (r_z' * h_x - r_x' * h_z) * mu⁻¹ - r_y * norm_1⁻¹)
    (eccentricity_z : e_z = (r_x' * h_y - r_y' * h_x) * mu⁻¹ - r_z * norm_1⁻¹)
    -- norm(r)^2 = r.x^2 + r.y^2 + r.z^2
    (fact_7 : norm_1^2 - r_x^2 - r_y^2 - r_z^2 = 0)
    -- a formula divides by it
    (nonzero_1 : mu ≠ 0)
    -- a formula divides by it
    (nonzero_2 : norm_1 ≠ 0)
    : norm_1 + e_x * r_x + e_y * r_y + e_z * r_z = (h_x^2 + h_y^2 + h_z^2) * mu⁻¹ := by
  have zero_1 : (-r_y * r_z' + r_y' * r_z + h_x : Number) = 0 := by clear momentum_y momentum_z eccentricity_x eccentricity_y eccentricity_z fact_7; grind
  have zero_2 : (r_x * r_z' - r_x' * r_z + h_y : Number) = 0 := by clear momentum_x momentum_z eccentricity_x eccentricity_y eccentricity_z fact_7 zero_1; grind
  have zero_3 : (-r_x * r_y' + r_x' * r_y + h_z : Number) = 0 := by clear momentum_x momentum_y eccentricity_x eccentricity_y eccentricity_z fact_7 zero_1 zero_2; grind
  have zero_4 : (e_x * mu * norm_1 + h_y * norm_1 * r_z' - h_z * norm_1 * r_y' + mu * r_x : Number) = 0 := by clear momentum_x momentum_y momentum_z eccentricity_y eccentricity_z fact_7 zero_1 zero_2 zero_3; grind
  have zero_5 : (e_y * mu * norm_1 - h_x * norm_1 * r_z' + h_z * norm_1 * r_x' + mu * r_y : Number) = 0 := by clear momentum_x momentum_y momentum_z eccentricity_x eccentricity_z fact_7 zero_1 zero_2 zero_3 zero_4; grind
  have zero_6 : (e_z * mu * norm_1 + h_x * norm_1 * r_y' - h_y * norm_1 * r_x' + mu * r_z : Number) = 0 := by clear momentum_x momentum_y momentum_z eccentricity_x eccentricity_y fact_7 zero_1 zero_2 zero_3 zero_4 zero_5; grind
  have zero_7 := fact_7
  have product : ((norm_1) * ((e_x * mu * r_x + e_y * mu * r_y + e_z * mu * r_z - h_x^2 - h_y^2 - h_z^2 + mu * norm_1)) : Number) = 0 := by
    have identity : ((norm_1) * ((e_x * mu * r_x + e_y * mu * r_y + e_z * mu * r_z - h_x^2 - h_y^2 - h_z^2 + mu * norm_1)) : Number) = (-h_x * norm_1) * (-r_y * r_z' + r_y' * r_z + h_x) + (-h_y * norm_1) * (r_x * r_z' - r_x' * r_z + h_y) + (-h_z * norm_1) * (-r_x * r_y' + r_x' * r_y + h_z) + (r_x) * (e_x * mu * norm_1 + h_y * norm_1 * r_z' - h_z * norm_1 * r_y' + mu * r_x) + (r_y) * (e_y * mu * norm_1 - h_x * norm_1 * r_z' + h_z * norm_1 * r_x' + mu * r_y) + (r_z) * (e_z * mu * norm_1 + h_x * norm_1 * r_y' - h_y * norm_1 * r_x' + mu * r_z) + (mu) * (norm_1^2 - r_x^2 - r_y^2 - r_z^2) := by clear momentum_x momentum_y momentum_z eccentricity_x eccentricity_y eccentricity_z fact_7 zero_1 zero_2 zero_3 zero_4 zero_5 zero_6 zero_7; grind
    rw [identity, zero_4, zero_5, zero_6, zero_7, zero_1, zero_3, zero_2]
    clear momentum_x momentum_y momentum_z eccentricity_x eccentricity_y eccentricity_z fact_7 zero_1 zero_2 zero_3 zero_4 zero_5 zero_6 zero_7; grind
  have done : (e_x * mu * r_x + e_y * mu * r_y + e_z * mu * r_z - h_x^2 - h_y^2 - h_z^2 + mu * norm_1 : Number) = 0 := cancel (product) nonzero_2
  clear product momentum_x momentum_y momentum_z eccentricity_x eccentricity_y eccentricity_z fact_7 zero_1 zero_2 zero_3 zero_4 zero_5 zero_6 zero_7
  have apart : ((norm_1 + e_x * r_x + e_y * r_y + e_z * r_z) : Number) = (e_x * mu * r_x + e_y * mu * r_y + e_z * mu * r_z - h_x^2 - h_y^2 - h_z^2 + mu * norm_1) * (mu⁻¹) + (h_x^2 + h_y^2 + h_z^2) * mu⁻¹ := by clear done nonzero_2; grind
  exact same apart done

/-- the angular momentum about the axis of the planet stays constant -/
theorem about_the_axis
    (h_z' mu norm_1 r_x r_x'' r_y r_y'' : Number)
    -- only the planet pulls, and it pulls as a point would
    (gravity_x : r_x'' = -mu * r_x * norm_1⁻¹^3)
    -- only the planet pulls, and it pulls as a point would
    (gravity_y : r_y'' = -mu * r_y * norm_1⁻¹^3)
    -- the rate of change of momentum.z, worked out by YKN
    (momentum_z_rate : -r_x * r_y'' + r_x'' * r_y + h_z' = 0)
    -- a formula divides by it
    (nonzero_1 : norm_1 ≠ 0)
    : h_z' = 0 := by
  have zero_1 : (norm_1^3 * r_x'' + mu * r_x : Number) = 0 := by clear gravity_y momentum_z_rate; grind
  have zero_2 : (norm_1^3 * r_y'' + mu * r_y : Number) = 0 := by clear gravity_x momentum_z_rate zero_1; grind
  have zero_3 := momentum_z_rate
  have product : ((norm_1) * ((norm_1) * ((norm_1) * ((h_z')))) : Number) = 0 := by
    have identity : ((norm_1) * ((norm_1) * ((norm_1) * ((h_z')))) : Number) = (-r_y) * (norm_1^3 * r_x'' + mu * r_x) + (r_x) * (norm_1^3 * r_y'' + mu * r_y) + (norm_1^3) * (-r_x * r_y'' + r_x'' * r_y + h_z') := by clear gravity_x gravity_y momentum_z_rate zero_1 zero_2 zero_3; grind
    rw [identity, zero_3, zero_1, zero_2]
    clear gravity_x gravity_y momentum_z_rate zero_1 zero_2 zero_3; grind
  have done : (h_z' : Number) = 0 := cancel (cancel (cancel (product) nonzero_1) nonzero_1) nonzero_1
  clear product gravity_x gravity_y momentum_z_rate zero_1 zero_2 zero_3
  have apart : (h_z' : Number) = (h_z') * (1) + 0 := by clear done nonzero_1; grind
  exact same apart done

end satellite

/-! ## A solitary wave in shallow water -/

namespace solitary_wave

/-- no water is lost -/
theorem water
    (u u' u_x u_xxx : Number)
    -- the waves are long and low, and run in one direction
    (motion : u' = -6 * u * u_x - u_xxx)
    : u' + (6 * u * u_x + u_xxx) = 0 := by
  have zero_1 : (6 * u * u_x + u' + u_xxx : Number) = 0 := by grind
  have product : ((6 * u * u_x + u' + u_xxx) : Number) = 0 := by
    have identity : ((6 * u * u_x + u' + u_xxx) : Number) = (1) * (6 * u * u_x + u' + u_xxx) := by clear motion zero_1; grind
    rw [identity, zero_1]
    clear motion zero_1; grind
  have done : (6 * u * u_x + u' + u_xxx : Number) = 0 := product
  clear product motion zero_1
  have apart : ((u' + (6 * u * u_x + u_xxx)) : Number) = (6 * u * u_x + u' + u_xxx) * (1) + 0 := by clear done; grind
  exact same apart done

/-- the momentum of the wave stays constant -/
theorem momentum
    (u u' u_x u_xxx : Number)
    -- the waves are long and low, and run in one direction
    (motion : u' = -6 * u * u_x - u_xxx)
    : u * u' + (6 * u^2 * u_x + u * u_xxx) = 0 := by
  have zero_1 : (6 * u * u_x + u' + u_xxx : Number) = 0 := by grind
  have product : ((6 * u^2 * u_x + u * u' + u * u_xxx) : Number) = 0 := by
    have identity : ((6 * u^2 * u_x + u * u' + u * u_xxx) : Number) = (u) * (6 * u * u_x + u' + u_xxx) := by clear motion zero_1; grind
    rw [identity, zero_1]
    clear motion zero_1; grind
  have done : (6 * u^2 * u_x + u * u' + u * u_xxx : Number) = 0 := product
  clear product motion zero_1
  have apart : ((u * u' + (6 * u^2 * u_x + u * u_xxx)) : Number) = (6 * u^2 * u_x + u * u' + u * u_xxx) * (1) + 0 := by clear done; grind
  exact same apart done

/-- so does its energy -/
theorem energy
    (u u' u_x u_x' u_xx u_xxx u_xxxx : Number)
    -- the waves are long and low, and run in one direction
    (motion : u' = -6 * u * u_x - u_xxx)
    -- how motion changes along x, worked out by YKN
    (motion_along_x : 6 * u * u_xx + 6 * u_x^2 + u_x' + u_xxxx = 0)
    : (3 * u^2 * u' - u_x * u_x') + (18 * u^3 * u_x + 3 * u^2 * u_xxx - 6 * u * u_x * u_xx - 6 * u_x^3 - u_x * u_xxxx) = 0 := by
  have zero_1 : (6 * u * u_x + u' + u_xxx : Number) = 0 := by clear motion_along_x; grind
  have zero_2 := motion_along_x
  have product : ((18 * u^3 * u_x + 3 * u^2 * u' + 3 * u^2 * u_xxx - 6 * u * u_x * u_xx - 6 * u_x^3 - u_x * u_x' - u_x * u_xxxx) : Number) = 0 := by
    have identity : ((18 * u^3 * u_x + 3 * u^2 * u' + 3 * u^2 * u_xxx - 6 * u * u_x * u_xx - 6 * u_x^3 - u_x * u_x' - u_x * u_xxxx) : Number) = (3 * u^2) * (6 * u * u_x + u' + u_xxx) + (-u_x) * (6 * u * u_xx + 6 * u_x^2 + u_x' + u_xxxx) := by clear motion motion_along_x zero_1 zero_2; grind
    rw [identity, zero_2, zero_1]
    clear motion motion_along_x zero_1 zero_2; grind
  have done : (18 * u^3 * u_x + 3 * u^2 * u' + 3 * u^2 * u_xxx - 6 * u * u_x * u_xx - 6 * u_x^3 - u_x * u_x' - u_x * u_xxxx : Number) = 0 := product
  clear product motion motion_along_x zero_1 zero_2
  have apart : (((3 * u^2 * u' - u_x * u_x') + (18 * u^3 * u_x + 3 * u^2 * u_xxx - 6 * u * u_x * u_xx - 6 * u_x^3 - u_x * u_xxxx)) : Number) = (18 * u^3 * u_x + 3 * u^2 * u' + 3 * u^2 * u_xxx - 6 * u * u_x * u_xx - 6 * u_x^3 - u_x * u_x' - u_x * u_xxxx) * (1) + 0 := by clear done; grind
  exact same apart done

/-- a wave of this shape solves the equation, and a higher one runs faster -/
theorem solitary
    (exp_1 k s s' s_x s_xx s_xxx : Number)
    (shape : s = 8 * k^2 * exp_1 * (1 + exp_1)⁻¹^2)
    -- the rate of change of shape, worked out by YKN
    (shape_rate : -16 * exp_1^2 * k^3 * s + 64 * exp_1 * k^5 - 16 * exp_1 * k^3 * s + exp_1^2 * s' + 2 * exp_1 * s' + s' = 0)
    -- how shape changes along x, worked out by YKN
    (shape_along_x : 4 * exp_1^2 * k * s - 16 * exp_1 * k^3 + exp_1^2 * s_x + 4 * exp_1 * k * s + 2 * exp_1 * s_x + s_x = 0)
    -- how shape changes along x and along x, worked out by YKN
    (shape_along_xx : 16 * exp_1^2 * k^2 * s - 32 * exp_1 * k^4 + 8 * exp_1^2 * k * s_x + 8 * exp_1 * k^2 * s + exp_1^2 * s_xx + 8 * exp_1 * k * s_x + 2 * exp_1 * s_xx + s_xx = 0)
    -- how shape changes along x and along x and along x, worked out by YKN
    (shape_along_xxx : 64 * exp_1^2 * k^3 * s - 64 * exp_1 * k^5 + 48 * exp_1^2 * k^2 * s_x + 16 * exp_1 * k^3 * s + 12 * exp_1^2 * k * s_xx + 24 * exp_1 * k^2 * s_x + exp_1^2 * s_xxx + 12 * exp_1 * k * s_xx + 2 * exp_1 * s_xxx + s_xxx = 0)
    -- a formula divides by it
    (nonzero_1 : exp_1^2 + 2 * exp_1 + 1 ≠ 0)
    -- because exp(-8*k^3*t + 2*k*x) > 0
    (nonzero_2 : exp_1 + 1 ≠ 0)
    : s' = -6 * s * s_x - s_xxx := by
  have zero_1 : (exp_1^2 * s - 8 * exp_1 * k^2 + 2 * exp_1 * s + s : Number) = 0 := by clear shape_rate shape_along_x shape_along_xx shape_along_xxx; grind
  have zero_2 := shape_rate
  have zero_3 := shape_along_x
  have zero_4 := shape_along_xx
  have zero_5 := shape_along_xxx
  have product : ((exp_1 + 1) * ((exp_1 + 1) * ((exp_1 + 1) * ((exp_1 + 1) * ((6 * s * s_x + s' + s_xxx))))) : Number) = 0 := by
    have identity : ((exp_1 + 1) * ((exp_1 + 1) * ((exp_1 + 1) * ((exp_1 + 1) * ((6 * s * s_x + s' + s_xxx))))) : Number) = (-48 * exp_1^2 * k^3 + 6 * exp_1^2 * s_x + 12 * exp_1 * s_x + 6 * s_x) * (exp_1^2 * s - 8 * exp_1 * k^2 + 2 * exp_1 * s + s) + (exp_1^2 + 2 * exp_1 + 1) * (-16 * exp_1^2 * k^3 * s + 64 * exp_1 * k^5 - 16 * exp_1 * k^3 * s + exp_1^2 * s' + 2 * exp_1 * s' + s') + (48 * exp_1^2 * k^2 + 24 * exp_1 * k^2) * (4 * exp_1^2 * k * s - 16 * exp_1 * k^3 + exp_1^2 * s_x + 4 * exp_1 * k * s + 2 * exp_1 * s_x + s_x) + (-12 * exp_1^2 * k - 12 * exp_1 * k) * (16 * exp_1^2 * k^2 * s - 32 * exp_1 * k^4 + 8 * exp_1^2 * k * s_x + 8 * exp_1 * k^2 * s + exp_1^2 * s_xx + 8 * exp_1 * k * s_x + 2 * exp_1 * s_xx + s_xx) + (exp_1^2 + 2 * exp_1 + 1) * (64 * exp_1^2 * k^3 * s - 64 * exp_1 * k^5 + 48 * exp_1^2 * k^2 * s_x + 16 * exp_1 * k^3 * s + 12 * exp_1^2 * k * s_xx + 24 * exp_1 * k^2 * s_x + exp_1^2 * s_xxx + 12 * exp_1 * k * s_xx + 2 * exp_1 * s_xxx + s_xxx) := by clear shape shape_rate shape_along_x shape_along_xx shape_along_xxx zero_1 zero_2 zero_3 zero_4 zero_5; grind
    rw [identity, zero_5, zero_4, zero_2, zero_3, zero_1]
    clear shape shape_rate shape_along_x shape_along_xx shape_along_xxx zero_1 zero_2 zero_3 zero_4 zero_5; grind
  have done : (6 * s * s_x + s' + s_xxx : Number) = 0 := cancel (cancel (cancel (cancel (product) nonzero_2) nonzero_2) nonzero_2) nonzero_2
  clear product shape shape_rate shape_along_x shape_along_xx shape_along_xxx zero_1 zero_2 zero_3 zero_4 zero_5
  have apart : (s' : Number) = (6 * s * s_x + s' + s_xxx) * (1) + (-6 * s * s_x - s_xxx) := by clear done nonzero_1 nonzero_2; grind
  exact same apart done

end solitary_wave

/-! ## A body that spins freely -/

namespace spinning_body

/-- the energy stays the same -/
theorem energy
    (I1 I2 I3 w1 w1' w2 w2' w3 w3' : Number)
    -- no torque acts about the first axis
    (axis_1 : I1 * w1' = (I2 - I3) * w2 * w3)
    -- no torque acts about the second axis
    (axis_2 : I2 * w2' = (I3 - I1) * w3 * w1)
    -- no torque acts about the third axis
    (axis_3 : I3 * w3' = (I1 - I2) * w1 * w2)
    : (2 * I1 * w1 * w1' + 2 * I2 * w2 * w2' + 2 * I3 * w3 * w3') = 0 := by
  have zero_1 : (-I2 * w2 * w3 + I3 * w2 * w3 + I1 * w1' : Number) = 0 := by clear axis_2 axis_3; grind
  have zero_2 : (I1 * w1 * w3 - I3 * w1 * w3 + I2 * w2' : Number) = 0 := by clear axis_1 axis_3 zero_1; grind
  have zero_3 : (-I1 * w1 * w2 + I2 * w1 * w2 + I3 * w3' : Number) = 0 := by clear axis_1 axis_2 zero_1 zero_2; grind
  have product : ((2 * I1 * w1 * w1' + 2 * I2 * w2 * w2' + 2 * I3 * w3 * w3') : Number) = 0 := by
    have identity : ((2 * I1 * w1 * w1' + 2 * I2 * w2 * w2' + 2 * I3 * w3 * w3') : Number) = (2 * w1) * (-I2 * w2 * w3 + I3 * w2 * w3 + I1 * w1') + (2 * w2) * (I1 * w1 * w3 - I3 * w1 * w3 + I2 * w2') + (2 * w3) * (-I1 * w1 * w2 + I2 * w1 * w2 + I3 * w3') := by clear axis_1 axis_2 axis_3 zero_1 zero_2 zero_3; grind
    rw [identity, zero_1, zero_3, zero_2]
    clear axis_1 axis_2 axis_3 zero_1 zero_2 zero_3; grind
  have done : (2 * I1 * w1 * w1' + 2 * I2 * w2 * w2' + 2 * I3 * w3 * w3' : Number) = 0 := product
  clear product axis_1 axis_2 axis_3 zero_1 zero_2 zero_3
  have apart : ((2 * I1 * w1 * w1' + 2 * I2 * w2 * w2' + 2 * I3 * w3 * w3') : Number) = (2 * I1 * w1 * w1' + 2 * I2 * w2 * w2' + 2 * I3 * w3 * w3') * (1) + 0 := by clear done; grind
  exact same apart done

/-- the size of the angular momentum stays the same -/
theorem momentum
    (I1 I2 I3 w1 w1' w2 w2' w3 w3' : Number)
    -- no torque acts about the first axis
    (axis_1 : I1 * w1' = (I2 - I3) * w2 * w3)
    -- no torque acts about the second axis
    (axis_2 : I2 * w2' = (I3 - I1) * w3 * w1)
    -- no torque acts about the third axis
    (axis_3 : I3 * w3' = (I1 - I2) * w1 * w2)
    : (2 * I1^2 * w1 * w1' + 2 * I2^2 * w2 * w2' + 2 * I3^2 * w3 * w3') = 0 := by
  have zero_1 : (-I2 * w2 * w3 + I3 * w2 * w3 + I1 * w1' : Number) = 0 := by clear axis_2 axis_3; grind
  have zero_2 : (I1 * w1 * w3 - I3 * w1 * w3 + I2 * w2' : Number) = 0 := by clear axis_1 axis_3 zero_1; grind
  have zero_3 : (-I1 * w1 * w2 + I2 * w1 * w2 + I3 * w3' : Number) = 0 := by clear axis_1 axis_2 zero_1 zero_2; grind
  have product : ((2 * I1^2 * w1 * w1' + 2 * I2^2 * w2 * w2' + 2 * I3^2 * w3 * w3') : Number) = 0 := by
    have identity : ((2 * I1^2 * w1 * w1' + 2 * I2^2 * w2 * w2' + 2 * I3^2 * w3 * w3') : Number) = (2 * I1 * w1) * (-I2 * w2 * w3 + I3 * w2 * w3 + I1 * w1') + (2 * I2 * w2) * (I1 * w1 * w3 - I3 * w1 * w3 + I2 * w2') + (2 * I3 * w3) * (-I1 * w1 * w2 + I2 * w1 * w2 + I3 * w3') := by clear axis_1 axis_2 axis_3 zero_1 zero_2 zero_3; grind
    rw [identity, zero_1, zero_3, zero_2]
    clear axis_1 axis_2 axis_3 zero_1 zero_2 zero_3; grind
  have done : (2 * I1^2 * w1 * w1' + 2 * I2^2 * w2 * w2' + 2 * I3^2 * w3 * w3' : Number) = 0 := product
  clear product axis_1 axis_2 axis_3 zero_1 zero_2 zero_3
  have apart : ((2 * I1^2 * w1 * w1' + 2 * I2^2 * w2 * w2' + 2 * I3^2 * w3 * w3') : Number) = (2 * I1^2 * w1 * w1' + 2 * I2^2 * w2 * w2' + 2 * I3^2 * w3 * w3') * (1) + 0 := by clear done; grind
  exact same apart done

/-- the size of the wobble stays the same -/
theorem wobble
    (I1 I2 I3 w1 w2 w2' w3 w3' : Number)
    -- no torque acts about the second axis
    (axis_2 : I2 * w2' = (I3 - I1) * w3 * w1)
    -- no torque acts about the third axis
    (axis_3 : I3 * w3' = (I1 - I2) * w1 * w2)
    : (2 * I1 * I2 * w2 * w2' + 2 * I1 * I3 * w3 * w3' - 2 * I2^2 * w2 * w2' - 2 * I3^2 * w3 * w3') = 0 := by
  have zero_1 : (I1 * w1 * w3 - I3 * w1 * w3 + I2 * w2' : Number) = 0 := by clear axis_3; grind
  have zero_2 : (-I1 * w1 * w2 + I2 * w1 * w2 + I3 * w3' : Number) = 0 := by clear axis_2 zero_1; grind
  have product : ((2 * I1 * I2 * w2 * w2' + 2 * I1 * I3 * w3 * w3' - 2 * I2^2 * w2 * w2' - 2 * I3^2 * w3 * w3') : Number) = 0 := by
    have identity : ((2 * I1 * I2 * w2 * w2' + 2 * I1 * I3 * w3 * w3' - 2 * I2^2 * w2 * w2' - 2 * I3^2 * w3 * w3') : Number) = (2 * I1 * w2 - 2 * I2 * w2) * (I1 * w1 * w3 - I3 * w1 * w3 + I2 * w2') + (2 * I1 * w3 - 2 * I3 * w3) * (-I1 * w1 * w2 + I2 * w1 * w2 + I3 * w3') := by clear axis_2 axis_3 zero_1 zero_2; grind
    rw [identity, zero_2, zero_1]
    clear axis_2 axis_3 zero_1 zero_2; grind
  have done : (2 * I1 * I2 * w2 * w2' + 2 * I1 * I3 * w3 * w3' - 2 * I2^2 * w2 * w2' - 2 * I3^2 * w3 * w3' : Number) = 0 := product
  clear product axis_2 axis_3 zero_1 zero_2
  have apart : ((2 * I1 * I2 * w2 * w2' + 2 * I1 * I3 * w3 * w3' - 2 * I2^2 * w2 * w2' - 2 * I3^2 * w3 * w3') : Number) = (2 * I1 * I2 * w2 * w2' + 2 * I1 * I3 * w3 * w3' - 2 * I2^2 * w2 * w2' - 2 * I3^2 * w3 * w3') * (1) + 0 := by clear done; grind
  exact same apart done

end spinning_body

/-! ## Two bodies on circles around their common centre of mass -/

namespace two_bodies

/-- the centre of both circles is the centre of mass -/
theorem balance
    (F1 F2 d1 d2 m1 m2 w : Number)
    -- Newton's third law
    (reaction : F2 = F1)
    -- the first body moves on a circle at an even speed
    (circle_1 : F1 = m1 * d1 * w^2)
    -- the second body moves on a circle at the same angular speed
    (circle_2 : F2 = m2 * d2 * w^2)
    -- because w > 0
    (nonzero_1 : w ≠ 0)
    : m1 * d1 = m2 * d2 := by
  have zero_1 : (-F1 + F2 : Number) = 0 := by clear circle_1 circle_2; grind
  have zero_2 : (-d1 * m1 * w^2 + F1 : Number) = 0 := by clear reaction circle_2 zero_1; grind
  have zero_3 : (-d2 * m2 * w^2 + F2 : Number) = 0 := by clear reaction circle_1 zero_1 zero_2; grind
  have product : ((w) * ((w) * ((d1 * m1 - d2 * m2))) : Number) = 0 := by
    have identity : ((w) * ((w) * ((d1 * m1 - d2 * m2))) : Number) = (-1) * (-F1 + F2) + (-1) * (-d1 * m1 * w^2 + F1) + (1) * (-d2 * m2 * w^2 + F2) := by clear reaction circle_1 circle_2 zero_1 zero_2 zero_3; grind
    rw [identity, zero_2, zero_3, zero_1]
    clear reaction circle_1 circle_2 zero_1 zero_2 zero_3; grind
  have done : (d1 * m1 - d2 * m2 : Number) = 0 := cancel (cancel (product) nonzero_1) nonzero_1
  clear product reaction circle_1 circle_2 zero_1 zero_2 zero_3
  have apart : (m1 * d1 : Number) = (d1 * m1 - d2 * m2) * (1) + m2 * d2 := by clear done nonzero_1; grind
  exact same apart done

/-- Kepler's third law -/
theorem kepler
    (F1 F2 G a d1 d2 m1 m2 w : Number)
    (distance : a = d1 + d2)
    -- Newton's law of gravitation, both bodies taken as points
    (gravity : F1 = G * m1 * m2 * a⁻¹^2)
    -- Newton's third law
    (reaction : F2 = F1)
    -- the first body moves on a circle at an even speed
    (circle_1 : F1 = m1 * d1 * w^2)
    -- the second body moves on a circle at the same angular speed
    (circle_2 : F2 = m2 * d2 * w^2)
    -- a formula divides by it
    (nonzero_1 : a ≠ 0)
    -- because m1 > 0
    (nonzero_2 : m1 ≠ 0)
    -- because m2 > 0
    (nonzero_3 : m2 ≠ 0)
    : w^2 * a^3 = G * (m1 + m2) := by
  have zero_1 : (a - d1 - d2 : Number) = 0 := by clear gravity reaction circle_1 circle_2; grind
  have zero_2 : (F1 * a^2 - G * m1 * m2 : Number) = 0 := by clear distance reaction circle_1 circle_2 zero_1; grind
  have zero_3 : (-F1 + F2 : Number) = 0 := by clear distance gravity circle_1 circle_2 zero_1 zero_2; grind
  have zero_4 : (-d1 * m1 * w^2 + F1 : Number) = 0 := by clear distance gravity reaction circle_2 zero_1 zero_2 zero_3; grind
  have zero_5 : (-d2 * m2 * w^2 + F2 : Number) = 0 := by clear distance gravity reaction circle_1 zero_1 zero_2 zero_3 zero_4; grind
  have product : ((m2) * ((m1) * ((a^3 * w^2 - G * m1 - G * m2))) : Number) = 0 := by
    have identity : ((m2) * ((m1) * ((a^3 * w^2 - G * m1 - G * m2))) : Number) = (a^2 * m1 * m2 * w^2) * (a - d1 - d2) + (m1 + m2) * (F1 * a^2 - G * m1 * m2) + (a^2 * m1) * (-F1 + F2) + (-a^2 * m2) * (-d1 * m1 * w^2 + F1) + (-a^2 * m1) * (-d2 * m2 * w^2 + F2) := by clear distance gravity reaction circle_1 circle_2 zero_1 zero_2 zero_3 zero_4 zero_5; grind
    rw [identity, zero_2, zero_4, zero_5, zero_1, zero_3]
    clear distance gravity reaction circle_1 circle_2 zero_1 zero_2 zero_3 zero_4 zero_5; grind
  have done : (a^3 * w^2 - G * m1 - G * m2 : Number) = 0 := cancel (cancel (product) nonzero_3) nonzero_2
  clear product distance gravity reaction circle_1 circle_2 zero_1 zero_2 zero_3 zero_4 zero_5
  have apart : (w^2 * a^3 : Number) = (a^3 * w^2 - G * m1 - G * m2) * (1) + G * (m1 + m2) := by clear done nonzero_1 nonzero_2 nonzero_3; grind
  exact same apart done

end two_bodies

end Theories
