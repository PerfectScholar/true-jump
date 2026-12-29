"""Replay published Bolt measurements offline using only Python's standard library."""
import json
import math
from collections import Counter
from pathlib import Path


def require(condition, message):
    if not condition:
        raise ValueError(message)


def learn(history):
    """UCB1 on observed rewards only. Cold wins ties during exploration."""
    arms = ("cold", "blind")
    wins, uses = Counter(), Counter()
    require(len(history) == 46, "Incomplete training history")
    for n, row in enumerate(history):
        def priority(arm):
            if not uses[arm]:
                return math.inf
            return wins[arm] / uses[arm] + math.sqrt(2 * math.log(n) / uses[arm])

        arm = max(arms, key=priority)
        require(arm == row["arm"], f"UCB1 replay diverged at step {n + 1}")
        wins[arm] += row["hit"]
        uses[arm] += 1
        if n + 1 in (20, 32, 46):
            print(f"Step {n + 1}: " + ", ".join(
                f"{key} {wins[key]}/{uses[key]}" for key in arms
            ))
    difference = wins["blind"] * uses["cold"] - wins["cold"] * uses["blind"]
    if difference == 0:
        return None
    return "blind" if difference > 0 else "cold"


def score(bank, strategy):
    counts = Counter()
    gains = []
    for draft in bank:
        counts["calls"] += 1
        counts["tokens"] += draft["tokens"]
        if draft["scores"] is None:
            continue
        counts["eligible"] += 1
        initial = draft["scores"] == [120, 256]
        counts["base"] += initial
        test = draft[strategy or draft["control"]]
        counts["calls"] += strategy != "random"
        counts["tokens"] += test["test_tokens"]
        if not test["mismatch"]:
            counts["final"] += initial
            continue
        counts["detected"] += not initial
        repair = test["fix"]
        counts["calls"] += 1
        counts["tokens"] += repair["tokens"]
        if repair["recheck_passed"]:
            if repair["scores"] == [120, 256]:
                counts["final"] += 1
                if not initial:
                    gains.append(draft["id"])
            else:
                counts["adopted_but_failed"] += 1
    return counts, gains


def compute_example(case, arm, inputs):
    """Evaluate the selected submitted expressions by hand translation, never eval."""
    a, b, k, xs = inputs
    front = [x for x in xs if x in (a, b)]
    other = [x for x in xs if x not in (a, b)]
    if case == "293/4":
        queue = front + other
        first = sum(queue[:k + 1])
        fixed = sum(queue[:k]) if arm == "blind" else sum(queue[k:])
        return first, fixed, sum(queue[k:])

    # Lean's Nat subtraction saturates at zero. The random repair
    # discards k items from the first group only.
    first = sum((other[:max(k - 1, 0)] + front)[k:])
    expected = sum((other + front)[k:])
    fixed = {"cold": None, "blind": expected, "random": sum(other[k:] + front)}
    return first, fixed[arm], expected


def examples(bank):
    print("\nCase / testing arm: draft -> revision (expected)")
    for case in ("293/4", "293/30"):
        draft = bank[case]
        for arm in ("cold", "blind", "random"):
            test = draft[arm]
            first, fixed, target = compute_example(case, arm, test["input"])
            repair = test.get("fix", {})
            require((first, fixed, target) == (test["actual"], repair.get("actual"),
                                                test["expected"]), f"Mismatch for {case}/{arm}")
            require((first != target) == test["mismatch"], "Invalid trigger")
            if repair:
                require((fixed == target) == repair["recheck_passed"], "Invalid recheck")
            after = fixed if fixed is not None else "no revision"
            print(f"{case} / {arm}: {first} -> {after} ({target})")

    # Demonstrate the mutation on the recorded input, then show the separate
    # aggregate measurements from the archived independent checker.
    case = bank["293/4"]["cold"]
    a, b, k, xs = case["input"]
    queue = sorted(xs, key=lambda x: x not in (a, b))
    print(f"295/4/cold: queueA {queue}, sum after drop = {sum(queue[k:])}")
    empty_queue = []
    print(f"295/4/cold: queueA replaced by [], sum after drop = {sum(empty_queue[k:])}")
    public, held = case["fix"]["queueA_empty_changes"]
    print(f"Recorded changed outputs: public {public}/120, held out {held}/256")


def main():
    data = json.loads(Path(__file__).with_name("receipts.json").read_text(encoding="utf-8"))
    bank = {row["id"]: row for row in data["bank"]}
    require(list(bank) == [f"293/{i}" for i in range(32)] and len(data["bank"]) == 32,
            "Expected 32 unique ordered submissions")
    learned = learn(data["history"])
    print("\nStrategy    Eligible   Base   Detected   Final   Calls   Tokens")
    for name, arm in [("balanced", None), ("learned", learned), ("uniform", "random")]:
        result, gains = score(bank.values(), arm)
        print(f"{name:10} {result['eligible']:9} {result['base']:6} {result['detected']:10}"
              f" {result['final']:7} {result['calls']:7} {result['tokens']:8}")
        print("  Recovered:", ", ".join(gains))
        if result["adopted_but_failed"]:
            print("  Accepted on the trigger but failed a suite:", result["adopted_but_failed"])
    examples(bank)


if __name__ == "__main__":
    main()
