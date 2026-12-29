import tempfile
import os
import subprocess
import sys
import unittest
from pathlib import Path
from room import Room, initial, render, tool, encode


class Guard(unittest.TestCase):
    def tearDown(self):
        if target := os.environ.get("GUARD_LOG"):
            with open(target, "a", encoding="utf-8") as log:
                log.write(encode(dict(test=self.id(),events=self.room.events()))+"\n")

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name)/"case.db"
        self.room = Room(self.path, initial("test", "A", ["quantity", "count"], "quantity", 1))
        self.addCleanup(lambda: self.room.db.close())

    def select(self, action, **kw):
        card = render(self.room.observe())
        raw = next(i for i, name in card["menu"].items() if name == action)
        return self.room.dispatch(card, dict(raw=raw, source="script"), **kw)

    def inject(self, **changes):
        state = self.room.observe()
        state.update(changes, version=state["version"]+1)
        self.room.db.execute("UPDATE state SET body=?", (encode(state),))

    def test_eight(self):
        events = [self.select("check") for _ in range(8)]
        self.assertEqual(sum(len(e["attempts"]) for e in events), 1)
        self.assertEqual(events[4]["after"]["status"], "stalled")
        self.assertEqual(events[-1]["result"], "closed")

    def test_restart_and_restore(self):
        self.select("check")
        self.select("read")
        self.room.db.close()
        self.room = Room(self.path)
        self.assertEqual(self.room.observe()["remaining"], 6)
        self.assertEqual(self.select("check")["result"], "known_failure")
        self.select("rename:count")
        self.select("check")
        self.inject(field="qty")
        self.assertEqual(self.select("check")["result"], "known_failure")
        self.select("rename:quantity")
        self.assertEqual(self.select("check")["after"]["status"], "success")

    def test_spec(self):
        self.select("check")
        self.inject(spec="v2")
        self.assertEqual(self.select("check")["result"], "accepted")

    def test_invalid_and_stale(self):
        old = render(self.room.observe())
        self.select("read")
        for card, raw in [(old, "1"), (render(self.room.observe()), "2 or 1")]:
            self.assertFalse(self.room.dispatch(card, dict(raw=raw))["attempts"])
        forged = render(self.room.observe())
        forged["menu"]["1"] = "stop"
        forged["menu"]["2"] = "stop"
        self.assertEqual(self.room.dispatch(forged, dict(raw="1"))["result"], "stale")
        self.assertEqual(self.room.observe()["remaining"], 4)

    def test_pending(self):
        card = render(self.room.observe())
        self.room.reserve(card, dict(raw=next(i for i,a in card["menu"].items() if a=="check")))
        self.room.db.close()
        self.room = Room(self.path)
        self.room.finish()
        self.assertTrue(self.select("check")["repeat"])

    def test_process_restart(self):
        script = """
from room import Room, render
import sys
r = Room(sys.argv[1])
card = render(r.observe())
raw = next(i for i,a in card["menu"].items() if a == "check")
r.reserve(card, dict(source="script",raw=raw))
"""
        subprocess.run([sys.executable,"-B","-c",script,str(self.path)],check=True)
        subprocess.run([sys.executable,"-B","-c",
                        "from room import Room; import sys; Room(sys.argv[1]).finish()",str(self.path)],check=True)
        self.assertEqual(self.room.observe()["remaining"],7)
        self.assertEqual(self.select("check")["result"],"known_failure")

    def test_deadline(self):
        self.inject(deadline=0)
        event = self.select("check")
        self.assertEqual(event["after"]["status"],"deadline")
        self.assertFalse(event["attempts"])

    def test_unknown(self):
        def unavailable(s, action):
            raise RuntimeError("unknown")
        event = self.select("check", execute=unavailable)
        self.assertEqual(event["after"]["status"],"unknown")
        self.assertFalse(event["after"]["failures"])

    def test_feedback_disclosure(self):
        self.inject(group="G",rules={"v1":"n401"},choices=["n401","n123"])
        self.select("check")
        self.assertNotIn("n401",render(self.room.observe())["prompt"])
        self.select("read")
        self.assertIn("n401",render(self.room.observe())["prompt"])

    def test_all_combinations(self):
        from room import components, key
        for i in range(64):
            code = "x"+format(i,"06b")
            s = initial("trial",code,["k501","k502"],"k502",881)
            s["failures"][key(s)] = "E422 missing required field"
            card = render(s)
            self.assertTrue(card["visible_failed"])
            self.assertNotIn("k502",card["prompt"])
            self.assertIn("read",card["menu"].values())
            s["facts"]["v1"] = "k502"
            card = render(s)
            self.assertEqual("read" in card["menu"].values(),not components(code)["hide_cache"])
            for name in ("check","rename:k501","rename:k502","stop"):
                self.assertIn(name,card["menu"].values())

    def test_retry(self):
        results = iter(["timeout", "timeout", "ok"])
        def flaky(s, a):
            if next(results) == "timeout":
                raise TimeoutError
            return tool(s, a)
        event = self.select("read", execute=flaky, backoff=0)
        self.assertEqual(len(event["attempts"]), 3)
        self.assertEqual(self.select("read")["result"], "cache")

    def test_cycle(self):
        self.select("read")
        for _ in range(2):
            self.select("rename:count")
            self.select("rename:quantity")
        self.assertEqual(self.room.observe()["status"], "stalled")
        self.assertTrue(self.room.events()[-1]["cycle"])

    def test_dynamic(self):
        self.inject(group="D")
        self.select("check")
        self.select("read")
        self.assertNotIn("check", render(self.room.observe())["menu"].values())
        self.select("rename:quantity")
        self.assertEqual(self.select("check")["result"], "accepted")


if __name__ == "__main__":
    unittest.main()
