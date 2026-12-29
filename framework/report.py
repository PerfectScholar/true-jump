"""Recompute every count from the recorded model and controller events."""
import csv
import sys
from collections import Counter
from pathlib import Path
from room import Room, encode, key, render


def measure(path, trace):
    room = Room(path)
    state = room.observe()
    events = room.events()
    room.db.close()
    known = set()
    row = Counter()
    for event in events:
        assert event["card"] == render(event["before"])
        trace.write(encode(event)+"\n")
        reply = event["reply"]
        response = reply.get("response", {})
        row["calls"] += int(reply["source"]=="ollama")
        row["input"] += response.get("prompt_eval_count",0)
        row["output"] += response.get("eval_count",0)
        row["tools"] += len(event["attempts"])
        row["visible"] += event["card"]["visible_failed"]
        row["reselected"] += event["repeat"]
        row["blocked_repeat"] += event["intercepted"] and event["repeat"]
        row["cached"] += event["result"] == "cache"
        row["invalid"] += event["result"] == "invalid"
        row["length"] += response.get("done_reason") == "length"
        row["one"] += reply["raw"].strip() == "1"
        row["seconds"] += event["finished"] - reply.get("start",event["started"])
        if event["action"] == "check":
            k = key(event["before"])
            for attempt in event["attempts"]:
                row["rerun"] += k in known
                if attempt["result"] == "E422 missing required field":
                    known.add(k)
    row["rerun"] += 0
    row["tasks"] = 1
    row["success"] = int(state["status"]=="success")
    row["failed_check"] = int(bool(known))
    row["recovered"] = row["failed_check"] * row["success"]
    row["seconds"] = round(row["seconds"], 3)
    return state, row


def summarize(root):
    totals = {}
    reasons = {}
    with (root/"trace.jsonl").open("w",encoding="utf-8") as trace, (root/"cost.csv").open("w",encoding="utf-8-sig",newline="") as cost:
        writer = None
        for db in sorted(root.glob("*.db")):
            s, row = measure(db,trace)
            group = s["group"]
            totals.setdefault(group,Counter()).update(row)
            reasons.setdefault(group,Counter())[s["status"]] += 1
            if not writer:
                writer = csv.writer(cost)
                writer.writerow(["task","status",*sorted(row)])
            writer.writerow([s["task"],s["status"],*(row[k] for k in sorted(row))])
    for group, row in totals.items():
        row["seconds"] = round(row["seconds"],3)
        print(root,group,*(row[k] for k in "success reselected visible rerun recovered failed_check calls one invalid length cached tools".split()),dict(reasons[group]))
    (root/"summary.json").write_text(encode(dict(totals=totals,status=reasons)),encoding="utf-8")


if __name__ == "__main__":
    for folder in sys.argv[1:]:
        summarize(Path(folder))
