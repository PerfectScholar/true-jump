"""Mine contextual actions from observable data. No simulator or answer-key access."""
from collections import defaultdict
from itertools import combinations
from pathlib import Path
import json

LABEL = {"check":"檢查", "read":"查規格", "rename":"按規格改欄名", "stop":"回報卡住"}
SOURCES = ["prefix","holdout","transfer","evolution/round0","evolution/round1",
           "evolution/round2","evolution/switches"]


def observations(state, card):
    # Only the current public values. Do not give the learner candidate strings.
    values = {"目前欄名": state["field"], "已查欄名":state["facts"].get(state["spec"])}
    flags = {"本版被拒":card["visible_failed"], "上次無效":state["last"]=="invalid",
             "多輪沒進展":state["idle"]>=3}
    for name, value in values.items():
        flags[name+"有值"] = value is not None
    for a,b in combinations(values,2):
        known = values[a] is not None and values[b] is not None
        flags[a+"等於"+b] = known and values[a]==values[b]
        flags[a+"不同於"+b] = known and values[a]!=values[b]
    actions = {action.split(":")[0] for action in card["menu"].values()}
    for op, label in LABEL.items():
        flags["可"+label] = op in actions
    return flags


def examples(paths):
    for path in paths:
        by_task = defaultdict(list)
        for line in Path(path).read_text("utf-8").splitlines():
            event = json.loads(line)
            by_task[event["before"]["task"]].append(event)
        for task, events in by_task.items():
            terminal = events[-1]["after"]["status"]
            if terminal not in ("success","budget","stalled","model_stop"):
                continue
            for i,event in enumerate(events):
                if not event["action"] or event["reply"]["source"]!="ollama":
                    continue
                action = event["action"].split(":")[0]
                if action not in LABEL:
                    continue
                remaining = len(events)-i
                yield dict(flags=observations(event["before"], event["card"]),
                           action=action,won=terminal=="success",remaining=remaining,
                           ref=f"{path}:{task}:{i+1}")


def leaf(rows, discount, stratified=True):
    stats = {}
    for action in sorted(LABEL):
        chosen = [r for r in rows if r["action"]==action]
        if not chosen:
            continue
        wins = [r for r in chosen if r["won"]]
        def value(sample):
            return sum(discount**(r["remaining"]-1) for r in sample if r["won"])/(len(sample)+4)
        score = value(chosen)
        if stratified:
            # Weight each observed context by its frequency among all decisions,
            # so a tool tried only in easy cases cannot dominate the whole node.
            samples = defaultdict(list)
            for row in rows:
                samples[tuple(sorted(row["flags"].items()))].append(row)
            score = sum(len(cell)*value([r for r in cell if r["action"]==action])
                        for cell in samples.values())/len(rows)
        stats[action] = dict(n=len(chosen),success=len(wins),
                             immediate=sum(r["remaining"]==1 for r in wins),
                             value=round(score,6))
    eligible = [op for op,row in stats.items() if row["n"]>=10 and row["success"]>=3]
    best = max(eligible,key=lambda op:stats[op]["value"],default=None)
    return dict(op=best,stats=stats,n=len(rows))


def quality(node):
    return node["n"]*node["stats"][node["op"]]["value"] if node["op"] else 0


def learn(rows, depth=0, discount=0.65, stratified=True):
    # Fit a short policy tree. Compare actions by observed discounted completion.
    node = leaf(rows,discount,stratified)
    if depth>=3:
        return node
    best = None
    for feature in sorted(rows[0]["flags"]):
        yes = [r for r in rows if r["flags"][feature]]
        no = [r for r in rows if not r["flags"][feature]]
        if min(len(yes),len(no))<30:
            continue
        gain = quality(leaf(yes,discount,stratified))+quality(leaf(no,discount,stratified))-quality(node)
        if gain > max(1.0,node["n"]*0.006) and (not best or gain>best[0]):
            best = gain,feature,yes,no
    if best:
        gain,feature,yes,no=best
        node.update(condition=feature,gain=round(gain,4),
                    yes=learn(yes,depth+1,discount,stratified),no=learn(no,depth+1,discount,stratified))
    return node


def predict(tree, flags):
    path = []
    while "condition" in tree:
        condition = tree["condition"]
        value = flags[condition]
        path.append([condition,value])
        tree = tree["yes" if value else "no"]
    return path,tree


def inspect_tree(tree):
    if "condition" in tree:
        return [tree["condition"],inspect_tree(tree["yes"]),inspect_tree(tree["no"])]
    return tree["op"]


def present(state, card, policy):
    flags = observations(state,card)
    path,node = predict(policy["tree"],flags)
    op = node["op"]
    offered = {a.split(":")[0] for a in card["menu"].values()}
    log = dict(path=path,op=op,added="")
    if not op or op not in offered:
        return card,log
    style = policy["wording"]
    if style=="observe":
        return card,log
    if style=="evidence":
        stats = node["stats"][op]
        extra = f"過去類似情況：選「{LABEL[op]}」後，{stats['n']} 次有 {stats['success']} 次最後完成。"
    elif style=="suggest":
        extra = "依過去結果，本輪建議："+LABEL[op]+"。"
    elif style=="neutral":
        extra = "這一輪請依目前情況選擇。"
    else:
        raise ValueError(style)
    log["added"] = extra
    return dict(card,prompt=card["prompt"].replace("本輪可選：",extra+"\n本輪可選：")),log
