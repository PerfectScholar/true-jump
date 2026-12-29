"""Compare one-bit neighbours and retain G unless a candidate earns promotion."""
from pathlib import Path
import argparse
import json
from evolve import compare, make_cases, priority, SEED
from learn_menu import write
from room import components


def read(path):
    return json.loads(path.read_text("utf-8"))


def promote(scores, challenger):
    a, b = scores[challenger], scores["G"]
    if a["reselected"] > b["reselected"] or a["rerun"]:
        return "G"
    if a["success"] > b["success"]:
        return challenger
    if a["success"] == b["success"] and a["calls"] < b["calls"] and a["input"] <= b["input"]:
        return challenger
    return "G"


def main(root):
    winner = read(root/"policy.json")
    base = winner["group"]
    scores = read(root/"switches/summary.json")["totals"]
    scores[base] = read(root/"round2/summary.json")["totals"][base]
    challenger = min(scores,key=lambda g:priority(scores[g]))
    gate = make_cases(SEED+300,8,2,"g")+make_cases(SEED+301,8,4,"h")
    final = make_cases(SEED+401,8,2,"j")+make_cases(SEED+402,8,4,"u")
    plan = dict(challenger=challenger,initial=base,gate=gate,final=final)
    path = root/"refine.json"
    if path.exists() and read(path)!=plan:
        raise ValueError("Plan changed")
    write(path,plan)
    pair = ["G",challenger]
    results = compare(root/"gate",pair,gate)
    chosen = promote(results,challenger)
    deployment = dict(winner,group=chosen,features=components(chosen),stage="gate")
    policy = root/"deploy.json"
    if policy.exists() and read(policy)!=deployment:
        raise ValueError("Frozen deployment differs")
    if not policy.exists():
        write(policy,deployment)
    print("Frozen deployment",chosen,flush=True)
    compare(root/"final",pair,final)


if __name__=="__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("root",type=Path)
    main(parser.parse_args().root)
