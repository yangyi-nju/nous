"""Real Apple Calendar round-trip. NOT part of the default test run.

Touches only the 'Nous Test' calendar (created by `bin/nous cal setup --test-calendar`),
on a day 30 days from now, and removes everything it creates.

    NOUS_INTEGRATION=1 python3 -m unittest tests.integration_calendar -v
"""

import os
import tempfile
import time
import unittest
from datetime import timedelta

from nous import planner, timeutil
from nous.calendar_backend import HelperBackend

TEST_CAL = "Nous Test"


@unittest.skipUnless(os.environ.get("NOUS_INTEGRATION") == "1", "set NOUS_INTEGRATION=1")
class RealCalendarRoundTrip(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.be = HelperBackend()
        cls.tmp = tempfile.mkdtemp(prefix="nous-it-")
        os.environ["NOUS_DATA_DIR"] = cls.tmp
        cals = cls.be.calendars()["calendars"]
        cls.test_cal = next((c for c in cals if c["title"] == TEST_CAL and c["nous_writable"]), None)
        if cls.test_cal is None:
            raise unittest.SkipTest("run `bin/nous cal setup --test-calendar` first")
        cls.other = next((c for c in cals if not c["nous_writable"] and c["allows_modifications"]), None)
        tz = timeutil.get_tz()
        cls.day = (timeutil.now(tz) + timedelta(days=30)).date()
        cls.plan_id = f"it-{int(time.time())}"

    def plan(self, *blocks):
        return {"plan_id": self.plan_id, "date": self.day.isoformat(), "calendar": TEST_CAL,
                "blocks": [{"key": k, "title": t, "start": s, "end": e} for k, t, s, e in blocks]}

    def apply(self, raw):
        pv = planner.preview(self.be, raw)
        return pv, planner.apply(self.be, raw, confirm=pv["preview_hash"], allow_conflicts=True)

    def test_round_trip(self):
        raw = self.plan(("a", "Nous IT A", "09:00", "10:00"), ("b", "Nous IT B", "10:30", "11:15"))
        pv, res = self.apply(raw)
        self.assertTrue(res["ok"], res)
        self.assertEqual(pv["counts"], {"create": 2})

        pv, res = self.apply(raw)  # idempotent
        self.assertEqual(pv["counts"], {"unchanged": 2})
        self.assertTrue(res["ok"], res)

        raw2 = self.plan(("a", "Nous IT A (moved)", "13:00", "14:00"), ("b", "Nous IT B", "10:30", "11:15"))
        pv, res = self.apply(raw2)
        self.assertEqual(pv["counts"], {"update": 1, "unchanged": 1})
        self.assertTrue(res["ok"] and res["verification"]["ok"], res)

        start, end = timeutil.day_bounds(self.day, timeutil.get_tz())
        evs = [e for e in self.be.events(start, end, [self.test_cal["id"]]) if (e.get("url") or "").startswith(f"nous://plan/{self.plan_id}/")]
        self.assertEqual(sorted(e["title"] for e in evs), ["Nous IT A (moved)", "Nous IT B"])
        self.assertTrue(all(e["managed"] for e in evs))

        pv, res = self.apply(self.plan())  # cleanup
        self.assertEqual(pv["counts"], {"delete": 2})
        self.assertTrue(res["ok"], res)
        evs = [e for e in self.be.events(start, end, [self.test_cal["id"]]) if (e.get("url") or "").startswith(f"nous://plan/{self.plan_id}/")]
        self.assertEqual(evs, [])

    def test_helper_refuses_other_calendars(self):
        if self.other is None:
            self.skipTest("no other writable calendar to test against")
        start = timeutil.to_iso(timeutil.parse_time_on("09:00", self.day, timeutil.get_tz()))
        end = timeutil.to_iso(timeutil.parse_time_on("09:30", self.day, timeutil.get_tz()))
        r = self.be.apply([{"op": "create", "calendar_id": self.other["id"], "marker": f"nous://plan/{self.plan_id}/x",
                            "title": "SHOULD NOT EXIST", "start": start, "end": end}])[0]
        self.assertFalse(r["ok"])
        self.assertEqual(r["error"]["code"], "refused")


if __name__ == "__main__":
    unittest.main()
