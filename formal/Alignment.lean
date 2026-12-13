import Recurrence

namespace YKN

/-- Mathematical target. An instantiation must supply a metric-like error,
    the domain checks for both evaluations and all node budgets. -/
def RecurrenceClaim : Prop :=
  ∀ {R : Type} [Zero R] [Add R] [Mul R] [LE R] {n : Nat} {X : Fin n → Type},
    Laws R → ∀ (d : (u : Fin n) → X u → X u → R),
      (∀ v a b c, d v a c ≤ d v a b + d v b c) →
      ∀ (y x : Assignment X) (B : Fin n → R),
        (∀ v, ValidAt d y x B v) → ∀ v, d v (y v) (x v) ≤ B v

/-- Lean checks the target type, including quantifiers and hypotheses. -/
theorem recurrence_alignment : RecurrenceClaim := @recurrence

/-- info: 'YKN.recurrence_alignment' does not depend on any axioms -/
#guard_msgs in
#print axioms YKN.recurrence_alignment
end YKN
