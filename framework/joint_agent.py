"""Run the full local experiment, resume it, or execute an exact persisted ability."""

import argparse
import csv
import json
import random
import subprocess
import sys
from pathlib import Path

from discovery import freeze
from lean_skills import (
    EVAL,
    EXAMPLES,
    FOLLOWUP,
    SPECS,
    TYPES,
    lean_version,
    expected,
    signature,
    source_of,
)
from lean_trial import run_lean
from repair_skills import closure
from room import encode
from skill_loop import memory, read, write


def register(root):
    # Publish C's successes only after every comparison and follow-up is closed.
    for n in EVAL:
        trial = read(root / "C" / (n + ".json"))
        if trial["status"] != "passed" or (root / "cards" / (n + ".json")).exists():
            continue
        e = trial["events"][-1]
        if not e["result"]["passed"] or e["key"] != signature(n, e["body"], trial["library"]):
            raise ValueError(n)
        goal, shape, meaning, _ = SPECS[n]
        card = {
            "name": n,
            "body": e["body"],
            "uses": e["result"]["uses"],
            "source": e["mode"],
            "key": e["key"],
            "purpose": goal,
            "shape": shape,
            "meaning": meaning,
            "verified": True,
            "version": lean_version(),
        }
        freeze(root / "cards" / (n + ".json"), card)
    cards = {p.stem: read(p) for p in (root / "cards").glob("*.json")}
    library = source_of(closure(cards, sorted(cards)))
    check = run_lean(library)
    if check.returncode != 0:
        raise RuntimeError(check.stdout + check.stderr)
    (root / "Library.lean").write_text(library, encoding="utf-8")
    stores = root / "publish"
    stores.mkdir(exist_ok=True)
    for name, card in cards.items():
        path = stores / (name + ".json")
        if not path.exists():
            write(
                path,
                memory(
                    root / "smem",
                    "store",
                    name + "Publish",
                    card["purpose"],
                    card["shape"],
                    fn=name,
                ),
            )
    return cards, library


def recall(root, name):
    goal, shape = SPECS[name][:2]
    hit = memory(root / "smem", "query", "findskill", goal, shape, target=shape, role="exact")
    if hit["action"] != "reuse" or hit["fn"] != name:
        raise ValueError(f"SMem miss or wrong retrieval for {goal}/{shape}: {hit['fn']}")
    return hit


def execute(root, name, xs):
    if type(xs) != list or len(xs) > 256 or any(type(x) != int or not 0 <= x <= 10**9 for x in xs):
        raise ValueError("Expected at most 256 natural numbers up to 1,000,000,000")
    hit = recall(root, name)
    cards = {p.stem: read(p) for p in (root / "cards").glob("*.json")}
    src = source_of(closure(cards, [hit["fn"]]))
    result = run_lean(src + f"\n#eval {name} {xs}\n")
    if result.returncode != 0:
        raise RuntimeError(result.stdout + result.stderr)
    return result.stdout.strip().splitlines()[-1]


def audit(root, cards, library):
    rng = random.Random(653201)
    new = []
    while len(new) < 24:
        xs = [rng.choice([0, 0, 3, 5, 7, 13, 25]) for _ in range(rng.randrange(2, 11))]
        if xs not in EXAMPLES + new:
            new.append(xs)
    freeze(root / "extra-inputs.json", new)
    recalls = {}
    commands = []
    for n in sorted(cards):
        recalls[n] = recall(root, n)
        for xs in new:
            commands.append(f"#guard ({n} {xs}) == ({expected(n, xs)} : {TYPES[SPECS[n][1]]})")
    checks = library + "\n" + "\n".join(commands) + "\n"
    (root / "Recheck.lean").write_text(checks, encoding="utf-8")
    verified = run_lean(checks)
    write(
        root / "recheck.json",
        {
            "inputs": new,
            "recalls": recalls,
            "checks": len(commands),
            "stdout": verified.stdout,
            "stderr": verified.stderr,
            "exit_code": verified.returncode,
        },
    )
    if verified.returncode:
        raise RuntimeError(verified.stdout + verified.stderr)
    print("Recalled", len(recalls), "verified", len(commands), "cases", flush=True)


def report(root):
    rows = []
    with (root / "trace.jsonl").open("w", encoding="utf-8") as log:
        for group in ("build", "A", "B", "C", "extend", "repair"):
            for path in sorted((root / group).glob("*.json")):
                t = read(path)
                events = t["events"]
                log.write(encode({"group": group, "record": t}) + "\n")
                replies = [e["reply"] for e in events]
                if "selection" in t:
                    replies.insert(0, t["selection"])
                for reply in replies:
                    if reply["request"]["prompt"].count("<|im_start|>user") != 1:
                        raise ValueError("Not a fresh model request")
                if len(replies) > 3:
                    raise ValueError("Budget exceeded")
                last = events[-1]["result"] if events else {}
                uses = last.get("uses", [])
                for dep in uses:
                    assert (
                        last["mutations"][dep]["compiled"] and not last["mutations"][dep]["passed"]
                    )
                rows.append(
                    {
                        "group": group,
                        "name": t["name"],
                        "success": int(last.get("passed", False)),
                        "compiled": last.get("compiled"),
                        "dependencies": " ".join(uses),
                        "calls": len(replies),
                        "input": sum(r["response"]["prompt_eval_count"] for r in replies),
                        "output": sum(r["response"]["eval_count"] for r in replies),
                        "seconds": round(t["end"] - t["start"], 3),
                    }
                )
    with (root / "scores.csv").open("w", encoding="utf-8-sig", newline="") as out:
        writer = csv.DictWriter(out, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    for n in EVAL:
        b, c = (read(root / g / (n + ".json")) for g in ("B", "C"))
        assert b["selected"] == c["selected"] and b["library"] == c["library"]
    print("Complete", root / "scores.csv")


def main():
    SPECS.update(FOLLOWUP)
    parser = argparse.ArgumentParser()
    parser.add_argument("folder", type=Path)
    parser.add_argument("--function", choices=sorted(SPECS))
    parser.add_argument("--xs", default="[]")
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    root = args.folder.resolve()
    if args.function:
        print(execute(root, args.function, json.loads(args.xs)))
        return
    if not args.verify:
        for script in ("skill_loop.py", "extend_skills.py", "repair_skills.py"):
            subprocess.run(
                [
                    sys.executable,
                    "-B",
                    "-X",
                    "utf8",
                    str(Path(__file__).with_name(script)),
                    str(root),
                ],
                check=True,
            )
    cards, library = register(root)
    audit(root, cards, library)
    report(root)


if __name__ == "__main__":
    main()
