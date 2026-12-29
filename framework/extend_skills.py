"""Fresh-task test. Select a semantic cue without seeing function names."""

import argparse
import time
from collections import Counter
from pathlib import Path

from discovery import freeze
from lean_skills import EXAMPLES, FOLLOWUP, SPECS, TYPES, source_of
from skill_loop import (
    MODEL,
    lean_version,
    assignment,
    catalog,
    choose,
    dependencies,
    generate,
    local,
    memory,
    operators,
    read,
    signature,
    verify,
    write,
)

REPAIRS = ["reverseAll", "firstAll"]
CUES = {
    "使用原始資料，不查舊函數": "original",
    "查詢可去除無效料號的清單": "sequence",
    "查詢有效料號的總筆數": "number",
    "查詢首個有效料號": "optional",
}


def fit(root):
    # Use observed outcomes of the earlier build and Soar runs only.
    stats = {}
    for folder in ["build", "C"]:
        for path in sorted((root / folder).glob("*.json")):
            t = read(path)
            context = "hit" if t["selected"] else "miss"
            rows = stats.setdefault(context, {})
            for e in t["events"]:
                if e["mode"] not in ("free", "compose"):
                    continue
                count = rows.setdefault(e["mode"], Counter())
                count["tries"] += 1
                count["passed"] += int(e["result"]["passed"])
    policy = {}
    for context, rows in stats.items():
        rates = {k: (v["passed"] + 1) / (v["tries"] + 2) for k, v in rows.items()}
        policy[context] = {
            "counts": rows,
            "smoothed": rates,
            "first": "compose" if rates.get("compose", 0) > rates.get("free", 0) else "free",
        }
    return policy


def step(root, name, policy):
    folder = root / "extend"
    path = folder / (name + ".json")
    goal, shape, description, _ = SPECS[name]
    cards = catalog(root)
    if not path.exists():
        write(
            path,
            {
                "name": name,
                "phase": "choose",
                "start": time.time(),
                "events": [],
                "version": lean_version(),
            },
        )
    t = read(path)
    if t["phase"] in ("blocked", "stored"):
        return
    if t["phase"] == "choose":
        prompt = (
            f"輸入是 xs : List Nat。任務：{description}。0 是無效料號。"
            f"\n預期輸出 {TYPES[shape]}。選一項作為起始資料。"
        )
        reply, choice = choose(prompt, CUES, 8201)
        t.update(cue=choice, selection=reply, phase="recall" if choice else "blocked")
        write(path, t)
    if t["phase"] == "recall":
        query = (goal, shape) if t["cue"] == "original" else ("nonzero", t["cue"])
        op = memory(
            root / "smem", "query", name + "Input", *query, task=name, target=shape, role="selected"
        )
        found = op["fn"]
        if found and (found not in cards or SPECS[found][:2] != query):
            raise RuntimeError("Invalid recalled dependency")
        t.update(recall=op, selected=[found] if found else [], phase="solve")
        write(path, t)
    if t["phase"] == "solve":
        selected = t["selected"]
        prior = dependencies(cards, selected)
        source = "xs"
        if selected and SPECS[selected[0]][1] == "sequence":
            source = selected[0] + " xs"
        context = "hit" if selected else "miss"
        first = policy[context]["first"]
        modes = [first, "free" if first == "compose" else "compose"]
        while len(t["events"]) < 2 and not any(e["result"]["passed"] for e in t["events"]):
            turn = len(t["events"])
            mode = modes[turn]
            prompt = assignment(name, selected)
            if turn:
                last = t["events"][-1]
                prompt += (
                    f"\n上次：{last['body']}\n驗證失敗：" + last["result"]["error"].splitlines()[0]
                )
            if mode == "free":
                reply = generate(prompt, name, 8202 + turn)
                body = reply["raw"].strip()
            else:
                prompt += f"\n輸入片段已選好：{source}。請選要接在這段後面的操作。"
                reply, suffix = choose(prompt, operators(shape), 8202 + turn)
                body = "(" + source + ")" + suffix if suffix is not None else ""
            key = signature(name, body, prior)
            old = next((e for e in t["events"] if e["key"] == key), None)
            result = old["result"] if old else verify(name, body, prior)
            t["events"].append(
                {
                    "body": body,
                    "key": key,
                    "reply": reply,
                    "result": result,
                    "cached": old is not None,
                    "mode": mode,
                }
            )
            write(path, t)
        t["phase"] = "save" if t["events"][-1]["result"]["passed"] else "blocked"
        write(path, t)
    if t["phase"] == "save":
        e = t["events"][-1]
        card = {
            "name": name,
            "body": e["body"],
            "version": lean_version(),
            "verified": True,
            "uses": e["result"]["uses"],
            "source": e["mode"],
            "key": e["key"],
            "purpose": goal,
            "shape": shape,
            "meaning": description,
        }
        freeze(root / "cards" / (name + ".json"), card)
        t["store"] = memory(root / "smem", "store", name + "Write", goal, shape, fn=name)
        t["phase"] = "verify-restart"
        write(path, t)
    if t["phase"] == "verify-restart":
        # A separate SML process must recover the new entry without importing it again.
        hit = memory(
            root / "smem",
            "query",
            name + "Replay",
            goal,
            shape,
            task=name,
            role="exact",
            target=shape,
        )
        if hit["fn"] != name:
            raise RuntimeError("Recall failed")
        card = read(root / "cards" / (hit["fn"] + ".json"))
        lib = dependencies(cards, card["uses"])
        checked = verify(name, card["body"], lib)
        if not checked["passed"]:
            raise RuntimeError("Reloaded definition failed")
        t.update(replay=hit, rechecked=checked, phase="stored")
    t["end"] = time.time()
    write(path, t)
    print(
        name, t["cue"], t.get("selected"), t["phase"], [e["body"] for e in t["events"]], flush=True
    )


def main(root):
    SPECS.update(FOLLOWUP)
    config = read(root / "plan.json")
    model = next(m for m in local("tags")["models"] if m["name"] == MODEL)
    if config["version"] != lean_version() or config["model"]["digest"] != model["digest"]:
        raise RuntimeError("Mismatched environment")
    folder = root / "extend"
    folder.mkdir(exist_ok=True)
    policy = fit(root)
    freeze(
        root / "followup.json",
        {
            "policy": policy,
            "repairs": REPAIRS,
            "novel": list(FOLLOWUP),
            "inputs": EXAMPLES,
            "descriptions": {n: SPECS[n][2] for n in FOLLOWUP},
        },
    )
    for n in REPAIRS + list(FOLLOWUP):
        step(root, n, policy)
    library = catalog(root)
    for n in REPAIRS + list(FOLLOWUP):
        if read(folder / (n + ".json"))["phase"] == "stored":
            library[n] = read(root / "cards" / (n + ".json"))
    (root / "Extended.lean").write_text(
        source_of({k: v["body"] for k, v in library.items()}), encoding="utf-8"
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("folder", type=Path)
    main(parser.parse_args().folder)
