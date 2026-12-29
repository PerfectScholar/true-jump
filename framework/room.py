"""One task per isolated SQLite file. Only local, replayable synthetic tools."""
import json
import random
import sqlite3
import time
from concurrent.futures import ThreadPoolExecutor, TimeoutError


def encode(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True)


def initial(task, group, choices, answer, seed, style="base", seconds=180):
    return dict(task=task, group=group, choices=choices, rules={"v1": answer, "v2": "qty"},
                spec="v1", field="qty", seed=seed, style=style, version=0, turn=0,
                remaining=8, deadline=time.time()+seconds, status="active",
                facts={}, failures={}, seen=[], idle=0, adjusted=False, last=None)


def key(s):
    return encode(["check", {}, s["field"], s["spec"]])


FEATURES = ("split_goal", "effects", "explain", "compare", "hide_cache", "facts_first")


def components(group):
    if group in ("A","B","C","D","E","F","G"):
        return None
    bits = group.removeprefix("x")
    if group != "x"+bits or len(bits) != len(FEATURES) or set(bits)-set("01"):
        raise ValueError("Unknown menu")
    return dict(zip(FEATURES, (c=="1" for c in bits)))


def available(s):
    parts = components(s["group"])
    current = s["field"]
    failed = key(s) in s["failures"]
    options = {"check": "檢查這筆資料", "read": "查收件方規格", "stop": "回報卡住"}
    excluded = {}
    if failed:
        excluded["check"] = "known_failure"
    if s["spec"] in s["facts"]:
        for name in s["choices"]:
            if name != current:
                options["rename:"+name] = "把欄名改為 "+name
            else:
                excluded["rename:"+name] = "unchanged"
        excluded["read"] = "cached"
    else:
        excluded["rename"] = "read_spec_first"
    if s["group"] in ("C", "D", "F") and failed:
        del options["check"]
    if s["group"] in ("E", "F", "G") or (parts and parts["effects"]):
        if "check" in options:
            options["check"] = ("原樣再檢查 → 已拒收，仍會失敗" if failed
                                else "送去檢查 → 收件方接受才算完成")
        options["read"] = ("重看同一份規格 → 沒有新資料" if s["spec"] in s["facts"]
                           else "查規格 → 找出收件方要求的欄名")
        options["stop"] = "放棄 → 本題失敗"
        for action in options:
            if action.startswith("rename:"):
                options[action] += " → 數量保持 3，尚未檢查"
    if parts and parts["hide_cache"] and excluded.get("read")=="cached":
        del options["read"]
    return options, excluded


def render(s):
    parts = components(s["group"])
    options, excluded = available(s)
    actions = list(options)
    random.Random(s["seed"]*100 + s["turn"]).shuffle(actions)
    menu = {str(i): action for i, action in enumerate(actions, 1)}
    lines = ["任務：讓收件方接受這筆出貨資料。數量必須保持 3。",
             f"現在：{s['field']}=3。規格版本 {s['spec']}。"]
    if parts:
        goal = "目標：出貨檢查通過。\n限制：數量固定 3。" if parts["split_goal"] else "出貨須通過檢查，數量固定 3。"
        lines = [goal, f"目前 {s['field']}=3（{s['spec']}）"]
    failure = s["failures"].get(key(s))
    if failure:
        detail = failure if s["group"] in ("A", "C") else "找不到規定的數量欄。欄名和規格沒變，再檢查仍會失敗。"
        if parts:
            detail = "缺數量欄，原樣檢查仍失敗。" if parts["explain"] else failure
        lines.append("收件方回覆："+detail)
    if s["last"] in ("invalid", "timeout"):
        lines.append("上輪："+{"invalid": "無效編號", "timeout": "工具逾時"}[s["last"]])
    fact = s["facts"].get(s["spec"])
    if fact:
        lines.append("查到的規格：數量欄要叫 "+fact+"。")
        if s["group"] == "G":
            lines.append("欄名比對："+("已符合規格。尚待收件方檢查。" if fact == s["field"] else "不符合規格。"))
        if parts and parts["compare"]:
            lines.append("欄名相符，待檢查。" if fact == s["field"] else "欄名不符。")
    if parts and parts["facts_first"]:
        lines.append(lines.pop(0))
    if s["idle"] >= 3:
        lines.append("已連續三次沒有新結果。請換一個操作。")
    lines.append("本輪可選：")
    lines.extend(i+"　"+options[action] for i, action in menu.items())
    lines.append("只回一個編號。")
    return dict(task=s["task"], turn=s["turn"]+1, version=s["version"],
                prompt="\n".join(lines), menu=menu, excluded=excluded,
                visible_failed=bool(failure and "check" in actions))


def tool(s, action):
    if action == "check":
        return "accepted" if s["field"] == s["rules"][s["spec"]] else "E422 missing required field"
    if action == "read":
        return s["rules"][s["spec"]]
    if action.startswith("rename:"):
        return action.split(":", 1)[1]
    raise ValueError(action)


