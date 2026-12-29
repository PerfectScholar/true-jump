"""Recalculate the recorded repair policy, grouped outcomes and logical costs."""
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
MODES = ("cold", "draft", "bit", "witness")


def check(condition, message):
    if not condition:
        raise ValueError(message)


def train(rows):
    # Deliberately ignore the private test outcome and all second-batch results.
    scores = {}
    for name in MODES:
        attempts = [r["attempts"][name] for r in rows]
        scores[name] = [
            sum(a["public"] for a in attempts),
            sum(a["input"] + a["output"] for a in attempts),
        ]
    chosen = min(MODES, key=lambda m: (-scores[m][0], scores[m][1]))
    return {"choice": chosen, "scores": scores, "n": len(rows)}


def main():
    data = json.loads((HERE / "receipts.json").read_text(encoding="utf-8"))
    learn, test = (data["batches"][key] for key in ("338", "339"))
    decision = train(learn["cases"])
    check(decision == data["recorded_decision"], "Disagreement with pre-test record")
    selected = decision["choice"]
    print("Learned on 338, committed before 339:", selected)
    rows = learn["cases"] + test["cases"]
    check((len(learn["cases"]), len(test["cases"])) == (14, 6), "Incomplete batch")
    check(len({r["id"] for r in rows}) == 20, "Repeated case ID")
    print(f'{len(rows)} cases, {len({r["original"] for r in rows})} distinct original texts')
    print("Mode       338   339   Changed   Tokens   339 full batch")
    for name in MODES:
        attempts = [r["attempts"][name] for r in rows]
        check(all((not a["passed"] or a["public"]) and
                  (not a["public"] or a["compiled"]) for a in attempts), "Invalid grade")
        changed = sum(r["original"] != a["expression"] for r, a in zip(rows, attempts))
        cost = sum(a["input"] + a["output"] for a in attempts)
        first, second = (sum(r["attempts"][name]["passed"] for r in b["cases"])
                         for b in (learn, test))
        total = test["passed_elsewhere"] + second
        mark = "selected" if name == selected else "counterfactual"
        print(f'{name:8} {first:4} {second:5} {changed:9} {cost:8}   '
              f'{total}/{test["total"]} {mark}')

    successful = {(r["id"], r["original"], r["attempts"][m]["expression"])
                  for r in rows for m in ("bit", "witness") if r["attempts"][m]["passed"]}
    check(len(successful) == 1, "Unexpected number of distinct feedback repairs")
    case, old, new = successful.pop()
    proof = (HERE.parent / "lean" / "VerifiedRepair.lean").read_text(encoding="utf-8")
    for name, expr in [("earlier", old), ("revised", new)]:
        decl = f"def {name} (k : Nat) (xs : List Nat) : List Nat := {expr}"
        check(decl in proof.splitlines(), "Lean definition differs from the submission")
    print(f"{case}: {old} -> {new}")
    print("Submission text matches the Lean file. Run Lean separately to check the proof.")


if __name__ == "__main__":
    main()
