import unittest

from nous import planner, store
from nous.calendar_backend import CalendarError
from tests.support import FakeCalendarCase, at

BASE = (
    ("research-1", "科研：OPbench", "09:00", "11:30"),
    ("lunch", "午餐", "11:30", "12:30"),
    ("research-2", "科研：OPbench", "13:00", "14:30"),
    ("english", "英语学习", "19:00", "20:00"),
)


def actions(pv):
    return {o["key"]: o["action"] for o in pv["ops"]}


class ValidationTest(FakeCalendarCase):
    def bad(self, raw, fragment):
        with self.assertRaises(planner.PlanError) as cm:
            planner.parse_plan(raw)
        self.assertTrue(any(fragment in e for e in cm.exception.errors), cm.exception.errors)

    def test_rejects_invalid_plans(self):
        self.bad(self.plan(("a", "A", "09:00", "10:00"), ("a", "B", "11:00", "12:00")), "duplicate key")
        self.bad(self.plan(("a", "A", "09:00", "10:00"), ("b", "B", "09:30", "12:00")), "overlap")
        self.bad(self.plan(("a", "A", "10:00", "10:00")), "end must be after start")
        self.bad(self.plan(("a b", "A", "09:00", "10:00")), "'key'")
        self.bad(self.plan(("a", "", "09:00", "10:00")), "'title'")
        self.bad({"date": "12/11", "blocks": []}, "YYYY-MM-DD")
        self.bad({"date": "2026-12-11", "blocks": [], "plan_id": "../x"}, "plan_id")
        self.bad(self.plan(("a", "A", "02:30", "03:30")) | {"date": "2027-03-14"}, "does not exist")

    def test_back_to_back_and_past_midnight_ok(self):
        p, w = planner.parse_plan(self.plan(("a", "A", "22:00", "23:00"), ("b", "B", "23:00", "24:30")))
        self.assertEqual(p.blocks[1].end.isoformat(), "2026-12-12T00:30:00-05:00")
        self.assertEqual(p.plan_id, "2026-12-11")


