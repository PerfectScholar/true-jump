"""Train on isolated synthetic copies, then freeze one menu for new tasks."""
import argparse
import json
import random
import time
from pathlib import Path
from experiment import MODEL, PARAMS, decide, local
from report import summarize
from room import Room, initial, render, encode

MENUS = ("B","E","G")


def write(path, data):
    temporary = path.with_suffix(".tmp")
    temporary.write_text(encode(data),encoding="utf-8")
    temporary.replace(path)


def cohort(n, seed, prefix):
    rng = random.Random(seed)
    names = rng.sample(range(1000,10000),2*n)
    for i in range(n):
        choices = [prefix+str(x) for x in names[2*i:2*i+2]]
        answer = choices[i%2]
        order = list(MENUS)
        rng.shuffle(order)
        yield i, choices, answer, rng.randrange(100000,900000), order


def attempt(folder, task, menu, choices, answer, seed):
    start = initial(task, menu, choices, answer, seed)
    room = Room(folder/(task+".db"),start)
    try:
        if room.pending():
            room.finish()
        while (s:=room.observe())["status"]=="active":
            card = render(s)
            if time.time()<s["deadline"]:
                reply = decide(s,card,"prefix")
            else:
                reply = dict(source="deadline",raw="")
            room.dispatch(card,reply)
        if s["status"] in ("model_error","deadline","unknown"):
            raise RuntimeError(f"{task}: {s['status']}, cannot rank using an infrastructure failure")
        return {"won":int(s["status"]=="success"),"calls":s["turn"],
                "repeats":sum(e["repeat"] for e in room.events())}
    finally:
        room.db.close()


def rank(scores):
    def score(group):
        row = scores[group]
        return row["won"], -row["repeats"], -row["calls"]
    return max(scores, key=score)


def evaluate(folder, tasks, selected=None):
    folder.mkdir(exist_ok=True)
    scores = {m:dict(won=0,calls=0,repeats=0) for m in MENUS}
    history = []
    for i, choices, answer, seed, order in tasks:
        for m in order:
            task = f"{i:02d}-{m}"
            outcome = attempt(folder,task,m,choices,answer,seed)
            for k,v in outcome.items():
                scores[m][k] += v
        history.append(dict(pairs=i+1,order=order,scores=json.loads(encode(scores)),
                            selection=selected or rank(scores)))
        write(folder/"history.json",history)
    summarize(folder)
    return scores


def main(root):
    root.mkdir(exist_ok=True, parents=True)
    model = next(m for m in local("tags")["models"] if m["name"]==MODEL)
    config = dict(digest=model["digest"], model=MODEL, options=PARAMS,
                  ollama=local("version"), mode="prefix", menus=list(MENUS),
                  calibration=[10,82503,"k"], validation=[16,28641,"z"])
    config_path = root/"config.json"
    if config_path.exists() and json.loads(config_path.read_text("utf-8"))!=config:
        raise RuntimeError("Configuration changed, use a new directory")
    write(config_path,config)
    policy_path = root/"policy.json"
    if not policy_path.exists():
        scores = evaluate(root/"calibration",cohort(*config["calibration"]))
        write(policy_path,dict(group=rank(scores),training=scores,model=MODEL,
                               digest=model["digest"],task="shipping"))
    policy = json.loads(policy_path.read_text("utf-8"))
    selected = policy["group"]
    print("Frozen choice",selected,flush=True)
    scores = evaluate(root/"validation",cohort(*config["validation"]),selected)
    print("Chosen menu",selected,scores[selected],flush=True)


if __name__=="__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("folder",type=Path)
    main(parser.parse_args().folder)
