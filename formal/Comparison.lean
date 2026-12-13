import Recurrence

/- The comparison rule of the bound certificate checker
   (src/ykn/experimental/certificate.py, _propagate and _compare_claims).
   The checker computes B_v = ε_v + Σ L_vu B_u from the certificate itself
   and accepts a claimed bound C_v only when B_v ≤ C_v. These lemmas show
   that this rule is enough: an exactly computed bound meets the budget
   hypothesis of `recurrence`, and every claim at or above it bounds the
   error. They say nothing about the Python code itself. -/
namespace YKN

variable {R : Type} [Zero R] [Add R] [Mul R] [LE R] {n : Nat}

/-- A bound computed exactly by the recurrence meets the budget of `ValidAt.step`. -/
theorem budget_of_computed (law : Laws R) (B L : Fin n → R) (ps : List (Fin n))
    (ε : R) (v : Fin n) (computed : B v = ε + weighted L B ps) :
    ε + weighted L B ps ≤ B v :=
  computed ▸ law.refl _

/-- A bound rounded upwards still meets the budget (outward arithmetic). -/
theorem budget_of_rounded_up (B L : Fin n → R) (ps : List (Fin n))
    (ε r : R) (v : Fin n) (exact : r = ε + weighted L B ps) (up : r ≤ B v) :
    ε + weighted L B ps ≤ B v :=
  exact ▸ up

variable {X : Fin n → Type}

/-- The checker's acceptance rule: if every node is valid for the computed
    bounds `B` and each claimed bound `C v` is at least `B v`, the error of
    every node is within its claim. The claims need not satisfy the budget
    themselves (a larger parent claim does not enter the recurrence). -/
theorem within_claim (law : Laws R) (d : (u : Fin n) → X u → X u → R)
    (triangle : ∀ v a b c, d v a c ≤ d v a b + d v b c)
    (y x : Assignment X) (B C : Fin n → R) (valid : ∀ v, ValidAt d y x B v)
    (accepted : ∀ v, B v ≤ C v) (v : Fin n) : errors d y x v ≤ C v :=
  law.trans (recurrence law d triangle y x B valid v) (accepted v)

/-- The same rule over the rationals the checker computes with. -/
theorem within_claim_rat {X : Fin n → Type} (d : (u : Fin n) → X u → X u → Rat)
    (triangle : ∀ v a b c, d v a c ≤ d v a b + d v b c)
    (y x : Assignment X) (B C : Fin n → Rat) (valid : ∀ v, ValidAt d y x B v)
    (accepted : ∀ v, B v ≤ C v) (v : Fin n) : errors d y x v ≤ C v :=
  within_claim ratLaws d triangle y x B C valid accepted v

/-- info: 'YKN.budget_of_computed' does not depend on any axioms -/
#guard_msgs in
#print axioms YKN.budget_of_computed

/-- info: 'YKN.budget_of_rounded_up' does not depend on any axioms -/
#guard_msgs in
#print axioms YKN.budget_of_rounded_up

/-- info: 'YKN.within_claim' does not depend on any axioms -/
#guard_msgs in
#print axioms YKN.within_claim

/-- info: 'YKN.within_claim_rat' depends on axioms: [propext, Classical.choice, Quot.sound] -/
#guard_msgs in
#print axioms YKN.within_claim_rat
end YKN
