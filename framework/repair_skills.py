"""Second episode: retain a model-selected operator and revisit its input using SMem."""

import argparse
import re
import time
from pathlib import Path

from discovery import freeze
from extend_skills import REPAIRS
from lean_skills import (
    FOLLOWUP,
    SPECS,
    lean_version,
    signature,
    source_of,
    verify,
)
from skill_loop import choose, memory, read, write


def closure(cards, names):
    ordered = {}

    def visit(name, active):
        if name in active:
            raise ValueError("Dependency cycle")
        if name in ordered:
            return
        card = cards[name]
        if not card["verified"] or card["version"] != lean_version():
            raise ValueError(name)
        for parent in card["uses"]:
            visit(parent, active | {name})
        ordered[name] = card["body"]

    for name in names:
        visit(name, set())
    return ordered


def repair(root, name, old):
    path = root / "repair" / (name + ".json")
    if path.exists() and read(path)["status"] != "active":
        return
    last = old["events"][-1]
    operator = re.fullmatch(r"\(xs\)(\.[a-zA-Z?.]+)", last["body"])
    if not operator or not last["result"]["compiled"]:
        raise ValueError("Only compiled, failing list pipelines can be repaired here")
    suffix = operator.group(1)
    if not path.exists():
        recall = memory(root / "smem", "compatible", name + "List", "any", "sequence")
        write(
            path,
            {
                "name": name,
                "recall": recall,
                "start": time.time(),
                "events": [],
                "status": "active",
            },
        )
    trial = read(path)
    cards = {p.stem: read(p) for p in (root / "cards").glob("*.json")}
    offered = trial["recall"]["functions"]
    seen = {last["key"]}
    rejected = set()
    for event in trial["events"]:
        seen.add(event["key"])
        if not event["result"]["passed"]:
            rejected.add(event["selection"])
    while len(trial["events"]) < 3 and not any(e["result"]["passed"] for e in trial["events"]):
        choices = {}
        for n in sorted(offered):
            if n in rejected or n == name:
                continue
            if cards[n]["shape"] != "sequence":
                raise ValueError("Incompatible semantic recall")
            choices[n + "： " + cards[n]["meaning"]] = n
        if not choices:
            break
        previous = trial["events"][-1] if trial["events"] else last
        prompt = (
            f"任務：{SPECS[name][2]}。\n上次：{previous['body']}\n"
            f"Lean 測試失敗：{previous['result']['error']}\n"
            f"保留最後操作 {suffix}。選一個舊函數先處理 xs，再執行最後操作。"
        )
        reply, selected = choose(prompt, choices, 7113 + len(trial["events"]))
        if not selected:
            raise ValueError("No choice")
        body = f"({selected} xs)" + suffix
        library = closure(cards, [selected])
        key = signature(name, body, library)
        if key in seen:
            raise RuntimeError("Duplicate candidate")
        result = verify(name, body, library)
        trial["events"].append(
            {
                "body": body,
                "reply": reply,
                "selection": selected,
                "library": library,
                "key": key,
                "result": result,
            }
        )
        write(path, trial)
        print(name, selected, result["passed"], flush=True)
        rejected.add(selected)
        seen.add(key)
    if trial["events"] and trial["events"][-1]["result"]["passed"]:
        event = trial["events"][-1]
        goal, shape, description, _ = SPECS[name]
        card = {
            "name": name,
            "body": event["body"],
            "version": lean_version(),
            "verified": True,
            "uses": event["result"]["uses"],
            "source": "counterexample",
            "key": event["key"],
            "purpose": goal,
            "shape": shape,
            "meaning": description,
        }
        freeze(root / "cards" / (name + ".json"), card)
        trial["store"] = memory(root / "smem", "store", name + "Store", goal, shape, fn=name)
        trial["status"] = "stored"
    else:
        trial["status"] = "blocked"
    trial["end"] = time.time()
    write(path, trial)


def run(root):
    SPECS.update(FOLLOWUP)
    (root / "repair").mkdir(exist_ok=True)
    for name in REPAIRS + list(FOLLOWUP):
        old = read(root / "extend" / (name + ".json"))
        if old["phase"] == "blocked":
            repair(root, name, old)
    cards = {p.stem: read(p) for p in (root / "cards").glob("*.json")}
    (root / "Library.lean").write_text(source_of(closure(cards, sorted(cards))), encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("folder", type=Path)
    run(parser.parse_args().folder)
