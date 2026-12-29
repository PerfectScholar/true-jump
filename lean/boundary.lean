-- Post-hoc statement about test sensitivity only. Never in the learner input.
namespace SuffixSensitivity

theorem before_boundary (p q : List Nat) (k : Nat) (h : k ≤ p.length) :
    (p ++ q).drop k = (p.drop k) ++ q := by
  induction k generalizing p with
  | zero => rfl
  | succ k ih =>
    cases p with
    | nil => exact False.elim (Nat.not_lt_zero k h)
    | cons a tail => exact ih tail (Nat.le_of_succ_le_succ h)

theorem same_observation {α : Type} (observe : List Nat → α)
    (p q : List Nat) (k : Nat) (h : k ≤ p.length) :
    observe ((p ++ q).drop k) = observe ((p.drop k) ++ q) :=
  congrArg observe (before_boundary p q k h)

#print axioms before_boundary
#print axioms same_observation
end SuffixSensitivity
