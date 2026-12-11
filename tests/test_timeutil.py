import unittest
from datetime import date, datetime, timedelta

from nous import timeutil

NY = timeutil.get_tz("America/New_York")
SH = timeutil.get_tz("Asia/Shanghai")


class TimeUtilTest(unittest.TestCase):
    def test_hhmm_and_next_day(self):
        d = date(2026, 12, 11)
        self.assertEqual(timeutil.parse_time_on("09:30", d, NY).isoformat(), "2026-12-11T09:30:00-05:00")
        self.assertEqual(timeutil.parse_time_on("24:30", d, NY).isoformat(), "2026-12-12T00:30:00-05:00")
        with self.assertRaises(timeutil.TimeError):
            timeutil.parse_time_on("9:75", d, NY)
        with self.assertRaises(timeutil.TimeError):
            timeutil.parse_time_on("tomorrow 9", d, NY)

    def test_iso_inputs(self):
        d = date(2026, 12, 11)
        self.assertEqual(timeutil.parse_time_on("2026-12-11T21:00:00+08:00", d, NY).isoformat(), "2026-12-11T08:00:00-05:00")
        self.assertEqual(timeutil.parse_time_on("2026-12-11T10:00", d, NY).isoformat(), "2026-12-11T10:00:00-05:00")
        with self.assertRaises(timeutil.TimeError):
            timeutil.parse_iso("2026-12-11T10:00")  # offset required

    def test_dst_gap_rejected(self):
        # 2027-03-14 02:00 -> 03:00 in New York
        with self.assertRaises(timeutil.TimeError):
            timeutil.parse_time_on("02:30", date(2027, 3, 14), NY)
        self.assertEqual(timeutil.parse_time_on("03:00", date(2027, 3, 14), NY).utcoffset(), timedelta(hours=-4))

    def test_dst_ambiguous_detected(self):
        t = timeutil.parse_time_on("01:30", date(2026, 11, 1), NY)
        self.assertTrue(timeutil.is_ambiguous(t))
        self.assertFalse(timeutil.is_ambiguous(timeutil.parse_time_on("09:00", date(2026, 11, 1), NY)))

    def test_day_length_on_dst_days(self):
        for day, hours in ((date(2027, 3, 14), 23), (date(2026, 11, 1), 25), (date(2026, 12, 11), 24)):
            s, e = timeutil.day_bounds(day, NY)
            self.assertEqual(timeutil.minutes_between(s, e), hours * 60, day)

    def test_minutes_between_across_dst_uses_real_elapsed_time(self):
        d = date(2026, 11, 1)
        a = timeutil.parse_time_on("00:00", d, NY)
        b = timeutil.parse_time_on("03:00", d, NY)
        self.assertEqual(timeutil.minutes_between(a, b), 4 * 60)  # naive subtraction would say 3h

    def test_overlap_is_half_open(self):
        d = date(2026, 12, 11)
        t = lambda s: timeutil.parse_time_on(s, d, NY)
        self.assertFalse(timeutil.overlaps(t("09:00"), t("10:00"), t("10:00"), t("11:00")))
        self.assertTrue(timeutil.overlaps(t("09:00"), t("10:01"), t("10:00"), t("11:00")))
        # different timezones, same instant range
        self.assertTrue(timeutil.overlaps(t("09:00"), t("10:00"), datetime(2026, 12, 11, 22, 30, tzinfo=SH), datetime(2026, 12, 11, 23, 0, tzinfo=SH)))

    def test_free_slots(self):
        d = date(2026, 12, 11)
        t = lambda s: timeutil.parse_time_on(s, d, NY)
        busy = [(t("10:00"), t("11:00")), (t("10:30"), t("12:00")), (t("12:10"), t("13:00")), (t("06:00"), t("08:30"))]
        slots = timeutil.free_slots(t("08:00"), t("18:00"), busy, min_minutes=15)
        self.assertEqual([(s.strftime("%H:%M"), e.strftime("%H:%M")) for s, e in slots], [("08:30", "10:00"), ("13:00", "18:00")])

    def test_now_override(self):
        import os
        os.environ["NOUS_NOW"] = "2026-12-11T12:00:00Z"
        try:
            self.assertEqual(timeutil.now(NY).isoformat(), "2026-12-11T07:00:00-05:00")
            self.assertEqual(timeutil.parse_day("tomorrow", NY), date(2026, 12, 12))
        finally:
            del os.environ["NOUS_NOW"]


if __name__ == "__main__":
    unittest.main()
