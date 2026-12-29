"""One process per task, fresh model request per candidate. Only pure list expressions."""
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import time
from experiment import MODEL, PARAMS, local
from room import encode

LEAN = Path(os.environ.get("LEAN_EXE") or "lean")
TASKS = {
    "keepValid": ("List Nat", "刪掉所有 0，保留其他料號的順序和重複值", "[7,7,2]"),
    "countValid": ("Nat","計算非零料號筆數，重複也算", "3"),
    "firstValid": ("Option Nat", "取第一個非零料號，沒有時回傳 none", "some 7"),
}
CASES = [[], [0], [0,0], [4], [0,7,7,2], [0,3,0,3,0], [9,0,0], [0,0,8,4]]
WORDS = set("xs fun x n y a b v i z k p m t List Nat decide filter length head? find? countP isEmpty none some dropWhile keepValid countValid".split())
TOKEN = re.compile(r"[A-Za-z]+\??|=>|!=|==|≠|≥|≤|[0-9]|[⟨⟩·(), .:<>＝=λ→\[\]+-]")
FLAGS = ["-j1"]
ROOT = Path(os.environ.get("LEAN_RUN", "lean"))


def allowed(body, old):
    if not body or len(body)>180 or "\n" in body or "--" in body or TOKEN.sub("",body):
        return False
    words = set(re.findall(r"[A-Za-z]+\??",body))
    return words <= WORDS and (words & TASKS.keys()) <= old.keys()


def run_lean(source):
    with tempfile.TemporaryDirectory() as folder:
        Path(folder,"Trial.lean").write_text(source,encoding="utf-8")
        return subprocess.run([str(LEAN),*FLAGS,"Trial.lean"],cwd=folder,
                              capture_output=True,timeout=20,encoding="utf-8")


def verify(source, name):
    exprs = [f"{name} {xs}" for xs in CASES]
    run = run_lean(source+"\n#print "+name+"\n#eval ["+", ".join(exprs)+"]\n")
    text = run.stdout+run.stderr
    result = dict(compiled=run.returncode==0,log=text,passed=False)
    if run.returncode:
        result["error"] = text[:360]
        return result
    valid = [[x for x in xs if x] for xs in CASES]
    if name=="keepValid":
        wanted = [str(xs) for xs in valid]
    elif name=="countValid":
        wanted = [str(len(xs)) for xs in valid]
    else:
        wanted = ["some "+str(xs[0]) if xs else "none" for xs in valid]
    result["expected"] = "["+", ".join(wanted)+"]"
    result["actual"] = run.stdout.strip().splitlines()[-1]
    result["passed"] = result["actual"]==result["expected"]
    if not result["passed"]:
        result["error"] = "功能測試失敗。輸入 "+str(CASES)+"，輸出 "+result["actual"]
        if name=="countValid" and "--example" in sys.argv:
            outputs = json.loads(result["actual"])
            for xs,got,target in zip(CASES,outputs,wanted):
                if str(got)!=target:
                    result["error"] = f"測試失敗。輸入 {xs}，你算出 {got}，正確是 {target}。"
                    break
    return result


