"""Compose menus, test them on paired synthetic copies, mutate survivors, freeze."""
import argparse
import hashlib
import json
from pathlib import Path
import random
from experiment import MODEL, PARAMS, local
from learn_menu import attempt, write
from room import FEATURES, components, encode
from report import summarize

SEED = 728413
STAGES = [(3, 2), (5, 2), (8, 2)]


def flip(code, position):
    bits = list(code[1:])
    bits[position] = "1" if bits[position]=="0" else "0"
    return "x"+"".join(bits)


def spawn(parents, used, rng):
    children = {}
    for parent in parents:
        indices = list(range(len(FEATURES)))
        rng.shuffle(indices)
        for i in indices:
            child = flip(parent, i)
            if child not in used:
                children[child] = dict(parent=parent,changed=FEATURES[i])
                used.add(child)
                break
    return children


def make_cases(seed, count, width, prefix):
    rng = random.Random(seed)
    names = rng.sample(range(10000,99999),count*width)
    result = []
    for i in range(count):
        fields = [prefix+str(v) for v in names[i*width:(i+1)*width]]
        result.append(dict(choices=fields,answer=fields[rng.randrange(width)],
                           seed=rng.randrange(10000,990000)))
    return result


def priority(row):
    return (-row["success"],row["reselected"],row["calls"],row["input"]+row["output"])


def compare(folder, menus, cases):
    folder.mkdir(exist_ok=True)
    for i, case in enumerate(cases):
        order = list(menus)
        random.Random(case["seed"]).shuffle(order)
        for group in order:
            attempt(folder, f"{i:02d}-{group}", group, **case)
    summarize(folder)
    totals = json.loads((folder/"summary.json").read_text("utf-8"))["totals"]
    assert set(totals)==set(menus)
    assert all(r["tasks"]==len(cases) and r["rerun"]==0 for r in totals.values())
    return totals


def main(root):
    root.mkdir(parents=True,exist_ok=True)
    rng = random.Random(SEED)
    model = next(m for m in local("tags")["models"] if m["name"]==MODEL)
    datasets = {f"round{i}":make_cases(SEED+i,n,width,f"r{i}_")
                for i,(n,width) in enumerate(STAGES)}
    datasets["test"] = make_cases(SEED+111,16,2,"w")
    datasets["wide"] = make_cases(SEED+222,12,4,"v")
    config = dict(seed=SEED,model=MODEL,digest=model["digest"],settings=PARAMS,
                  features=list(FEATURES),ollama=local("version"),cases=datasets)
    config["code"] = {f:hashlib.sha256(Path(f).read_bytes()).hexdigest()
                      for f in ["room.py","experiment.py","learn_menu.py","evolve.py","report.py"]}
    plan = root/"plan.json"
    if plan.exists() and json.loads(plan.read_text("utf-8"))!=config:
        raise RuntimeError("Run changed. Start a new directory.")
    if not plan.exists():
        write(plan,config)
    policy = root/"policy.json"
    if not policy.exists():
        candidates = ["x"+format(n,"06b") for n in rng.sample(range(64),8)]
        used = set(candidates)
        history = []
        for i, keep in enumerate([3,2,1]):
            stage = f"round{i}"
            totals = compare(root/stage,candidates,datasets[stage])
            ranked = sorted(candidates,key=lambda m:priority(totals[m]))
            survivors = ranked[:keep]
            children = spawn(survivors,used,rng) if i==0 else {}
            history.append(dict(stage=stage,order=ranked,stats=totals,
                                survivors=survivors,children=children))
            write(root/"search.json",history)
            candidates = survivors+list(children)
        winner = survivors[0]
        write(policy,dict(model=MODEL,digest=model["digest"],group=winner,task="shipping",
                          features=components(winner),stage=stage))
    winner = json.loads(policy.read_text("utf-8"))["group"]
    print("Frozen",winner,components(winner),flush=True)
    for stage in ("test","wide"):
        compare(root/stage,[winner,"G"],datasets[stage])
    # Replay one switch at a time on calibration cases only, after freezing.
    variants = [flip(winner,i) for i in range(len(FEATURES))]
    compare(root/"switches",variants,datasets["round2"])


if __name__=="__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("root",type=Path)
    main(parser.parse_args().root)
