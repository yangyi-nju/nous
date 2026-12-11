"""End-to-end workflow through the real CLI entry point (fake calendar backend)."""

import json
import os
import subprocess
from pathlib import Path

from tests.support import FakeCalendarCase, at

ROOT = Path(__file__).resolve().parent.parent


class CliWorkflowTest(FakeCalendarCase):
    def run_cli(self, *args, expect=0, now="2026-12-11T07:30:00-05:00"):
        env = dict(os.environ, NOUS_NOW=now)
        p = subprocess.run([str(ROOT / "bin/nous"), *args], capture_output=True, text=True, env=env)
        self.assertEqual(p.returncode, expect, p.stdout + p.stderr)
        return p.stdout

    def test_daily_planning_workflow(self):
        self.be.add_event("CAL-WORK", "组会", at(self.DAY, "10:00"), at(self.DAY, "11:00"))
        t = json.loads(self.run_cli("time"))
        self.assertEqual((t["date"], t["timezone"]), ("2026-12-11", "America/New_York"))

        events = json.loads(self.run_cli("cal", "events", "--date", "today"))["events"]
        self.assertEqual([e["title"] for e in events], ["组会"])
        free = json.loads(self.run_cli("cal", "free", "--date", "today", "--day-start", "09:00", "--day-end", "12:00"))
        self.assertEqual(free["total_free_minutes"], 120)

        plan = Path(self.tmp) / "plan.json"
        plan.write_text(json.dumps(self.plan(("deep", "科研", "11:00", "13:00"), ("en", "英语", "19:00", "20:00"))))
        self.run_cli("plan", "validate", str(plan))
        text = self.run_cli("plan", "preview", str(plan), "--format", "text")
        self.assertIn("+ 新增", text)
        self.assertIn("组会", text)
        pv = json.loads(self.run_cli("plan", "preview", str(plan)))
        self.assertEqual(pv["conflicts"], [])

        self.run_cli("plan", "apply", str(plan), "--confirm", "deadbeef0000", expect=1)  # wrong hash
        res = json.loads(self.run_cli("plan", "apply", str(plan), "--confirm", pv["preview_hash"]))
        self.assertTrue(res["ok"] and res["verification"]["ok"])
        self.run_cli("plan", "verify", str(plan))

        pulled = json.loads(self.run_cli("plan", "pull", "--date", "today"))
        self.assertEqual([b["key"] for b in pulled["plan"]["blocks"]], ["deep", "en"])
        logs = list((Path(self.tmp) / "data/logs").glob("calendar-*.jsonl"))
        self.assertEqual(len(logs), 1)

    def test_errors_are_structured(self):
        plan = Path(self.tmp) / "bad.json"
        plan.write_text(json.dumps(self.plan(("a", "A", "10:00", "09:00"))))
        out = json.loads(self.run_cli("plan", "preview", str(plan), expect=2))
        self.assertEqual(out["error"], "invalid_plan")
        plan.write_text(json.dumps(self.plan(("a", "A", "10:00", "11:00"), calendar="Work")))
        out = json.loads(self.run_cli("plan", "preview", str(plan), expect=3))
        self.assertEqual(out["error"], "calendar_not_writable")
