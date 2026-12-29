"""Learn a conditional message from local traces, then validate on sealed tasks."""
import argparse
import hashlib
import json
from pathlib import Path
import random
import time
from advice import SOURCES, examples, learn, present, inspect_tree
from evolve import make_cases, priority
from experiment import decide, MODEL, PARAMS, local
from learn_menu import write
from refine import read, promote
from report import measure
from room import Room, initial, render, encode
from collections import Counter
import csv


def freeze(file, value):
    if file.exists():
        if read(file)!=value:
            raise ValueError(f"{file} differs from stored run. Choose a new directory.")
    else:
        write(file,value)


def datasets():
    return {stage:make_cases(seed,n,2,a)+make_cases(seed+1,n,4,b)
            for stage,seed,n,a,b in [
                ("screen",391002,3,"sa","sb"),
                ("gate",393002,6,"ga","gb"),
                ("final",395002,10,"fa","fb")]}


def get_policy(group, wording, tree, digest):
    return dict(task="shipping",model=MODEL,digest=digest,group=group,
                wording=wording,tree=tree,features=None)


def perform(path, case, policy):
    start = initial(path.stem,policy["group"],case["choices"],case["answer"],case["seed"],
                    style=policy)
    room = Room(path,start)
    try:
        if room.observe()["style"]!=policy:
            raise ValueError("Mismatched policy")
        if room.pending():
            room.finish()
        while (s:=room.observe())["status"]=="active":
            card = render(s)
            shown, reason = present(s,card,policy)
            if time.time()<s["deadline"]:
                reply = decide(s,shown,"prefix")
            else:
                reply = dict(source="deadline",raw="")
            reply.update(presented=shown,advice=reason)
            room.dispatch(card,reply)
        if s["status"] not in ("success","budget","model_stop","stalled"):
            raise RuntimeError(f"{path}: {s['status']}. Infrastructure issue.")
    finally:
        room.db.close()


def compare(root, cases, arms):
    root.mkdir(exist_ok=True)
    for i,case in enumerate(cases):
        order = sorted(arms)
        random.Random(case["seed"]).shuffle(order)
        for name in order:
            perform(root/f"{i:02d}-{name}.db",case,arms[name])
    totals = {name:Counter() for name in arms}
    with (root/"trace.jsonl").open("w",encoding="utf-8") as trace, (root/"cost.csv").open("w",encoding="utf-8-sig",newline="") as cost:
        writer = None
        for db in sorted(root.glob("*.db")):
            name = db.stem.split("-")[1]
            s,row = measure(db,trace)
            if writer is None:
                writer = csv.DictWriter(cost,fieldnames=["task","status",*sorted(row)])
                writer.writeheader()
            writer.writerow(dict(row,task=db.stem,status=s["status"]))
            totals[name].update(row)
    for name,row in totals.items():
        assert row["tasks"]==len(cases) and row["rerun"]==0
        row["seconds"]=round(row["seconds"],3)
        print(root.name,name,row["success"],row["calls"],row["input"],flush=True)
    write(root/"summary.json",totals)
    return totals


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main(root):
    root.mkdir(exist_ok=True,parents=True)
    paths = [Path(n)/"trace.jsonl" for n in SOURCES]
    model = next(m for m in local("tags")["models"] if m["name"]==MODEL)
    cases = datasets()
    freeze(root/"plan.json",dict(cases=cases,model=model,ollama=local("version"),params=PARAMS,
          code={str(p):digest(p) for p in map(Path,["advice.py","discovery.py","room.py","experiment.py"])},
          sources={str(p):digest(p) for p in paths}))
    rows = list(examples(paths))
    if not rows:
        raise ValueError("No local decisions available")
    tree = learn(rows)
    pooled = learn(rows,stratified=False)
    freeze(root/"pooled.json",pooled)
    freeze(root/"tree.json",tree)
    print("Learned",inspect_tree(tree),flush=True)
    def policy(group,wording="observe",model_tree=tree):
        return get_policy(group,wording,model_tree,model["digest"])
    arms = dict(G=policy("G"),neutral=policy("G","neutral"),pooled=policy("G","suggest",pooled),
                evidence=policy("G","evidence"),suggest=policy("G","suggest"))
    screening = compare(root/"screen",cases["screen"],arms)
    best = min(["suggest","evidence"],key=lambda name:priority(screening[name]))
    freeze(root/"candidate.json",arms[best])
    matched = dict(G=arms["G"],candidate=arms[best])
    scores = compare(root/"gate",cases["gate"],matched)
    chosen = promote(scores,"candidate")
    freeze(root/"deploy.json",matched[chosen])
    freeze(root/"decision.json",dict(wording=best,chosen=chosen))
    print("Frozen",best,chosen,flush=True)
    final = dict(matched,B=policy("B"),assisted=policy("B",best),neutral=arms["neutral"])
    compare(root/"final",cases["final"],final)


if __name__=="__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("folder",type=Path)
    main(parser.parse_args().folder)
