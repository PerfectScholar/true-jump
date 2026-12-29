-- External post-run check. Both right-hand sides are verbatim submissions.
namespace Repair339
def earlier (k : Nat) (xs : List Nat) : List Nat := List.reverse (List.take (k - 1) xs)
def revised (k : Nat) (xs : List Nat) : List Nat := List.reverse (List.drop (k - 1) xs)

theorem matchesSpec (k : Nat) (xs : List Nat) :
    revised k xs = (xs.drop (k - 1)).reverse := by rfl

theorem observedFailure :
    earlier 0 [7, 0, 7, 2, 1, 0, 7] = [] ∧
    revised 0 [7, 0, 7, 2, 1, 0, 7] = [7, 0, 1, 2, 7, 0, 7] ∧
    earlier 0 [7, 0, 7, 2, 1, 0, 7] ≠ revised 0 [7, 0, 7, 2, 1, 0, 7] := by decide

#print axioms earlier
#print axioms revised
#print axioms matchesSpec
#print axioms observedFailure
end Repair339
