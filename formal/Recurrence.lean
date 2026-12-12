import Init

/- The forward error recurrence of provenance/06_quantitative.md.
   Vertices are numbered in topological order. A value at each vertex
   can have its own type and distance, e.g. scalars and matrices. -/
namespace YKN

variable {R : Type} [Zero R] [Add R] [Mul R] [LE R] {n : Nat}

/-- Only the order laws used by the proof. No assumption on independence. -/
structure Laws (R : Type) [Zero R] [Add R] [Mul R] [LE R] : Prop where
  refl (a : R) : a ≤ a
  trans {a b c : R} : a ≤ b → b ≤ c → a ≤ c
  add {a b c d : R} : a ≤ b → c ≤ d → a + c ≤ b + d
  scale {a b k : R} : a ≤ b → 0 ≤ k → k * a ≤ k * b

theorem ratLaws : Laws Rat where
  refl _ := Rat.le_refl
  trans := Rat.le_trans
  add h₁ h₂ := Rat.le_trans (Rat.add_le_add_right.mpr h₁) (Rat.add_le_add_left.mpr h₂)
  scale := Rat.mul_le_mul_of_nonneg_left

def weighted (L E : Fin n → R) : List (Fin n) → R
  | [] => 0
  | u :: us => L u * E u + weighted L E us

theorem weighted_mono (law : Laws R) (L E B : Fin n → R) (ps : List (Fin n))
    (pos : ∀ u ∈ ps, 0 ≤ L u) (bounded : ∀ u ∈ ps, E u ≤ B u) :
    weighted L E ps ≤ weighted L B ps := by
  induction ps with
  | nil => exact law.refl 0
  | cons u us ih =>
    exact law.add (law.scale (bounded u (.head _)) (pos u (.head _)))
      (ih (fun v h => pos v (.tail _ h)) (fun v h => bounded v (.tail _ h)))

variable {X : Fin n → Type}

/-- The domain of a node is lifted to full assignments by projection onto
    its parents. H3 bounds variation using only the declared parent list. -/
abbrev Assignment (X : Fin n → Type) := (u : Fin n) → X u

def errors (d : (u : Fin n) → X u → X u → R) (y x : Assignment X) (u : Fin n) : R :=
  d u (y u) (x u)

/-- A root has a supplied error bound. For an operation, the two evaluations
    and all local hypotheses refer to the same functions and domain. -/
inductive ValidAt (d : (u : Fin n) → X u → X u → R)
    (y x : Assignment X) (B : Fin n → R) (v : Fin n) : Prop where
  | input (bound : errors d y x v ≤ B v)
  | step (ps : List (Fin n)) (ε : R) (L : Fin n → R)
      (D : Assignment X → Prop) (f approx : Assignment X → X v)
      (earlier : ∀ u ∈ ps, u.val < v.val)
      (ideal : x v = f x) (computed : y v = approx y)
      (epsPos : 0 ≤ ε) (localError : ∀ z, D z → d v (approx z) (f z) ≤ ε)
      (lipPos : ∀ u ∈ ps, 0 ≤ L u)
      (lip : ∀ z w, D z → D w → d v (f z) (f w) ≤ weighted L (errors d z w) ps)
      (coveredX : D x) (coveredY : D y)
      (budget : ε + weighted L B ps ≤ B v)

/-- H1-H4 imply E_v ≤ B_v, also when each local budget is rounded upwards. -/
theorem recurrence (law : Laws R) (d : (u : Fin n) → X u → X u → R)
    (triangle : ∀ v a b c, d v a c ≤ d v a b + d v b c)
    (y x : Assignment X) (B : Fin n → R) (valid : ∀ v, ValidAt d y x B v)
    (v : Fin n) : errors d y x v ≤ B v := by
  suffices all : ∀ k : Nat, ∀ i : Fin n, i.val = k → errors d y x i ≤ B i from
    all v.val v rfl
  intro k
  induction k using Nat.strongRecOn with
  | ind k ih =>
    intro i hi
    subst k
    cases valid i with
    | input bound => exact bound
    | step ps ε L D f approx earlier ideal computed _ localError lipPos lip hx hy budget =>
      have parents := weighted_mono law L (errors d y x) B ps lipPos
        (fun u hu => ih u.val (earlier u hu) u rfl)
      have variation := law.trans (lip y x hy hx) parents
      have total := law.add (localError y hy) variation
      change d i (y i) (x i) ≤ B i
      rw [computed, ideal]
      exact law.trans (triangle i (approx y) (f y) (f x)) (law.trans total budget)

-- Lock these dependency lists so that adding a new axiom breaks the build.
/-- info: 'YKN.recurrence' does not depend on any axioms -/
#guard_msgs in
#print axioms YKN.recurrence

/-- info: 'YKN.ratLaws' depends on axioms: [propext, Classical.choice, Quot.sound] -/
#guard_msgs in
#print axioms YKN.ratLaws
end YKN
