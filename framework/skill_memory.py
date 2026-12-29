"""Real Soar SML. One OS process for one semantic-memory operation."""

import json
import re
import sys
from pathlib import Path

import soar_sml as sml

RULES = [
    """sp {lookup
 (state <s> ^superstate nil ^io.input-link <i> ^smem.command <c>)
 (<i> ^need <n> ^shape <t> ^input <v>)
 -->
 (<c> ^query <q>)
 (<q> ^goal <n> ^shape <t> ^input <v>)}""",
    """sp {miss
 (state <s> ^superstate nil ^smem.result.failure <q> ^io.input-link.op <id> ^io.output-link <out>)
 -->
 (<out> ^plan <p>) (<p> ^action generate ^op <id>)}""",
    """sp {propose
 (state <s> ^superstate nil ^smem.result.retrieved <r> -^decision)
 -->
 (<s> ^operator <o> +) (<o> ^name select)}""",
    """sp {resolve
 (state <s> ^superstate <t>)
 (<t> ^superstate nil ^operator.name select ^smem.result.retrieved <r> ^io.input-link <i>)
 (<i> ^need <n> ^shape <v> ^input <a>)
 (<r> ^goal <n> ^shape <v> ^input <a> ^fn <f>)
 -->
 (<s> ^operator <o> +) (<o> ^name choose ^fn <f>)}""",
    """sp {apply
 (state <s> ^superstate <t> ^operator <o>)
 (<o> ^name choose ^fn <f>)
 -->
 (<t> ^decision <f>)}""",
    """sp {return
 (state <s> ^superstate nil ^decision <f> ^io.input-link.op <id> ^io.output-link <out>)
 -->
 (<out> ^plan <p>) (<p> ^action reuse ^fn <f> ^op <id>)}""",
]


def execute(data):
    for value in data.values():
        if not re.fullmatch(r"[a-zA-Z][a-zA-Z0-9_-]*", value):
            raise ValueError(value)
    kernel = sml.Kernel.CreateKernelInCurrentThread()
    agent = kernel.CreateAgent("skills")

    def cmd(line):
        output = agent.ExecuteCommandLine(line)
        if agent.HadError():
            raise RuntimeError(f"{line}: {output} {agent.GetLastErrorDescription()}")
        return output

    try:
        for setting in (
            "watch 0",
            "smem --set database file",
            "smem --set path skills.sqlite",
            "smem --set lazy-commit off",
            "smem --enable",
            "chunk always",
        ):
            cmd(setting)
        result = {"version": cmd("version"), "input": data, "before": cmd("print @")}
        if data["mode"] == "compatible":
            query = (
                "smem --query { (<q> ^shape "
                + data["shape"]
                + " ^input "
                + data["input"]
                + ") } 32"
            )
            result["query"] = query
            result["matches"] = cmd(query)
            result["functions"] = re.findall(r"\^fn ([a-zA-Z][a-zA-Z0-9_]*)", result["matches"])
            return result
        if data["mode"] == "store":
            symbol = data["fn"]
            if not re.search(r"\^fn " + symbol + r"\b", result["before"]):
                cmd(
                    "smem --add { (<c> ^goal "
                    + data["need"]
                    + " ^shape "
                    + data["shape"]
                    + " ^input "
                    + data["input"]
                    + " ^fn "
                    + symbol
                    + ") }"
                )
            result["after"] = cmd("print @")
            if not re.search(r"\^fn " + symbol + r"\b", result["after"]):
                raise RuntimeError("Missing SMem entry")
            return result
        for rule in RULES:
            cmd(rule)
        chunk = Path("selector.soar")
        result["loaded"] = chunk.exists()
        if chunk.exists():
            rule = chunk.read_text("utf-8").strip()
            if not rule.startswith("sp {chunk*apply") or rule.count("sp {") != 1:
                raise ValueError("Unexpected chunk")
            cmd(rule)
        link = agent.GetInputLink()
        for field, value in data.items():
            agent.CreateStringWME(link, field, value)
        agent.Commit()
        for cycle in range(1, 13):
            agent.RunSelf(1)
            if agent.GetNumberCommands():
                break
        if agent.GetNumberCommands() != 1:
            raise RuntimeError(cmd("print --depth 5 S1"))
        out = agent.GetCommand(0)
        if out.GetCommandName() != "plan" or out.GetParameterValue("op") != data["op"]:
            raise ValueError("Stale SML output")
        action = out.GetParameterValue("action")
        result.update(
            action=action,
            fn=out.GetParameterValue("fn") if action == "reuse" else None,
            cycles=cycle,
            wm=cmd("print --depth 5 S1"),
        )
        out.AddStatusComplete()
        agent.CreateStringWME(link, "ack", data["op"])
        agent.Commit()
        agent.RunSelf(1)
        learned = cmd("print --chunks --full").strip()
        result.update(chunk=learned, ack=cmd("print --depth 3 I1"))
        if learned:
            result["firings"] = cmd("production firing-counts --chunks")
            if not chunk.exists():
                tmp = chunk.with_suffix(".tmp")
                tmp.write_text(learned + "\n", encoding="utf-8")
                tmp.replace(chunk)
        return result
    finally:
        kernel.Shutdown()


if __name__ == "__main__":
    print(json.dumps(execute(json.loads(sys.stdin.read()))))
