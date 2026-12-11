"""Writing to the user's own category calendars, moving blocks between them,
and learning titles/calendars from past events."""

import json
import os
import subprocess
from datetime import date
from pathlib import Path

from nous import planner
from tests.support import NY, FakeCalendarCase, at

ROOT = Path(__file__).resolve().parent.parent


def actions(pv):
    return {o["key"]: o["action"] for o in pv["ops"]}


class CategoryCalendarTest(FakeCalendarCase):
    def setUp(self):
        super().setUp()
        st = self.be._load()
        st["calendars"] += [
            {"id": "CAL-STUDY", "title": "学习", "type": "calDAV", "allows_modifications": True},
            {"id": "CAL-SPORT", "title": "运动", "type": "calDAV", "allows_modifications": True},
            {"id": "CAL-HOL", "title": "US Holidays", "type": "subscription", "allows_modifications": False, "subscribed": True},
        ]
        self.be._save(st)

    def cli(self, *args, expect=0):
        env = dict(os.environ, NOUS_NOW=at(self.DAY, "07:00"))
        p = subprocess.run([str(ROOT / "bin/nous"), *args], capture_output=True, text=True, env=env)
        self.assertEqual(p.returncode, expect, p.stdout + p.stderr)
        return json.loads(p.stdout)

    def allow(self, *names):
        return self.cli("cal", "allow", *names)

    def apply_ok(self, raw, now):
        pv = planner.preview(self.be, raw, now=now)
        res = planner.apply(self.be, raw, confirm=pv["preview_hash"], now=now)
        self.assertTrue(res["ok"], res)
        return pv, res

    def cal_of(self, key):
        return [e["calendar_id"] for e in self.be._load()["events"] if (e.get("url") or "").endswith("/" + key)]

    def test_allow_and_revoke(self):
        self.assertEqual(set(self.allow("学习", "运动")["writable"]), {"Nous", "学习", "运动"})
        self.assertEqual(self.cli("cal", "allow", "US Holidays", expect=3)["error"], "read_only_calendar")
        self.assertEqual(self.cli("cal", "allow", "不存在", expect=3)["error"], "not_found")
        self.assertEqual(set(self.cli("cal", "allow", "--remove", "Nous")["writable"]), {"学习", "运动"})
        pol = self.cli("cal", "policy")
        self.assertIn("US Holidays", pol["read_only"])

    def test_blocks_go_to_their_own_calendars(self):
        self.allow("学习", "运动")
        raw = {"date": self.DAY, "timezone": "America/New_York", "blocks": [
            {"key": "thesis", "title": "毕设｜v0.11", "calendar": "学习", "start": "09:00", "end": "11:00"},
            {"key": "gym", "title": "无氧训练", "calendar": "运动", "start": "16:00", "end": "17:30"},
        ]}
        pv, _ = self.apply_ok(raw, self.now("07:00"))
        self.assertEqual({o["key"]: o["calendar"] for o in pv["ops"]}, {"thesis": "学习", "gym": "运动"})
        self.assertEqual(self.cal_of("thesis"), ["CAL-STUDY"])
        self.assertEqual(self.cal_of("gym"), ["CAL-SPORT"])

    def test_unknown_or_readonly_calendar_rejected(self):
        self.allow("学习")
        for cal in ("运动", "US Holidays", "nope"):
            raw = {"date": self.DAY, "blocks": [{"key": "a", "title": "A", "calendar": cal, "start": "09:00", "end": "10:00"}]}
            with self.assertRaises(planner.CalendarError):
                planner.preview(self.be, raw, now=self.now("07:00"))
        with self.assertRaises(planner.PlanError):  # no calendar at all
            planner.preview(self.be, {"date": self.DAY, "blocks": [{"key": "a", "title": "A", "start": "09:00", "end": "10:00"}]})

    def test_change_calendar_moves_event(self):
        self.allow("运动")
        raw = self.plan(("gym", "健身｜无氧训练", "16:00", "17:30"))
        self.apply_ok(raw, self.now("07:00"))
        raw["blocks"][0].update(title="无氧训练", calendar="运动")
        pv, res = self.apply_ok(raw, self.now("08:00"))
        self.assertEqual(actions(pv), {"gym": "move"})
        self.assertEqual([r["action"] for r in res["results"]], ["move_out", "move_in"])
        self.assertEqual(self.cal_of("gym"), ["CAL-SPORT"])
        pv = planner.preview(self.be, raw, now=self.now("08:05"))
        self.assertEqual(actions(pv), {"gym": "unchanged"})  # idempotent after the move

    def test_ended_events_move_only_with_allow_past(self):
        self.allow("运动")
        raw = self.plan(("gym", "健身｜无氧训练", "08:00", "09:00"))
        self.apply_ok(raw, self.now("07:00"))
        raw["blocks"][0].update(title="无氧训练", calendar="运动")
        self.assertEqual(actions(planner.preview(self.be, raw, now=self.now("12:00"))), {"gym": "keep_past"})
        raw["allow_past"] = True
        self.apply_ok(raw, self.now("12:00"))
        self.assertEqual(self.cal_of("gym"), ["CAL-SPORT"])

    def test_marker_in_non_writable_calendar_is_left_alone(self):
        self.allow("运动")
        raw = self.plan(("gym", "无氧训练", "16:00", "17:00"), calendar="运动")
        self.apply_ok(raw, self.now("07:00"))
        self.allow("--remove", "运动")  # user revokes 运动 later
        pv = planner.preview(self.be, self.plan(("gym", "无氧训练", "16:00", "17:00")), now=self.now("08:00"))
        self.assertEqual(actions(pv), {"gym": "unmanaged"})  # not recreated, not touched
        res = planner.apply(self.be, self.plan(("gym", "无氧训练", "16:00", "17:00")), confirm=pv["preview_hash"], now=self.now("08:00"))
        self.assertEqual(res["results"], [])
        self.assertEqual(self.cal_of("gym"), ["CAL-SPORT"])

    def test_user_events_in_allowed_calendar_stay_untouchable(self):
        self.allow("运动")
        mine = self.be.add_event("CAL-SPORT", "无氧训练", at(self.DAY, "18:00"), at(self.DAY, "19:00"))
        r = self.be.apply([{"op": "delete", "event_id": mine["id"], "marker": "nous://plan/x/y"}])[0]
        self.assertEqual(r["error"]["code"], "refused")
        pv = planner.preview(self.be, self.plan(("gym", "无氧训练", "18:30", "19:30"), calendar="运动"), now=self.now("07:00"))
        self.assertEqual(pv["conflicts"][0]["with"]["title"], "无氧训练")

    def test_pull_keeps_calendars(self):
        self.allow("学习", "运动")
        raw = {"date": self.DAY, "timezone": "America/New_York", "blocks": [
            {"key": "thesis", "title": "毕设｜v0.11", "calendar": "学习", "start": "09:00", "end": "11:00"},
            {"key": "gym", "title": "无氧训练", "calendar": "运动", "start": "16:00", "end": "17:30"}]}
        self.apply_ok(raw, self.now("07:00"))
        pulled = planner.pull(self.be, date(2026, 12, 11), NY)
        self.assertEqual([(b["key"], b["calendar"]) for b in pulled["blocks"]], [("thesis", "学习"), ("gym", "运动")])
        self.assertEqual(actions(planner.preview(self.be, pulled, now=self.now("07:30"))), {"thesis": "unchanged", "gym": "unchanged"})


