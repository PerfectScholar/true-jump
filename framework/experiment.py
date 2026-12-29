import argparse
import json
import platform
import random
import sqlite3
import time
import urllib.request
from pathlib import Path
from room import Room, initial, render, encode

MODEL = "qwen3:4b"
PARAMS = dict(num_ctx=4096, num_predict=16, temperature=0.6, top_k=20, top_p=0.95)


def local(method, data=None, timeout=30):
    payload = encode(data).encode() if data else None
    req = urllib.request.Request("http://127.0.0.1:11434/api/"+method, data=payload,
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as response:
        return json.load(response)


def decide(s, card, mode):
    options = dict(PARAMS, seed=s["seed"]*100+s["turn"])
    if "output_budget" in s:
        options["num_predict"] = s["output_budget"]
    request = dict(model=MODEL, stream=False, think=False, options=options,
                   messages=[dict(role="user", content=card["prompt"])])
    if mode in ("direct", "prefix", "structure"):
        prompt = "<|im_start|>user\n"+card["prompt"]+"<|im_end|>\n<|im_start|>assistant\n<think>\n\n</think>\n\n"
        if mode == "prefix":
            prompt += "我選擇的編號是："
        request = dict(model=MODEL, stream=False, raw=True, options=options, prompt=prompt)
    if mode in ("number", "prefix"):
        request["format"] = {"type":"integer", "enum":[int(i) for i in card["menu"]]}
    if mode == "structure":
        request["format"] = card["schema"]
    reply = dict(source="ollama", request=request, raw="", start=time.time())
    try:
        endpoint = "generate" if request.get("raw") else "chat"
        response = local(endpoint, request, max(.1, min(45, s["deadline"]-time.time())))
        reply.update(response=response)
        reply["raw"] = response["response"] if endpoint == "generate" else response["message"]["content"]
    except Exception as exc:
        reply["error"] = repr(exc)
    reply["end"] = time.time()
    return reply


def cases(holdout):
    names = ["lots","pieces","volume","batch","stock","units"] if holdout else [
        "quantity","count","amount","total","number","size"]
    rng = random.Random(2871 if holdout else 1274)
    for i in range(12):
        choices = [names[i%6], names[(i+1+i//6)%6]]
        answer = choices[0]
        rng.shuffle(choices)
        yield i, choices, answer, rng.randrange(10000,90000)


def transfer_cases():
    rng = random.Random(99184)
    names = ["n"+str(i) for i in rng.sample(range(100,999),24)]
    for i in range(12):
        pair = names[2*i:2*i+2]
        for j in range(2):
            yield 2*i+j, pair, pair[j], rng.randrange(10000,90000)


def run(path, holdout=False, mode="prefix", transfer=False):
    path.mkdir(parents=True, exist_ok=True)
    config = path/"environment.json"
    model = next(m for m in local("tags")["models"] if m["name"] == MODEL)
    info = dict(python=platform.python_version(), sqlite=sqlite3.sqlite_version,
                ollama=local("version"), model=model, params=PARAMS, holdout=holdout,
                template=local("show", {"model": MODEL})["template"])
    if mode != "chat":
        info["mode"] = mode
    if transfer:
        info["transfer"] = True
    if config.exists() and json.loads(config.read_text("utf-8")) != info:
        raise RuntimeError("Run configuration changed. Choose a new directory.")
    config.write_text(encode(info), encoding="utf-8")
    groups = ("B","E","D","F") if holdout else ("A","B","C","D")
    if transfer:
        groups = ("B","E","G")
    for i, choices, answer, seed in transfer_cases() if transfer else cases(holdout):
        for group in groups:
            task = f"{i:02d}-{group}"
            start = initial(task, group, choices, answer, seed)
            room = Room(path/(task+".db"), start)
            if room.pending():
                room.finish()
            while (s := room.observe())["status"] == "active":
                card = render(s)
                reply = decide(s, card, mode) if time.time()<s["deadline"] else dict(source="deadline",raw="")
                event = room.dispatch(card, reply)
                if reply.get("error"):
                    print(reply["error"], flush=True)
                print(task, s["turn"]+1, event["action"], event["result"], flush=True)
            room.db.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("path", type=Path)
    cohort = parser.add_mutually_exclusive_group()
    cohort.add_argument("--holdout", action="store_true")
    cohort.add_argument("--transfer", action="store_true")
    parser.add_argument("--mode", choices=["chat", "direct", "number", "prefix"], default="prefix")
    args = parser.parse_args()
    run(args.path, args.holdout, args.mode, args.transfer)
