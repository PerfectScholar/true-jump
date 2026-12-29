"""One verified ability per task. Model requests have no prior chat history."""

import argparse
import json
import os
import random
import subprocess
import sys
import time
from pathlib import Path

from experiment import MODEL, PARAMS, decide, local
from lean_skills import (
    BUILD,
    EVAL,
    EXAMPLES,
    SPECS,
    TYPES,
    lean_version,
    expected,
    header,
    signature,
    source_of,
    verify,
)
from learn_menu import write
from room import encode

SML_PY = os.environ.get("SML_PY") or sys.executable
BRIDGE = Path(__file__).with_name("skill_memory.py").resolve()
BUDGET = 3


def memory(folder, mode, op, need, shape, **more):
    data = dict(input="items", mode=mode, op=op, need=need, shape=shape, **more)
    folder.mkdir(parents=True, exist_ok=True)
    result = subprocess.run(
        [SML_PY, "-B", "-X", "utf8", str(BRIDGE)],
        check=False,
        cwd=folder,
        input=encode(data),
        encoding="utf-8",
        timeout=20,
        capture_output=True,
    )
    if result.returncode:
        raise RuntimeError(result.stderr or result.stdout)
    return json.loads(result.stdout)


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def catalog(root):
    cards = {}
    for name in BUILD:
        path = root / "cards" / (name + ".json")
        if path.exists():
            card = read(path)
            if card["name"] != name or card["version"] != lean_version() or not card["verified"]:
                raise ValueError(path)
            cards[name] = card
    return cards


def lookup(root, group, name, cards):
    need, shape, _, queries = SPECS[name]
    selected = []
    operations = []
    if group == "A":
        return selected, operations
    for i, (goal, kind) in enumerate([(need, shape)] + queries):
        if group == "B":
            found = next((n for n in cards if SPECS[n][:2] == (goal, kind)), None)
            record = {
                "action": "reuse" if found else "generate",
                "fn": found,
                "source": "fixed",
                "goal": goal,
                "shape": kind,
            }
        else:
            record = memory(
                root / "smem",
                "query",
                name + "Q" + str(i),
                goal,
                kind,
                target=shape,
                task=name,
                role="exact" if i == 0 else "partial",
            )
            found = record["fn"]
            if record["action"] not in ("reuse", "generate") or (
                record["action"] == "reuse"
            ) != bool(found):
                raise ValueError("Unexpected Soar plan")
        operations.append(record)
        if found:
            if found not in cards or SPECS[found][:2] != (goal, kind):
                raise ValueError("Unverified or incompatible recall")
            selected.append(found)
            if not i:
                break
    return selected, operations


def dependencies(cards, selected):
    required = set(selected)
    for n in reversed(BUILD):
        if n in required:
            required.update(cards[n]["uses"])
    return {n: cards[n]["body"] for n in BUILD if n in required}


def assignment(name, selected):
    _, shape, goal, _ = SPECS[name]
    text = f"寫一個 Lean 4 函數 {name} (xs : List Nat) : {TYPES[shape]}。{goal}。例如 [0,7,7,2] 得 {expected(name, [0, 7, 7, 2])}。只輸出一行 def。"
    for n in selected:
        text += f"\n可用函數 {n} : List Nat → {TYPES[SPECS[n][1]]}，{SPECS[n][2]}。"
    return text


def generate(prompt, name, seed):
    raw = (
        "<|im_start|>user\n"
        + prompt
        + "<|im_end|>\n<|im_start|>assistant\n<think>\n\n</think>\n\n"
        + header(name)
    )
    request = {
        "model": MODEL,
        "stream": False,
        "raw": True,
        "prompt": raw,
        "options": dict(PARAMS, seed=seed, num_predict=96, stop=["\n", "<|im_end|>"]),
    }
    start = time.time()
    response = local("generate", request, 60)
    return {
        "request": request,
        "response": response,
        "raw": response["response"],
        "source": "ollama",
        "start": start,
        "end": time.time(),
    }