class HistoryTest(FakeCalendarCase):
    def seed(self):
        for d, t, cal, s, e in [
            ("2026-12-01", "无氧训练", "CAL-HOME", "16:00", "17:30"),
            ("2026-12-03", "无氧训练", "CAL-HOME", "16:30", "18:00"),
            ("2026-12-05", "无氧训练", "CAL-HOME", "16:00", "17:30"),
            ("2026-12-04", "有氧｜跑步", "CAL-HOME", "07:00", "07:45"),
            ("2026-12-02", "毕设｜v0.9 baseline", "CAL-WORK", "09:00", "12:00"),
            ("2026-12-08", "毕设｜v0.10 消融实验", "CAL-WORK", "09:00", "11:00"),
            ("2026-12-06", "雅思口语", "CAL-WORK", "20:00", "21:00"),
        ]:
            self.be.add_event(cal, t, at(d, s), at(d, e))
        self.be.add_event("CAL-HOME", "Holiday", at("2026-12-07", "00:00"), at("2026-12-08", "00:00"), all_day=True)

    def test_similarity(self):
        self.assertEqual(planner.similarity("无氧训练", "无氧训练"), 1.0)
        self.assertGreaterEqual(planner.similarity("健身无氧训练", "无氧训练"), 0.9)
        self.assertGreaterEqual(planner.similarity("毕设v0.11", "毕设｜v0.10 消融实验"), 0.8)
        self.assertLess(planner.similarity("无氧训练", "雅思口语"), 0.34)

    def test_history_aggregates_and_matches(self):
        self.seed()
        evs = self.be.events(self.now("00:00", "2026-11-01"), self.now("00:00", "2026-12-11"))
        rows = planner.history(evs, NY)
        gym = next(r for r in rows if r["title"] == "无氧训练")
        self.assertEqual((gym["count"], gym["calendar"], gym["typical_start"], gym["typical_minutes"], gym["last"]),
                         (3, "Home", "16:00", 90, "2026-12-05"))
        self.assertNotIn("Holiday", [r["title"] for r in rows])  # all-day ignored
        self.assertEqual(rows[0]["title"], "毕设｜v0.10 消融实验")  # most recent first

        hits = planner.history(evs, NY, query="健身无氧训练")
        self.assertEqual(hits[0]["title"], "无氧训练")
        hits = planner.history(evs, NY, query="毕设v0.11")
        self.assertEqual([h["title"] for h in hits[:2]], ["毕设｜v0.10 消融实验", "毕设｜v0.9 baseline"])

    def test_history_cli(self):
        self.seed()
        env = dict(os.environ, NOUS_NOW=at("2026-12-11", "08:00"))
        p = subprocess.run([str(ROOT / "bin/nous"), "cal", "history", "-q", "无氧"], capture_output=True, text=True, env=env)
        out = json.loads(p.stdout)
        self.assertEqual(out["titles"][0]["title"], "无氧训练")
        self.assertEqual(out["titles"][0]["calendar"], "Home")
