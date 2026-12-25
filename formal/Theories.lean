/-!
Theorems whose hypotheses are the assumptions of a theory, written by `ykn theory lean`.
Each proof is an identity between polynomials that Lean multiplies out (ADR-0046).
-/

open Lean.Grind

-- the theorems share one field, also those that need less of it
set_option linter.unusedSectionVars false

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
