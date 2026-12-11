"""Security-boundary tests: the calendar layer refuses writes outside Nous's scope,
even when the caller (an agent) asks for them directly."""

import json
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from nous.calendar_backend import HelperBackend
from tests.support import FakeCalendarCase, at

ROOT = Path(__file__).resolve().parent.parent


class FakeGuardrailTest(FakeCalendarCase):
    def refused(self, op):
        r = self.be.apply([op])[0]
        self.assertFalse(r["ok"], r)
        self.assertEqual(r["error"]["code"], "refused", r)
        return r

    def test_cannot_create_in_other_calendar(self):
        self.refused({"op": "create", "calendar_id": "CAL-WORK", "marker": "nous://plan/x/a", "title": "x",
                      "start": at(self.DAY, "09:00"), "end": at(self.DAY, "10:00")})

    def test_cannot_create_without_marker(self):
        self.refused({"op": "create", "calendar_id": self.nous_cal, "title": "x",
                      "start": at(self.DAY, "09:00"), "end": at(self.DAY, "10:00")})

    def test_cannot_touch_user_events(self):
        user = self.be.add_event("CAL-WORK", "Dentist", at(self.DAY, "09:00"), at(self.DAY, "10:00"))
        self.refused({"op": "delete", "event_id": user["id"], "marker": "nous://plan/x/a"})
        self.refused({"op": "update", "event_id": user["id"], "marker": "nous://plan/x/a", "title": "hacked"})
        # even a user event placed in the Nous calendar (no marker) is off-limits
        manual = self.be.add_event(self.nous_cal, "Manual", at(self.DAY, "11:00"), at(self.DAY, "12:00"))
        self.refused({"op": "delete", "event_id": manual["id"], "marker": "nous://plan/x/a"})
        # a forged marker on another calendar doesn't help
        forged = self.be.add_event("CAL-WORK", "Forged", at(self.DAY, "13:00"), at(self.DAY, "14:00"), url="nous://plan/x/a")
        self.refused({"op": "delete", "event_id": forged["id"], "marker": "nous://plan/x/a"})
        self.assertEqual(len(self.be._load()["events"]), 3)

    def test_marker_must_match(self):
        ev = self.be.apply([{"op": "create", "calendar_id": self.nous_cal, "marker": "nous://plan/p/a", "title": "A",
                             "start": at(self.DAY, "09:00"), "end": at(self.DAY, "10:00")}])[0]["event"]
        self.refused({"op": "delete", "event_id": ev["id"], "marker": "nous://plan/p/b"})
        self.refused({"op": "delete", "event_id": ev["id"]})
        self.assertTrue(self.be.apply([{"op": "delete", "event_id": ev["id"], "marker": "nous://plan/p/a"}])[0]["ok"])

    def test_recurring_never_modified(self):
        rec = self.be.add_event(self.nous_cal, "Weekly", at(self.DAY, "09:00"), at(self.DAY, "10:00"), url="nous://plan/p/w", recurring=True)
        self.refused({"op": "delete", "event_id": rec["id"], "marker": "nous://plan/p/w"})

    def test_cannot_move_event_to_other_calendar(self):
        ev = self.be.apply([{"op": "create", "calendar_id": self.nous_cal, "marker": "nous://plan/p/a", "title": "A",
                             "start": at(self.DAY, "09:00"), "end": at(self.DAY, "10:00")}])[0]["event"]
        self.refused({"op": "update", "event_id": ev["id"], "marker": "nous://plan/p/a", "calendar_id": "CAL-WORK"})


class HelperGuardrailTest(unittest.TestCase):
    """Runs the Swift guard self-test inside the real helper app (no calendar access needed)."""

    @unittest.skipUnless((ROOT / "build/NousCalendarHelper.app").exists(), "helper not built (helper/build.sh)")
    def test_swift_guard_selftest(self):
        r = HelperBackend().selftest()
        self.assertTrue(r["passed"], r)

    @unittest.skipUnless((ROOT / "build/NousCalendarHelper.app").exists(), "helper not built (helper/build.sh)")
    def test_swift_and_python_guards_agree(self):
        # Same decision table as main.swift selftest(), evaluated by the Python mirror.
        from nous.calendar_backend import guard_create, guard_modify
        w = {"CAL-NOUS"}
        self.assertIsNone(guard_create("CAL-NOUS", "nous://plan/p/k", w))
        for cal, m in (("CAL-WORK", "nous://plan/p/k"), ("CAL-NOUS", None), ("CAL-NOUS", "https://x"), ("CAL-NOUS", "nous://")):
            self.assertIsNotNone(guard_create(cal, m, w))
        ev = {"calendar_id": "CAL-NOUS", "url": "nous://plan/p/k", "recurring": False}
        self.assertIsNone(guard_modify(ev, "nous://plan/p/k", w))
        self.assertIsNotNone(guard_modify(ev, "nous://plan/p/x", w))
        self.assertIsNotNone(guard_modify(dict(ev, url=None), "nous://plan/p/k", w))
        self.assertIsNotNone(guard_modify(dict(ev, recurring=True), "nous://plan/p/k", w))
        self.assertIsNotNone(guard_modify(dict(ev, calendar_id="CAL-WORK"), "nous://plan/p/k", w))


if __name__ == "__main__":
    unittest.main()