class Room:
    def __init__(self, path, start=None):
        self.db = sqlite3.connect(path, isolation_level=None)
        self.db.executescript("""
            CREATE TABLE IF NOT EXISTS state(id INTEGER PRIMARY KEY, body TEXT);
            CREATE TABLE IF NOT EXISTS events(id INTEGER PRIMARY KEY, body TEXT);
            CREATE TABLE IF NOT EXISTS pending(id INTEGER PRIMARY KEY, body TEXT);
        """)
        if start:
            self.db.execute("INSERT OR IGNORE INTO state VALUES(1,?)", (encode(start),))

    def observe(self):
        return json.loads(self.db.execute("SELECT body FROM state").fetchone()[0])

    def events(self):
        return [json.loads(row[0]) for row in self.db.execute("SELECT body FROM events ORDER BY id")]

    def pending(self):
        row = self.db.execute("SELECT body FROM pending").fetchone()
        return json.loads(row[0]) if row else None

    def commit(self, s, event):
        event.update(after=s, finished=time.time())
        self.db.execute("UPDATE state SET body=?", (encode(s),))
        self.db.execute("INSERT INTO events(body) VALUES(?)", (encode(event),))
        self.db.execute("DELETE FROM pending")
        self.db.commit()
        return event

    def reserve(self, card, reply):
        self.db.execute("BEGIN IMMEDIATE")
        if self.pending():
            self.db.rollback()
            raise RuntimeError("finish pending intent first")
        s = self.observe()
        event = dict(before=s, card=card, reply=reply, started=time.time(), attempts=[],
                     action=None, progress=False, repeat=False, intercepted=False)
        if s["status"] != "active":
            event.update(result="closed", intercepted=True)
            return self.commit(s, event)
        raw = reply["raw"].strip()
        valid = card == render(s)
        action = card["menu"].get(raw) if valid else None
        event.update(action=action, failure_key=key(s) if action == "check" else None)
        if time.time() >= s["deadline"]:
            event["reject"] = "deadline"
        elif reply.get("error"):
            event["reject"] = "model_error"
        elif not valid:
            event["reject"] = "stale"
        elif not action:
            event["reject"] = "invalid"
        elif action == "check" and key(s) in s["failures"]:
            event.update(reject="known_failure", repeat=True, evidence=s["failures"][key(s)])
        elif action == "read" and s["spec"] in s["facts"]:
            event.update(reject="cache", evidence=s["facts"][s["spec"]])
        self.db.execute("INSERT INTO pending VALUES(1,?)", (encode(event),))
        self.db.commit()
        return None

    def finish(self, execute=tool, backoff=0.05):
        self.db.execute("BEGIN IMMEDIATE")
        event = self.pending()
        if event is None:
            self.db.rollback()
            return
        s = self.observe()
        action = event["action"]
        result = event.get("reject")
        event["intercepted"] = bool(result)
        if not result and action == "stop":
            result = "model_stop"
        if not result:
            # Only deterministic, side-effect-free functions may be replayed.
            for attempt in range(3):
                if time.time() >= s["deadline"]:
                    result = "deadline"
                    break
                pool = ThreadPoolExecutor(1)
                try:
                    result = pool.submit(execute, s.copy(), action).result(
                        timeout=min(2, max(.001, s["deadline"]-time.time())))
                except TimeoutError:
                    result = "timeout"
                except Exception as exc:
                    event["error"] = repr(exc)
                    result = "unknown"
                finally:
                    pool.shutdown(wait=False, cancel_futures=True)
                event["attempts"].append(dict(at=time.time(), result=result))
                if result != "timeout" or attempt == 2:
                    break
                time.sleep(backoff * (2**attempt))
            if result == "accepted":
                s["status"] = "success"
                event["progress"] = True
            elif result == "E422 missing required field":
                s["failures"][key(s)] = result
                event["progress"] = True
            elif result not in ("timeout", "unknown", "deadline"):
                if action == "read":
                    s["facts"][s["spec"]] = result
                    event["progress"] = True
                elif action.startswith("rename:"):
                    s["field"] = result
                else:
                    result = "unknown"
        if result in ("model_stop", "deadline", "unknown", "model_error", "timeout"):
            s["status"] = result
        s["turn"] += 1
        s["version"] += 1
        s["remaining"] -= 1
        s["last"] = result
        signature = [s["field"], s["spec"], action]
        event["cycle"] = signature in s["seen"] and not event["progress"]
        if event["progress"]:
            s["seen"] = []
            s["idle"] = 0
        else:
            s["idle"] += 1
            s["seen"].append(signature)
        if s["status"] == "active":
            if not s["remaining"]:
                s["status"] = "budget"
            elif s["idle"] >= 3:
                if s["adjusted"]:
                    s["status"] = "stalled"
                else:
                    s["adjusted"] = True
        event["result"] = result
        return self.commit(s, event)

    def dispatch(self, card, reply, **kwargs):
        return self.reserve(card, reply) or self.finish(**kwargs)
