"""Shared fixtures: an isolated fake calendar + data dir per test."""

import os
import shutil
import tempfile
import unittest
from datetime import datetime

from nous import timeutil
from nous.calendar_backend import FakeBackend

NY = timeutil.get_tz("America/New_York")


def at(day: str, hhmm: str) -> str:
    """ISO string for a New York wall time."""
    return timeutil.parse_time_on(hhmm, datetime.fromisoformat(day).date(), NY).isoformat()


class FakeCalendarCase(unittest.TestCase):
    DAY = "2026-12-11"

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="nous-test-")
        self._env = {k: os.environ.get(k) for k in ("NOUS_DATA_DIR", "NOUS_CAL_BACKEND", "NOUS_TZ", "NOUS_NOW")}
        os.environ["NOUS_DATA_DIR"] = os.path.join(self.tmp, "data")
        os.environ["NOUS_CAL_BACKEND"] = "fake:" + os.path.join(self.tmp, "cal.json")
        os.environ["NOUS_TZ"] = "America/New_York"
        os.environ.pop("NOUS_NOW", None)
        self.be = FakeBackend(os.path.join(self.tmp, "cal.json"))
        self.nous_cal = self.be.create_calendar("Nous")["calendar"]["id"]

    def tearDown(self):
        for k, v in self._env.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        shutil.rmtree(self.tmp, ignore_errors=True)

    def now(self, hhmm: str, day: str | None = None) -> datetime:
        return timeutil.parse_iso(at(day or self.DAY, hhmm))

    def plan(self, *blocks, **extra):
        return {"date": self.DAY, "timezone": "America/New_York", "calendar": "Nous", "blocks": [
            {"key": k, "title": t, "start": s, "end": e} for k, t, s, e in blocks
        ], **extra}

    def nous_events(self):
        return [e for e in self.be._load()["events"] if e["calendar_id"] == self.nous_cal]
