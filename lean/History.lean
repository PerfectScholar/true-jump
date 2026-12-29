-- Historical observer only. No policy depends on this proof.
-- Constructor suffixes are the original zero-based public indices.
-- Values in the hit lists are zero-based Soar event indices.
-- The 19 events are counted with multiplicity across paired jobs.
set_option maxHeartbeats 2000000
namespace HistoryCoverage

inductive Probe where
  | q0
  | q1
  | q2
  | q3
  | q4
  | q6
  | q8
  | q9
  | q10
  | q11
  | q12
  | q13
  | q14
  | q15
  | q16
  | q17
  | q18
  | q19
  | q22
  | q23
  | q26
  | q28
  | q29
  | q30
  | q31
  | q32
  | q33
  | q34
  | q35
  | q36
  | q37
  | q38
  | q39
  | q42
  | q43
  | q46
  | q50
  | q51
  | q52
  | q53
  | q54
  | q55
  | q56
  | q57
  | q58
  | q59
  | q62
  | q63
  | q66
  | q68
  | q69
  | q70
  | q71
  | q72
  | q73
  | q74
  | q75
  | q76
  | q77
  | q78
  | q79
  | q86
  | q90
  | q91
  | q92
  | q93
  | q94
  | q95
  | q96
  | q97
  | q98
  | q99
  | q102
  | q103
  | q106
  | q110
  | q111
  | q112
  | q113
  | q114
  | q115
  | q116
  | q117
  | q118
  | q119

def index : Probe → Nat
  | .q0 => 0
  | .q1 => 1
  | .q2 => 2
  | .q3 => 3
  | .q4 => 4
  | .q6 => 6
  | .q8 => 8
  | .q9 => 9
  | .q10 => 10
  | .q11 => 11
  | .q12 => 12
  | .q13 => 13
  | .q14 => 14
  | .q15 => 15
  | .q16 => 16
  | .q17 => 17
  | .q18 => 18
  | .q19 => 19
  | .q22 => 22
  | .q23 => 23
  | .q26 => 26
  | .q28 => 28
  | .q29 => 29
  | .q30 => 30
  | .q31 => 31
  | .q32 => 32
  | .q33 => 33
  | .q34 => 34
  | .q35 => 35
  | .q36 => 36
  | .q37 => 37
  | .q38 => 38
  | .q39 => 39
  | .q42 => 42
  | .q43 => 43
  | .q46 => 46
  | .q50 => 50
  | .q51 => 51
  | .q52 => 52
  | .q53 => 53
  | .q54 => 54
  | .q55 => 55
  | .q56 => 56
  | .q57 => 57
  | .q58 => 58
  | .q59 => 59
  | .q62 => 62
  | .q63 => 63
  | .q66 => 66
  | .q68 => 68
  | .q69 => 69
  | .q70 => 70
  | .q71 => 71
  | .q72 => 72
  | .q73 => 73
  | .q74 => 74
  | .q75 => 75
  | .q76 => 76
  | .q77 => 77
  | .q78 => 78
  | .q79 => 79
  | .q86 => 86
  | .q90 => 90
  | .q91 => 91
  | .q92 => 92
  | .q93 => 93
  | .q94 => 94
  | .q95 => 95
  | .q96 => 96
  | .q97 => 97
  | .q98 => 98
  | .q99 => 99
  | .q102 => 102
  | .q103 => 103
  | .q106 => 106
  | .q110 => 110
  | .q111 => 111
  | .q112 => 112
  | .q113 => 113
  | .q114 => 114
  | .q115 => 115
  | .q116 => 116
  | .q117 => 117
  | .q118 => 118
  | .q119 => 119

def hits : Probe → List Nat
  | .q0 | .q1 => []
  | .q2 | .q3 | .q4 | .q22 | .q23 | .q26 | .q30 | .q31 | .q42 | .q43 | .q62 | .q63 | .q86 | .q90 | .q91 | .q102 | .q103 => [105, 131]
  | .q6 | .q9 | .q10 | .q11 | .q12 | .q13 | .q14 | .q15 | .q17 | .q19 | .q29 | .q32 | .q33 | .q34 | .q35 | .q37 | .q39 | .q46 | .q50 | .q51 | .q52 | .q53 | .q54 | .q55 | .q57 | .q59 | .q66 | .q69 | .q70 | .q71 | .q72 | .q73 | .q74 | .q75 | .q77 | .q79 | .q92 | .q93 | .q94 | .q95 | .q97 | .q99 | .q106 | .q110 | .q111 | .q112 | .q113 | .q114 | .q115 | .q117 | .q119 => [96, 105, 117, 131]
  | .q8 | .q36 => [95, 97, 99, 105, 106, 107, 113, 114, 115, 116, 130, 131]
  | .q16 | .q76 | .q116 => [50, 95, 97, 99, 105, 106, 107, 113, 114, 115, 116, 130, 131]
  | .q18 | .q38 | .q58 | .q78 | .q98 | .q118 => [50, 60, 63, 95, 96, 105, 110, 113, 117, 118, 131]
  | .q28 | .q68 => [95, 97, 99, 105, 106, 107, 113, 115, 131]
  | .q56 => [50, 95, 97, 99, 105, 106, 107, 113, 115, 116, 131]
  | .q96 => [95, 97, 99, 105, 106, 107, 113, 115, 116, 131]

def eligible : List Nat := [50, 60, 63, 95, 96, 97, 99, 105, 106, 107, 110, 113, 114, 115, 116, 117, 118, 130, 131]
def covered (qs : List Probe) : List Nat :=
  eligible.filter (fun r => qs.any (fun q => (hits q).contains r))
def score (qs : List Probe) : Nat := (covered qs).length
def first := Probe.q16
def second := Probe.q18
def selected := [first, second]

theorem count : eligible.length = 19 := by decide
theorem single_bound (q : Probe) : score [q] ≤ 13 := by
  cases q <;> decide
theorem first_score : score [first] = 13 := by decide
theorem first_tie (q : Probe) (h : score [q] = score [first]) :
    index first ≤ index q := by
  revert h
  cases q <;> decide
theorem second_bound (q : Probe) : score [first,q] ≤ score selected := by
  cases q <;> decide
theorem second_tie (q : Probe) (h : score [first,q] = score selected) :
    index second ≤ index q := by
  revert h
  cases q <;> decide
theorem complete : covered selected = eligible := by decide
theorem extra : score selected - score [first] = 6 := by decide
theorem shortest (qs : List Probe) (h : covered qs = eligible) :
    selected.length ≤ qs.length := by
  cases qs with
  | nil => exact absurd h (by decide)
  | cons q tail =>
    cases tail with
    | nil =>
      have eqn : score [q] = eligible.length := congrArg List.length h
      have tooMany : eligible.length ≤ 13 := Nat.le_trans (Nat.le_of_eq eqn.symm) (single_bound q)
      exact absurd tooMany (by decide)
    | cons _ rest => exact Nat.succ_le_succ (Nat.succ_le_succ (Nat.zero_le rest.length))

#print axioms count
#print axioms single_bound
#print axioms first_score
#print axioms first_tie
#print axioms second_bound
#print axioms second_tie
#print axioms complete
#print axioms extra
#print axioms shortest
end HistoryCoverage