def task(name):
    ROOT.mkdir(exist_ok=True)
    version = subprocess.check_output([str(LEAN),"--version"],encoding="utf-8").strip()
    old = {}
    for previous in TASKS:
        if previous == name:
            break
        path = ROOT/(previous+".json")
        if path.exists():
            old[previous] = json.loads(path.read_text(encoding="utf-8"))
    typ, purpose, sample = TASKS[name]
    header = f"def {name} (xs : List Nat) : {typ} :="
    prompt = f"寫一個 Lean 4 函數 {name} (xs : List Nat) : {typ}。{purpose}。例如 [0,7,7,2] 得 {sample}。只輸出一行 def。"
    for key in old:
        prompt += f"\n已可用 {key} : List Nat → {TASKS[key][0]}，{TASKS[key][1]}。"
    if "--card" in sys.argv:
        prompt = ("目前輸入：xs : List Nat，其中 0 是無效料號。\n"
                  f"要做：{purpose}。\n輸出型別：{typ}。\n例子：[0,7,7,2] 得 {sample}。\n"
                  "可用的函數：\n")
        for key in old:
            prompt += f"{key} xs → {TASKS[key][0]}，{TASKS[key][1]}。\n"
        prompt += "回覆欄：只填 := 右邊的一個 Lean 4 運算式。同一行，不能換行或附文字。"
    if "--guided" in sys.argv:
        assert "keepValid" in old
        prompt += "\n請使用 keepValid 完成這項任務。"
    previous_defs = "".join(card["definition"]+"\n" for card in old.values())
    failures = {}
    feedback = ""
    patch = None
    log = ROOT/(name+".jsonl")
    if log.exists():
        raise FileExistsError("Use a fresh run directory or select the next task")
    for i in range(3):
        raw = "<|im_start|>user\n"+prompt+feedback+"<|im_end|>\n<|im_start|>assistant\n<think>\n\n</think>\n\n"+header
        if "--card" in sys.argv:
            raw += " "
        request = dict(model=MODEL,stream=False,raw=True,prompt=raw,
                       options=dict(PARAMS,seed=4720+i,num_predict=96,stop=["\n","<|im_end|>"]))
        if "--multiline" in sys.argv:
            request["options"]["stop"] = ["<|im_end|>"]
        if patch:
            request["prompt"] = raw.rstrip().removesuffix(header)+"我選擇的編號是："
            request["format"] = {"type":"integer","enum":[1,2,3,4]}
        event = dict(task=name,round=i+1,request=request,version=version,start=time.time(),args=sys.argv,
                     previous=list(old),source="ollama",pid=os.getpid())
        response = local("generate",request,60)
        body = response["response"].strip()
        if patch:
            event["patch"] = patch
            choice = patch["menu"].get(body)
            if choice is None:
                body = ""
            else:
                body = patch["body"].replace(",",choice,1)
            patch = None
        definition = header+" "+body
        source = previous_defs+definition
        digest = hashlib.sha256(encode([source,version,FLAGS,CASES]).encode()).hexdigest()
        event.update(response=response,definition=definition,key=digest,cached=digest in failures)
        if digest in failures:
            result = failures[digest]
        elif not allowed(body,old):
            result = dict(compiled=None,passed=False,error="只允許單行純 List 運算式。不要使用遞迴、額外指令、註解或證明。")
        else:
            result = verify(source,name)
        if result["passed"] and "keepValid" in old:
            alternate = source.replace(old["keepValid"]["definition"],"def keepValid (_ : List Nat) : List Nat := []")
            result["mutation"] = verify(alternate,name)
            result["depends"] = "keepValid" in result["log"] and result["mutation"]["compiled"] and result["mutation"]["actual"]!=result["actual"]
        event.update(result=result,end=time.time())
        with log.open("a",encoding="utf-8") as f:
            f.write(encode(event)+"\n")
        print(definition, result.get("error","ok"),result.get("depends"))
        if result["passed"]:
            card = dict(definition=definition,typ=typ,purpose=purpose,key=digest,
                        previous=list(old),tests=result,source="ollama+patch" if "patch" in event else "ollama")
            (ROOT/(name+".json")).write_text(encode(card),encoding="utf-8")
            (ROOT/(name+".lean")).write_text(source+"\n",encoding="utf-8")
            break
        failures[digest] = result
        detail = result["error"]
        if "unexpected token ','; expected" in detail and "--raw" not in sys.argv:
            detail = "Lean 拒絕逗號 , 。在函數參數後面要用 => 。不能再交原來的逗號。"
        feedback = "\n上次："+definition+"\n結果："+detail+"\n請換一個寫法。"
        if "--patch" in sys.argv and "unexpected token ','; expected" in result["error"] and body.count(",")==1:
            menu = {"1":":","2":"=>","3":"=","4":","}
            patch = dict(menu=menu,body=body)
            feedback = "\n上次："+definition+"\n結果："+detail+"\n只選一個編號，替換上次定義中的逗號。\n"
            feedback += "\n".join(k+"　"+v for k,v in menu.items())


if __name__=="__main__":
    task(sys.argv[1])
