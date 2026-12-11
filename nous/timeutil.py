"""Deterministic date/time handling.

Rules:
* All comparisons and durations are computed in UTC. Python ignores UTC
  offsets when subtracting/comparing two datetimes that share the same tzinfo
  object, which silently breaks around DST transitions.
* Local wall-clock times in plans are resolved against an IANA timezone;
  non-existent local times (DST spring-forward gap) are rejected.
"""

from __future__ import annotations

import os
import re
from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

UTC = timezone.utc


class TimeError(ValueError):
    pass


def system_timezone_name() -> str:
    override = os.environ.get("NOUS_TZ")
    if override:
        return override
    try:
        target = os.readlink("/etc/localtime")
        if "zoneinfo/" in target:
            return target.split("zoneinfo/", 1)[1]
    except OSError:
        pass
    return os.environ.get("TZ") or "UTC"


def get_tz(name: str | None = None) -> ZoneInfo:
    name = name or system_timezone_name()
    try:
        return ZoneInfo(name)
    except Exception as exc:  # ZoneInfoNotFoundError, ValueError
        raise TimeError(f"unknown timezone: {name}") from exc


def now(tz: ZoneInfo | None = None) -> datetime:
    """Current time; NOUS_NOW (ISO with offset) overrides it for tests/evals."""
    tz = tz or get_tz()
    fixed = os.environ.get("NOUS_NOW")
    if fixed:
        return parse_iso(fixed).astimezone(tz)
    return datetime.now(tz)


def parse_iso(value: str) -> datetime:
    try:
        dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise TimeError(f"invalid ISO datetime: {value}") from exc
    if dt.tzinfo is None:
        raise TimeError(f"datetime needs a UTC offset: {value}")
    return dt


def to_iso(dt: datetime) -> str:
    return dt.isoformat(timespec="seconds")


def localize(day: date, hh: int, mm: int, tz: ZoneInfo) -> datetime:
    """Wall-clock time on `day` (hh may be >= 24 meaning following days)."""
    extra_days, hh = divmod(hh, 24)
    d = day + timedelta(days=extra_days)
    naive = datetime.combine(d, time(hh, mm))
    aware = naive.replace(tzinfo=tz, fold=0)
    # Round-trip through UTC: a non-existent local time won't map back.
    back = aware.astimezone(UTC).astimezone(tz)
    if back.replace(tzinfo=None) != naive:
        raise TimeError(f"{naive:%Y-%m-%d %H:%M} does not exist in {tz.key} (DST transition)")
    return aware


def is_ambiguous(dt: datetime) -> bool:
    """True when a local wall time occurs twice (DST fall-back)."""
    if dt.tzinfo is None:
        return False
    return dt.replace(fold=0).utcoffset() != dt.replace(fold=1).utcoffset()


_HHMM = re.compile(r"^(\d{1,2}):(\d{2})$")


def parse_time_on(value: str, day: date, tz: ZoneInfo) -> datetime:
    """Parse 'HH:MM' (HH may be 24..47 for the next day) or an ISO datetime."""
    m = _HHMM.match(value.strip())
    if m:
        hh, mm = int(m.group(1)), int(m.group(2))
        if mm > 59 or hh > 47:
            raise TimeError(f"invalid time: {value}")
        return localize(day, hh, mm, tz)
    if "T" in value:
        dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            naive = dt
            aware = naive.replace(tzinfo=tz)
            if aware.astimezone(UTC).astimezone(tz).replace(tzinfo=None) != naive:
                raise TimeError(f"{value} does not exist in {tz.key} (DST transition)")
            return aware
        return dt.astimezone(tz)
    raise TimeError(f"expected HH:MM or ISO datetime, got: {value}")


def parse_day(value: str, tz: ZoneInfo) -> date:
    v = value.strip().lower()
    today = now(tz).date()
    if v == "today":
        return today
    if v == "tomorrow":
        return today + timedelta(days=1)
    if v == "yesterday":
        return today - timedelta(days=1)
    try:
        return date.fromisoformat(v)
    except ValueError as exc:
        raise TimeError(f"invalid date (YYYY-MM-DD/today/tomorrow): {value}") from exc


def day_bounds(day: date, tz: ZoneInfo) -> tuple[datetime, datetime]:
    """[local midnight, next local midnight) — 23 or 25 hours on DST days."""
    start = datetime.combine(day, time(0, 0)).replace(tzinfo=tz)
    end = datetime.combine(day + timedelta(days=1), time(0, 0)).replace(tzinfo=tz)
    return start, end


def utc(dt: datetime) -> datetime:
    return dt.astimezone(UTC)


def minutes_between(a: datetime, b: datetime) -> int:
    return int((utc(b) - utc(a)).total_seconds() // 60)


def overlaps(a_start: datetime, a_end: datetime, b_start: datetime, b_end: datetime) -> bool:
    """Half-open interval overlap: back-to-back events do not conflict."""
    return utc(a_start) < utc(b_end) and utc(b_start) < utc(a_end)


def free_slots(
    window_start: datetime,
    window_end: datetime,
    busy: list[tuple[datetime, datetime]],
    min_minutes: int = 15,
) -> list[tuple[datetime, datetime]]:
    tz = window_start.tzinfo
    ws, we = utc(window_start), utc(window_end)
    intervals = sorted((max(utc(s), ws), min(utc(e), we)) for s, e in busy if utc(e) > ws and utc(s) < we)
    slots = []
    cursor = ws
    for s, e in intervals:
        if s > cursor and (s - cursor) >= timedelta(minutes=min_minutes):
            slots.append((cursor, s))
        cursor = max(cursor, e)
    if we > cursor and (we - cursor) >= timedelta(minutes=min_minutes):
        slots.append((cursor, we))
    return [(s.astimezone(tz), e.astimezone(tz)) for s, e in slots]