def choose(prompt, choices, seed):
    items = list(choices.items())
    random.Random(seed).shuffle(items)
    options = {str(i): {"label": k, "value": v} for i, (k, v) in enumerate(items, 1)}
    text = (
        prompt
        + "\n"
        + "\n".join(i + "　" + v["label"] for i, v in options.items())
        + "\n只回一個編號。"
    )
    reply = decide(
        {"seed": seed // 100, "turn": seed % 100, "deadline": time.time() + 45},
        {"prompt": text, "menu": options},
        "prefix",
    )
    if reply.get("error"):
        raise RuntimeError(reply["error"])
    reply["options"] = options
    return reply, options.get(reply["raw"].strip(), {}).get("value")


def inputs(selected, typ):
    choices = {
        "原始 xs，保留所有數字": "xs",
        "反轉整份原始清單": "xs.reverse",
        "去掉原始清單首項": "xs.tail",
        "去掉原始清單末項": "xs.dropLast",
    }
    if typ == "number":
        choices = {"原始筆數": "xs.length", "全部加總": "xs.sum", "固定值零": "0"}
    if typ == "optional":
        choices = {"原始首項": "xs.head?", "原始末項": "xs.getLast?", "沒有值": "none"}
    for n in selected:
        if SPECS[n][1] == typ:
            choices[n + "，" + SPECS[n][2]] = n + " xs"
    return choices


def operators(typ):
    return {
        "sequence": {
            "保持順序": "",
            "反轉次序": ".reverse",
            "去掉首項": ".tail",
            "去掉末項": ".dropLast",
        },
        "number": {"計算筆數": ".length", "全部加總": ".sum", "去掉首項再計數": ".tail.length"},
        "optional": {
            "取首項，空時 none": ".head?",
            "取末項，空時 none": ".getLast?",
            "取第二項，沒有時 none": ".tail.head?",
        },
    }[typ]


def candidate(name, selected, events, seed):
    prompt = assignment(name, selected)
    typ = SPECS[name][1]
    if not events:
        reply = generate(prompt, name, seed)
        return "free", reply, reply["raw"].strip(), None
    previous = events[-1]
    if previous["mode"] == "part" and previous["part"]:
        part = previous["part"]
        prompt += f"\n已選片段：{part}。"
        if typ == "pair":
            reply, value = choose(prompt + "選第二項。", inputs(selected, "optional"), seed)
            body = f"({part}, {value})" if value is not None else ""
        else:
            reply, value = choose(prompt + "選擇接在此清單後的操作。", operators(typ), seed)
            body = f"({part})" + value if value is not None else ""
        return "compose", reply, body, None
    body = previous["body"]
    error = previous["result"]["error"]
    prompt += f"\n上次：{header(name)} {body}\n結果：{error.splitlines()[0]}"
    if (
        previous["mode"] == "free"
        and "unexpected token ','; expected" in error
        and body.count(",") == 1
    ):
        reply, value = choose(
            prompt + "\nLean 指出逗號不合法。選取替代符號。",
            {s: s for s in (":", "=>", "=", ",")},
            seed,
        )
        return "patch", reply, body.replace(",", value, 1) if value else "", None
    if len(events) == 1:
        part_type = "number" if typ == "pair" else "sequence"
        question = "選第一項。" if typ == "pair" else "先選要處理的清單。下一輪再選對它做什麼。"
        reply, value = choose(prompt + "\n" + question, inputs(selected, part_type), seed)
        return "part", reply, "", value
    reply = generate(prompt + "\n改用另一個單行運算式。", name, seed)
    return "retry", reply, reply["raw"].strip(), None


def commit(root, trial):
    name = trial["name"]
    event = trial["events"][-1]
    card = {
        "name": name,
        "body": event["body"],
        "uses": event["result"]["uses"],
        "key": event["key"],
        "verified": True,
        "version": lean_version(),
        "meaning": SPECS[name][2],
        "shape": SPECS[name][1],
        "input": "items",
        "purpose": SPECS[name][0],
        "source": event["mode"],
    }
    folder = root / "cards"
    folder.mkdir(exist_ok=True)
    path = folder / (name + ".json")
    if path.exists() and read(path) != card:
        raise RuntimeError("A different validated definition already exists")
    write(path, card)
    trial["store"] = memory(
        root / "smem", "store", name + "Store", card["purpose"], card["shape"], fn=name
    )
    library = catalog(root)
    (root / "Abilities.lean").write_text(
        source_of({n: c["body"] for n, c in library.items()}), encoding="utf-8"
    )


def run(root, group, name):
    folder = root / group
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / (name + ".json")
    if path.exists():
        trial = read(path)
        if trial["status"] != "pending":
            return trial
    else:
        start = time.time()
        cards = catalog(root) if group != "A" else {}
        selected, operations = lookup(root, group, name, cards)
        library = dependencies(cards, selected)
        trial = {
            "name": name,
            "group": group,
            "version": lean_version(),
            "start": start,
            "selected": selected,
            "operations": operations,
            "library": library,
            "status": "pending",
            "events": [],
        }
        write(path, trial)
    if trial["version"] != lean_version():
        raise ValueError("Lean toolchain changed")
    events = trial["events"]
    while len(events) < BUDGET and not (events and events[-1]["result"]["passed"]):
        if time.time() - trial["start"] > 180:
            break
        mode, reply, body, part = candidate(name, trial["selected"], events, 4720 + len(events))
        sig = signature(name, body, trial["library"])
        previous = next((e for e in events if e["key"] == sig and e["mode"] != "part"), None)
        if mode == "part":
            result = {"passed": False, "compiled": None, "error": "待組合" if part else "無效選項"}
        elif previous:
            result = previous["result"]
        else:
            result = verify(name, body, trial["library"])
        event = {
            "mode": mode,
            "reply": reply,
            "body": body,
            "part": part,
            "result": result,
            "key": sig,
            "cached": bool(previous and mode != "part"),
            "finished": time.time(),
        }
        events.append(event)
        write(path, trial)
        print(group, name, mode, body or part, result.get("uses"), result["passed"], flush=True)
    passed = bool(events and events[-1]["result"]["passed"])
    if group == "build" and passed:
        commit(root, trial)
    trial.update(status="passed" if passed else "blocked", end=time.time())
    write(path, trial)
    return trial


def main(root, phase):
    root.mkdir(parents=True, exist_ok=True)
    model = next(m for m in local("tags")["models"] if m["name"] == MODEL)
    config = {
        "version": lean_version(),
        "model": model,
        "params": PARAMS,
        "ollama": local("version"),
        "budget": BUDGET,
        "heldout": list(EVAL),
        "tests": EXAMPLES,
        "tasks": json.loads(encode(SPECS)),
    }
    config_path = root / "plan.json"
    if config_path.exists() and read(config_path) != config:
        raise RuntimeError("Run settings changed")
    if not config_path.exists():
        write(config_path, config)
    if phase in ("all", "build"):
        for name in BUILD:
            run(root, "build", name)
    if phase in ("all", "compare"):
        for name in EVAL:
            for group in ("A", "B", "C"):
                run(root, group, name)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("folder", type=Path)
    parser.add_argument("--phase", choices=["all", "build", "compare"], default="all")
    args = parser.parse_args()
    main(args.folder, args.phase)