class PreviewApplyTest(FakeCalendarCase):
    def apply_ok(self, raw, now, **kw):
        pv = planner.preview(self.be, raw, now=now)
        res = planner.apply(self.be, raw, confirm=pv["preview_hash"], now=now, **kw)
        self.assertTrue(res["ok"], res)
        return pv, res

    def test_empty_day_creates_and_verifies(self):
        raw = self.plan(*BASE)
        pv, res = self.apply_ok(raw, self.now("07:00"))
        self.assertEqual(set(actions(pv).values()), {"create"})
        self.assertEqual(res["succeeded"], 4)
        self.assertTrue(res["verification"]["ok"])
        self.assertEqual(len(self.nous_events()), 4)
        self.assertTrue(all(e["url"].startswith("nous://plan/2026-12-11/") for e in self.nous_events()))

    def test_reapply_is_idempotent(self):
        raw = self.plan(*BASE)
        self.apply_ok(raw, self.now("07:00"))
        pv, res = self.apply_ok(raw, self.now("07:05"))
        self.assertEqual(set(actions(pv).values()), {"unchanged"})
        self.assertEqual(res["results"], [])
        self.assertEqual(len(self.nous_events()), 4)

    def test_state_loss_does_not_duplicate(self):
        raw = self.plan(*BASE)
        self.apply_ok(raw, self.now("07:00"))
        store.save_plan_state("2026-12-11", {"plan_id": "2026-12-11", "events": {}})
        pv, _ = self.apply_ok(raw, self.now("07:05"))
        self.assertEqual(set(actions(pv).values()), {"unchanged"})
        self.assertEqual(len(self.nous_events()), 4)

    def test_stale_preview_refused(self):
        raw = self.plan(*BASE)
        pv = planner.preview(self.be, raw, now=self.now("07:00"))
        self.be.add_event("CAL-WORK", "临时会议", at(self.DAY, "10:00"), at(self.DAY, "11:00"))
        res = planner.apply(self.be, raw, confirm=pv["preview_hash"], now=self.now("07:00"))
        self.assertFalse(res["ok"])
        self.assertEqual(res["error"], "stale_preview")
        self.assertEqual(self.nous_events(), [])

    def test_conflicts_detected_and_gated(self):
        self.be.add_event("CAL-WORK", "组会", at(self.DAY, "14:00"), at(self.DAY, "15:00"))
        self.be.add_event("CAL-HOME", "Holiday", at(self.DAY, "00:00"), at(self.DAY, "24:00"), all_day=True)
        self.be.add_event("CAL-HOME", "Maybe", at(self.DAY, "09:00"), at(self.DAY, "10:00"), availability="free")
        self.be.add_event("CAL-WORK", "Canceled", at(self.DAY, "19:00"), at(self.DAY, "19:30"), status="canceled")
        raw = self.plan(*BASE)
        pv = planner.preview(self.be, raw, now=self.now("07:00"))
        self.assertEqual([(c["key"], c["with"]["title"]) for c in pv["conflicts"]], [("research-2", "组会")])
        self.assertEqual(len(pv["fixed_events"]), 4)
        res = planner.apply(self.be, raw, confirm=pv["preview_hash"], now=self.now("07:00"))
        self.assertEqual(res["error"], "conflicts")
        self.assertEqual(self.nous_events(), [])
        res = planner.apply(self.be, raw, confirm=pv["preview_hash"], now=self.now("07:00"), allow_conflicts=True)
        self.assertTrue(res["ok"])

    def test_other_plans_events_count_as_conflicts(self):
        other = self.plan(("x", "Other", "09:00", "10:00"), plan_id="side")
        self.apply_ok(other, self.now("07:00"))
        pv = planner.preview(self.be, self.plan(*BASE), now=self.now("07:00"))
        self.assertEqual([c["with"]["title"] for c in pv["conflicts"]], ["Other"])

    def test_reschedule_after_new_meeting(self):
        """User story 3: a 14:00 meeting appears at 12:00; past blocks stay, the rest moves."""
        raw = self.plan(*BASE)
        self.apply_ok(raw, self.now("07:00"))
        self.be.add_event("CAL-WORK", "临时会议", at(self.DAY, "14:00"), at(self.DAY, "15:00"))
        # The agent drops the ended morning block from its working copy by mistake,
        # moves research-2 after the meeting, and removes lunch.
        new = self.plan(
            ("research-2", "科研：OPbench", "15:00", "16:30"),
            ("english", "英语学习", "19:00", "20:00"),
        )
        now = self.now("12:00")
        pv = planner.preview(self.be, new, now=now)
        a = actions(pv)
        self.assertEqual(a["research-1"], "keep_past")  # ended → never deleted
        self.assertEqual(a["lunch"], "delete")           # in progress, agent removed it
        self.assertEqual(a["research-2"], "update")
        self.assertEqual(a["english"], "unchanged")
        self.assertEqual(pv["conflicts"], [])
        res = planner.apply(self.be, new, confirm=pv["preview_hash"], now=now)
        self.assertTrue(res["ok"], res)
        titles = sorted((e["title"], e["start"][11:16]) for e in self.nous_events())
        self.assertEqual(titles, [("科研：OPbench", "09:00"), ("科研：OPbench", "15:00"), ("英语学习", "19:00")])

    def test_new_block_in_past_rejected(self):
        with self.assertRaises(planner.PlanError):
            planner.preview(self.be, self.plan(("a", "A", "08:00", "09:00")), now=self.now("10:00"))
        pv = planner.preview(self.be, self.plan(("a", "A", "08:00", "09:00"), allow_past=True), now=self.now("10:00"))
        self.assertEqual(actions(pv)["a"], "create")

    def test_external_edit_is_skipped_until_pulled(self):
        raw = self.plan(*BASE)
        self.apply_ok(raw, self.now("07:00"))
        ev = next(e for e in self.nous_events() if e["url"].endswith("/english"))
        self.be.edit_event(ev["id"], start=at(self.DAY, "20:00"), end=at(self.DAY, "21:00"))  # user drags it in Calendar.app
        pv = planner.preview(self.be, raw, now=self.now("08:00"))
        self.assertEqual(actions(pv)["english"], "skip_modified")
        res = planner.apply(self.be, raw, confirm=pv["preview_hash"], now=self.now("08:00"))
        self.assertTrue(res["ok"] is False or res["verification"]["problems"])
        self.assertEqual(next(e for e in self.nous_events() if e["id"] == ev["id"])["start"], at(self.DAY, "20:00"))
        # pull adopts the user's edit; afterwards the plan matches the calendar
        import datetime
        pulled = planner.pull(self.be, datetime.date(2026, 12, 11), planner.timeutil.get_tz("America/New_York"))
        eng = next(b for b in pulled["blocks"] if b["key"] == "english")
        self.assertEqual((eng["start"], eng["end"]), ("20:00", "21:00"))
        pv = planner.preview(self.be, pulled, now=self.now("08:00"))
        self.assertEqual(set(actions(pv).values()), {"unchanged"})

    def test_overwrite_modified_flag(self):
        raw = self.plan(*BASE)
        self.apply_ok(raw, self.now("07:00"))
        ev = next(e for e in self.nous_events() if e["url"].endswith("/english"))
        self.be.edit_event(ev["id"], title="English (moved)")
        pv, res = self.apply_ok(raw, self.now("08:00"), overwrite_modified=True)
        self.assertEqual(next(e for e in self.nous_events() if e["id"] == ev["id"])["title"], "英语学习")

    def test_partial_failure_then_safe_retry(self):
        st = self.be._load()
        st["fail_titles"] = ["英语学习"]
        self.be._save(st)
        raw = self.plan(*BASE)
        pv = planner.preview(self.be, raw, now=self.now("07:00"))
        res = planner.apply(self.be, raw, confirm=pv["preview_hash"], now=self.now("07:00"))
        self.assertFalse(res["ok"])
        self.assertEqual((res["succeeded"], res["failed"]), (3, 1))
        self.assertEqual(res["verification"]["problems"], [{"key": "english", "problem": "missing"}])
        st = self.be._load()
        st["fail_titles"] = []
        self.be._save(st)
        pv, res = self.apply_ok(raw, self.now("07:01"))
        self.assertEqual(actions(pv), {"research-1": "unchanged", "lunch": "unchanged", "research-2": "unchanged", "english": "create"})
        self.assertEqual(len(self.nous_events()), 4)

    def test_duplicate_markers_are_cleaned(self):
        raw = self.plan(*BASE)
        self.apply_ok(raw, self.now("07:00"))
        dup = next(e for e in self.nous_events() if e["url"].endswith("/lunch"))
        self.be.add_event(self.nous_cal, dup["title"], dup["start"], dup["end"], url=dup["url"])  # e.g. sync glitch
        pv, res = self.apply_ok(raw, self.now("07:05"))
        self.assertEqual([o["action"] for o in pv["ops"] if o["key"] == "lunch"].count("delete_duplicate"), 1)
        self.assertEqual(len(self.nous_events()), 4)

    def test_empty_plan_clears_only_future_blocks(self):
        self.apply_ok(self.plan(*BASE), self.now("07:00"))
        pv, res = self.apply_ok(self.plan(), self.now("12:00"))
        a = actions(pv)
        self.assertEqual(a["research-1"], "keep_past")
        self.assertEqual(a["english"], "delete")
        self.assertEqual(a["lunch"], "delete")  # in progress (11:30-12:30) → still removable
        self.assertEqual([e["url"].rsplit("/", 1)[1] for e in self.nous_events()], ["research-1"])

    def test_writes_only_to_nous_calendar(self):
        with self.assertRaises(CalendarError):
            planner.preview(self.be, self.plan(*BASE, calendar="Work"), now=self.now("07:00"))

    def test_dst_fall_back_day(self):
        self.DAY = "2026-11-01"
        raw = self.plan(("late", "Late work", "00:30", "03:00"))
        pv, res = self.apply_ok(raw, self.now("00:00", "2026-11-01"))
        self.assertEqual(pv["minutes_by_tag"]["untagged"], 210)  # 00:30 → 03:00 is 3.5 real hours


if __name__ == "__main__":
    unittest.main()
