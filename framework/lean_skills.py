"""Pure list microtasks. Test oracles and perturbations never enter the model request."""

import hashlib
import json
import os
import re
import subprocess
import tempfile
from functools import lru_cache
from pathlib import Path

from lean_trial import CASES, FLAGS, LEAN, TASKS, TOKEN, WORDS
from room import encode

EXAMPLES = CASES + [
    [0, 6, 0, 2, 9, 0],
    [1, 0, 2, 0],
    [3, 3, 4, 4],
    [0, 0, 0, 0],
    [10, 0, 9, 0, 7, 2],
]
TYPES = {
    "sequence": "List Nat",
    "number": "Nat",
    "optional": "Option Nat",
    "pair": "Nat × Option Nat",
}
# A query describes a capability, never the name to look up.
FILTER = ("nonzero", "sequence")
COUNT = ("nonzero", "number")
FIRST = ("nonzero", "optional")
SPECS = {
    "keepValid": (*FILTER, TASKS["keepValid"][1], []),
    "countValid": (*COUNT, TASKS["countValid"][1], [FILTER]),
    "firstValid": (*FIRST, TASKS["firstValid"][1], [FILTER]),
    "reverseValid": ("revvalid", "sequence", "移除所有 0，把其餘數字反向排列", [FILTER]),
    "lastValid": ("lastvalid", "optional", "最後一個非零數字，沒有則 none", [FILTER]),
    "skipValid": ("skipvalid", "sequence", "移除 0，再去掉第一個有效料號，回傳其餘料號", [FILTER]),
    "validSummary": (
        "summary",
        "pair",
        "回傳一對結果（非零料號筆數，第一個非零料號或 none）",
        [COUNT, FIRST],
    ),
    "reverseAll": ("reverse", "sequence", "全部反向排列，保留所有 0", []),
    "sizeAll": ("size", "number", "計算全部料號筆數，包括所有 0 和重複", []),
    "firstAll": ("first", "optional", "回傳第一個元素，包含 0，空清單則 none", []),
}
BUILD = ("keepValid", "countValid", "firstValid")
EVAL = tuple(name for name in SPECS if name not in BUILD)
FOLLOWUP = {
    "validInit": (
        "initialvalid",
        "sequence",
        "去掉所有零，然後捨棄最後一個有效料號，保留其餘順序",
        [],
    ),
    "secondValid": ("secondvalid", "optional", "取第二個非零料號，不足兩個則 none", []),
    "lastAll": ("last", "optional", "取原始清單末項，包括零，空清單回傳 none", []),
    "initAll": ("init", "sequence", "去掉原始清單最後一項，保留其餘所有零和重複值", []),
    "tailAll": ("tail", "sequence", "捨棄第一項，保留後面所有元素，包含 0", []),
}
MORE = {
    "tail",
    "reverse",
    "dropLast",
    "getLast?",
    "get?",
    "headD",
    "last?",
    "take",
    "drop",
    "sum",
    "id",
    "filterMap",
}


@lru_cache(maxsize=1)
def lean_version():
    return subprocess.check_output([str(LEAN), "--version"], encoding="utf-8").strip()


def header(name):
    return f"def {name} (xs : List Nat) : {TYPES[SPECS[name][1]]} :="


def expected(name, xs):
    clean = [v for v in xs if v]

    def option(values):
        return f"some {values[0]}" if values else "none"

    answers = {
        "keepValid": clean,
        "countValid": len(clean),
        "firstValid": option(clean),
        "reverseValid": clean[::-1],
        "lastValid": option(clean[::-1]),
        "skipValid": clean[1:],
        "validSummary": f"({len(clean)}, {option(clean)})",
        "reverseAll": xs[::-1],
        "sizeAll": len(xs),
        "firstAll": option(xs),
        "validInit": clean[:-1],
        "secondValid": option(clean[1:]),
        "lastAll": option(xs[::-1]),
        "initAll": xs[:-1],
        "tailAll": xs[1:],
    }
    return str(answers[name])


def safe(body, names):
    if not body or len(body) > 180 or "--" in body or TOKEN.sub("", body):
        return False
    words = set(re.findall(r"[A-Za-z]+\??", body))
    return words <= (WORDS - set(TASKS)) | MORE | set(names)


def signature(name, body, library):
    return hashlib.sha256(
        encode([name, body, library, lean_version(), FLAGS, EXAMPLES]).encode()
    ).hexdigest()


def source_of(library):
    prior = []
    for name, body in library.items():
        if name not in SPECS or not safe(body, prior):
            raise ValueError(f"Invalid stored expression {name}")
        prior.append(name)
    return "\n".join(header(n) + " " + v for n, v in library.items()) + "\n"


def invoke(path, filename, *extra):
    env = dict(os.environ, LEAN_PATH=str(path.resolve()))
    run = subprocess.run(
        [str(LEAN), *FLAGS, *extra, filename],
        check=False,
        cwd=path,
        env=env,
        encoding="utf-8",
        capture_output=True,
        timeout=20,
    )
    return run.returncode, run.stdout + run.stderr


def evaluate(name, body, library):
    if not safe(body, library):
        return {
            "compiled": None,
            "passed": False,
            "error": "只填一行 Lean 4 純 List 運算式，不能附解釋或額外宣告。",
        }
    decl = header(name) + " " + body
    exprs = [
        f"({name} {xs} == ({expected(name, xs)} : {TYPES[SPECS[name][1]]}))" for xs in EXAMPLES
    ]
    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder)
        if library:
            (root / "Prior.lean").write_text(source_of(library), encoding="utf-8")
            code, log = invoke(root, "Prior.lean", "-o", "Prior.olean")
            if code:
                raise RuntimeError("Immutable library failed to compile: " + log)
        src = (
            ("import Prior\n" if library else "")
            + decl
            + "\n#print "
            + name
            + "\n#eval ["
            + ", ".join(exprs)
            + "]\n"
        )
        (root / "Trial.lean").write_text(src, encoding="utf-8")
        code, log = invoke(root, "Trial.lean")
    result = {"compiled": code == 0, "passed": False, "log": log}
    if code:
        result["error"] = log.split("\ndef ")[0][:320]
        return result
    checks = json.loads(log.strip().splitlines()[-1])
    if len(checks) != len(EXAMPLES):
        raise RuntimeError("Incomplete Lean result")
    result.update(checks=checks, passed=all(checks))
    if not all(checks):
        xs = EXAMPLES[checks.index(False)]
        result["error"] = f"功能錯誤。輸入 {xs} 應得到 {expected(name, xs)}。"
    return result


def verify(name, body, library):
    result = evaluate(name, body, library)
    result["uses"] = []
    result["mutations"] = {}
    if not result["passed"]:
        return result
    for dep in library:
        if not re.search(r"\b" + dep + r"\b", result["log"]):
            continue
        altered = dict(library)
        altered[dep] = {"sequence": "[]", "number": "0", "optional": "none", "pair": "(0, none)"}[
            SPECS[dep][1]
        ]
        probe = evaluate(name, body, altered)
        result["mutations"][dep] = probe
        if probe["compiled"] and not probe["passed"]:
            result["uses"].append(dep)
    return result
