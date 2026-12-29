-- Research-only sensitivity of the test inputs. No declaration is shown to Bolt.
namespace ProbeSensitivity

-- Treat xs as an already ordered list. The result does not require the
-- implementation and the reference to have chosen the same order.
theorem small_window (xs : List Nat) (k : Nat) (h : k = 0 ∨ k = 1) :
    (xs.take k).tail = [] ∧
    (xs.take k).drop 1 = [] ∧
    (xs.take k).dropLast = [] := by
  cases h with
  | inl hz => cases hz; cases xs <;> exact ⟨rfl, rfl, rfl⟩
  | inr ho => cases ho; cases xs <;> exact ⟨rfl, rfl, rfl⟩

theorem indistinguishable (xs ys : List Nat) (k : Nat) (h : k = 0 ∨ k = 1) :
    (xs.take k).tail = (ys.take k).dropLast ∧
    (xs.take k).drop 1 = (ys.take k).dropLast := by
  have src := small_window xs k h
  have dst := (small_window ys k h).2.2.symm
  exact ⟨src.1.trans dst, src.2.1.trans dst⟩

theorem take_bound (n : Nat) (xs : List Nat) : (xs.take n).length ≤ n := by
  induction n generalizing xs with
  | zero => cases xs <;> exact Nat.le_refl 0
  | succ n ih =>
    cases xs with
    | nil => exact Nat.zero_le (n + 1)
    | cons _ rest => exact Nat.succ_le_succ (ih rest)

-- If the candidate omits the bound and the input is longer than k,
-- even a test that examines only output length must detect the mistake.
theorem length_gap (xs ys : List Nat) (k : Nat) (pos : 0 < k)
    (long : k < xs.length) (same : xs.length = ys.length) :
    xs.tail.length ≠ (ys.take k).tail.length := by
  cases k with
  | zero => exact False.elim (Nat.lt_irrefl 0 pos)
  | succ n =>
    cases xs with
    | nil => exact False.elim (Nat.not_lt_zero _ long)
    | cons _ rest =>
      cases ys with
      | nil =>
        have impossible : n + 1 < 0 := Eq.mp (congrArg (fun t => n + 1 < t) same) long
        exact False.elim (Nat.not_lt_zero _ impossible)
      | cons _ other =>
        have gap : n < rest.length := Nat.lt_of_succ_lt_succ long
        have shorter := Nat.lt_of_le_of_lt (take_bound n other) gap
        exact (Nat.ne_of_lt shorter).symm

#print axioms small_window
#print axioms indistinguishable
#print axioms take_bound
#print axioms length_gap
end ProbeSensitivity
