"""Day plans: validation, conflict detection, preview (diff), idempotent apply, verify.

A plan is a JSON working copy of the Nous-managed blocks for one day:

    {
      "plan_id": "2026-12-11",              # default: the date; [A-Za-z0-9._-]
      "date": "2026-12-11",
      "timezone": "Asia/Shanghai",          # optional, default: system timezone
      "calendar": "学习",                    # optional default for blocks without one
      "blocks": [
        {"key": "thesis", "title": "毕设｜v0.11", "calendar": "学习",
         "start": "09:00", "end": "11:30", "notes": "optional", "tag": "research"}
      ]
    }

Each block becomes one event, in its own calendar, carrying the marker URL
nous://plan/<plan_id>/<key>. The calendar is the source of truth: re-applying the
same plan is a no-op, edited blocks become updates, a changed calendar becomes a
move (delete + create), removed blocks become deletes. Blocks that already ended
are never modified unless the plan sets "allow_past": true.
"""

from __future__ import annotations

import hashlib
import json
import re
import statistics
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from nous import store, timeutil
from nous.calendar_backend import Backend, CalendarError

ID_RE = re.compile(r"^[A-Za-z0-9._-]{1,64}$")


class PlanError(ValueError):
    def __init__(self, errors: list[str]):
        super().__init__("; ".join(errors))
        self.errors = errors


@dataclass
class Block:
    key: str
    title: str
    start: datetime
    end: datetime
    calendar: str = ""
    notes: str = ""
    location: str = ""
    tag: str = ""

    @property
    def minutes(self) -> int:
        return timeutil.minutes_between(self.start, self.end)


@dataclass
class Plan:
    plan_id: str
    date: date
    tz: ZoneInfo
    blocks: list[Block]
    allow_past: bool = False
    raw: dict[str, Any] = field(default_factory=dict)

    def marker(self, key: str) -> str:
        return f"nous://plan/{self.plan_id}/{key}"

    @property
    def marker_prefix(self) -> str:
        return f"nous://plan/{self.plan_id}/"


# ----------------------------------------------------------------- parsing


def load_plan_file(path: str | Path) -> dict[str, Any]:
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise PlanError([f"plan file not found: {path}"]) from exc
    except json.JSONDecodeError as exc:
        raise PlanError([f"plan file is not valid JSON: {exc}"]) from exc


def parse_plan(raw: dict[str, Any]) -> tuple[Plan, list[str]]:
    """Validate a plan. Raises PlanError on errors; returns (plan, warnings)."""
    errors: list[str] = []
    warnings: list[str] = []
    if not isinstance(raw, dict):
        raise PlanError(["plan must be a JSON object"])
    try:
        tz = timeutil.get_tz(raw.get("timezone"))
    except timeutil.TimeError as exc:
        raise PlanError([str(exc)]) from exc
    try:
        day = date.fromisoformat(str(raw.get("date", "")))
    except ValueError:
        raise PlanError(["'date' must be YYYY-MM-DD"]) from None
    plan_id = str(raw.get("plan_id") or day.isoformat())
    if not ID_RE.match(plan_id):
        errors.append("plan_id may only contain letters, digits, '.', '_' and '-' (max 64)")
    blocks_raw = raw.get("blocks")
    if not isinstance(blocks_raw, list):
        raise PlanError(errors + ["'blocks' must be a list"])
    default_cal = str(raw.get("calendar") or "")

    blocks: list[Block] = []
    seen: set[str] = set()
    for i, b in enumerate(blocks_raw):
        where = f"blocks[{i}]"
        if not isinstance(b, dict):
            errors.append(f"{where}: must be an object")
            continue
        key = str(b.get("key", ""))
        title = str(b.get("title", "")).strip()
        cal = str(b.get("calendar") or default_cal).strip()
        if not ID_RE.match(key):
            errors.append(f"{where}: 'key' is required ([A-Za-z0-9._-], max 64)")
        elif key in seen:
            errors.append(f"{where}: duplicate key '{key}'")
        seen.add(key)
        if not title:
            errors.append(f"{where}: 'title' is required")
        if not cal:
            errors.append(f"{where} ({key}): 'calendar' is required (on the block or the plan)")
        try:
            start = timeutil.parse_time_on(str(b.get("start", "")), day, tz)
            end = timeutil.parse_time_on(str(b.get("end", "")), day, tz)
        except (timeutil.TimeError, ValueError) as exc:
            errors.append(f"{where} ({key}): {exc}")
            continue
        if timeutil.utc(end) <= timeutil.utc(start):
            errors.append(f"{where} ({key}): end must be after start")
            continue
        if timeutil.utc(end) - timeutil.utc(start) > timedelta(hours=24):
            errors.append(f"{where} ({key}): blocks longer than 24h are not supported")
        for label, dt in (("start", start), ("end", end)):
            if timeutil.is_ambiguous(dt):
                warnings.append(f"{where} ({key}): {label} {dt:%H:%M} is ambiguous (DST fall-back); using the first occurrence")
        blocks.append(Block(key, title, start, end, cal, str(b.get("notes") or ""), str(b.get("location") or ""), str(b.get("tag") or "")))

    ordered = sorted(blocks, key=lambda x: timeutil.utc(x.start))
    for a, b in zip(ordered, ordered[1:]):
        if timeutil.overlaps(a.start, a.end, b.start, b.end):
            errors.append(f"blocks '{a.key}' and '{b.key}' overlap")

    if errors:
        raise PlanError(errors)
    return Plan(plan_id, day, tz, ordered, bool(raw.get("allow_past", False)), raw), warnings


# ----------------------------------------------------------------- helpers


def writable_calendars(backend: Backend) -> list[dict[str, Any]]:
    return [c for c in backend.calendars()["calendars"] if c.get("nous_writable")]


def resolve_calendar(cals: list[dict[str, Any]], name: str) -> dict[str, Any]:
    """Find a Nous-writable calendar by id or exact title."""
    by_id = [c for c in cals if c["id"] == name]
    if by_id:
        return by_id[0]
    matches = [c for c in cals if c["title"] == name]
    if len(matches) > 1:
        raise CalendarError("ambiguous_calendar", f"several writable calendars are named '{name}'; use its id")
    if not matches:
        raise CalendarError(
            "calendar_not_writable",
            f"'{name}' is not a Nous write calendar (writable: {', '.join(c['title'] for c in cals) or 'none'}; see `bin/nous cal policy`)",
        )
    return matches[0]


def _ev_times(e: dict[str, Any]) -> tuple[datetime, datetime]:
    return timeutil.parse_iso(e["start"]), timeutil.parse_iso(e["end"])


def _same_instant(a: str | datetime, b: str | datetime) -> bool:
    a = timeutil.parse_iso(a) if isinstance(a, str) else a
    b = timeutil.parse_iso(b) if isinstance(b, str) else b
    return timeutil.utc(a) == timeutil.utc(b)


def _differs(block: Block, ev: dict[str, Any]) -> list[str]:
    diffs = []
    if ev.get("title", "") != block.title:
        diffs.append("title")
    if not _same_instant(ev["start"], block.start):
        diffs.append("start")
    if not _same_instant(ev["end"], block.end):
        diffs.append("end")
    if (ev.get("notes") or "") != block.notes:
        diffs.append("notes")
    if (ev.get("location") or "") != block.location:
        diffs.append("location")
    return diffs


def _counts_for_conflict(e: dict[str, Any]) -> bool:
    return not e.get("all_day") and e.get("availability") != "free" and e.get("status") != "canceled"


def _summary(e: dict[str, Any], tz: ZoneInfo) -> dict[str, Any]:
    s, en = _ev_times(e)
    out = {
        "id": e.get("id"), "title": e.get("title"), "calendar": e.get("calendar_title"),
        "start": timeutil.to_iso(s.astimezone(tz)), "end": timeutil.to_iso(en.astimezone(tz)),
    }
    for k in ("all_day", "recurring", "managed"):
        if e.get(k):
            out[k] = True
    return out


def _plan_window(plan: Plan) -> tuple[datetime, datetime, datetime, datetime]:
    day_start, day_end = timeutil.day_bounds(plan.date, plan.tz)
    span_start = min([day_start] + [b.start for b in plan.blocks])
    span_end = max([day_end] + [b.end for b in plan.blocks])
    return day_start, day_end, span_start, span_end


def _plan_events(events: list[dict[str, Any]], prefix: str) -> dict[str, list[dict[str, Any]]]:
    """This plan's events by block key, from any calendar."""
    mine: dict[str, list[dict[str, Any]]] = {}
    for e in events:
        url = e.get("url") or ""
        if url.startswith(prefix):
            mine.setdefault(url[len(prefix):], []).append(e)
    return mine


# ----------------------------------------------------------------- preview


def preview(backend: Backend, raw: dict[str, Any], now: datetime | None = None) -> dict[str, Any]:
    plan, warnings = parse_plan(raw)
    tz = plan.tz
    now = now or timeutil.now(tz)
    cals = writable_calendars(backend)
    cal_for = {b.key: resolve_calendar(cals, b.calendar) for b in plan.blocks}

    day_start, day_end, span_start, span_end = _plan_window(plan)
    # One extra day around catches this plan's events that were moved.
    window = backend.events(span_start - timedelta(days=1), span_end + timedelta(days=1))
    mine = _plan_events(window, plan.marker_prefix)
    mine_ids = {e["id"] for evs in mine.values() for e in evs}

    recorded = store.load_plan_state(plan.plan_id).get("events", {})
    ops: list[dict[str, Any]] = []
    errors: list[str] = []

    def fmt(dt: datetime) -> str:
        return timeutil.to_iso(dt.astimezone(tz))

    def ended(ev_end: datetime) -> bool:
        return timeutil.utc(ev_end) <= timeutil.utc(now)

    for b in plan.blocks:
        cal = cal_for[b.key]
        base = {"key": b.key, "title": b.title, "start": fmt(b.start), "end": fmt(b.end),
                "calendar": cal["title"], "calendar_id": cal["id"]}
        existing = mine.get(b.key, [])
        if not existing:
            if ended(b.end) and not plan.allow_past:
                errors.append(f"block '{b.key}' ends in the past ({fmt(b.end)}); remove it or set allow_past")
                continue
            if timeutil.utc(b.start) < timeutil.utc(now):
                warnings.append(f"block '{b.key}' starts in the past")
            ops.append({**base, "action": "create"})
            continue

        rec_id = recorded.get(b.key, {}).get("event_id")
        existing.sort(key=lambda e: (not e.get("managed"), e["id"] != rec_id, e.get("last_modified", "")))
        ev, dups = existing[0], existing[1:]
        for d in dups:
            if d.get("managed"):
                ops.append({"action": "delete_duplicate", "key": b.key, "event_id": d["id"], "title": d["title"],
                            "start": d["start"], "end": d["end"], "calendar": d.get("calendar_title"), "calendar_id": d["calendar_id"]})
        ev_start, ev_end = _ev_times(ev)
        before = {"title": ev["title"], "start": fmt(ev_start), "end": fmt(ev_end), "calendar": ev.get("calendar_title")}
        if not ev.get("managed"):
            ops.append({**base, "action": "unmanaged", "event_id": ev["id"], "before": before})
            warnings.append(f"block '{b.key}' exists in '{ev.get('calendar_title')}', which Nous may not write; left alone")
            continue
        diffs = _differs(b, ev)
        moved = ev["calendar_id"] != cal["id"]
        rec = recorded.get(b.key)
        externally = bool(rec) and (
            rec.get("title") != ev.get("title") or not _same_instant(rec["start"], ev["start"])
            or not _same_instant(rec["end"], ev["end"]) or rec.get("calendar_id", ev["calendar_id"]) != ev["calendar_id"]
        )
        if not diffs and not moved:
            ops.append({**base, "action": "unchanged", "event_id": ev["id"]})
        elif ended(ev_end) and not plan.allow_past:
            ops.append({**base, "action": "keep_past", "event_id": ev["id"], "before": before})
            warnings.append(f"block '{b.key}' already ended in the calendar; it will not be modified")
        elif externally:
            ops.append({**base, "action": "skip_modified", "event_id": ev["id"], "before": before, "changed": diffs + (["calendar"] if moved else [])})
            warnings.append(f"block '{b.key}' was edited outside Nous since last apply; skipped unless --overwrite-modified (or run `plan pull`)")
        elif moved:
            ops.append({**base, "action": "move", "event_id": ev["id"], "before": before, "changed": diffs + ["calendar"]})
        else:
            ops.append({**base, "action": "update", "event_id": ev["id"], "before": before, "changed": diffs})

    plan_keys = {b.key for b in plan.blocks}
    for key, evs in sorted(mine.items()):
        if key in plan_keys:
            continue
        for ev in evs:
            if not ev.get("managed"):
                continue
            s, e = _ev_times(ev)
            item = {"key": key, "title": ev["title"], "start": fmt(s), "end": fmt(e), "event_id": ev["id"],
                    "calendar": ev.get("calendar_title"), "calendar_id": ev["calendar_id"]}
            ops.append({**item, "action": "keep_past" if ended(e) and not plan.allow_past else "delete"})

    if errors:
        raise PlanError(errors)

    # Conflicts: every planned block vs. anything that is not this plan's own event.
    day_events = [e for e in window if timeutil.overlaps(*_ev_times(e), span_start, span_end)]
    others = [e for e in day_events if e["id"] not in mine_ids and _counts_for_conflict(e)]
    conflicts = []
    for b in plan.blocks:
        if not any(o["key"] == b.key and o["action"] in ("create", "update", "move", "unchanged") for o in ops):
            continue
        for e in others:
            if timeutil.overlaps(b.start, b.end, *_ev_times(e)):
                conflicts.append({"key": b.key, "block": b.title, "with": _summary(e, tz)})

    fixed = [_summary(e, tz) for e in day_events if e["id"] not in mine_ids and timeutil.overlaps(*_ev_times(e), day_start, day_end)]

    stats: dict[str, int] = {}
    for b in plan.blocks:
        tag = b.tag or "untagged"
        stats[tag] = stats.get(tag, 0) + b.minutes

    counts: dict[str, int] = {}
    for o in ops:
        counts[o["action"]] = counts.get(o["action"], 0) + 1

    fingerprint = json.dumps({"plan": plan.plan_id, "ops": ops, "conflicts": conflicts}, sort_keys=True, ensure_ascii=False)
    return {
        "plan_id": plan.plan_id,
        "date": plan.date.isoformat(),
        "timezone": tz.key,
        "now": fmt(now),
        "ops": ops,
        "counts": counts,
        "conflicts": conflicts,
        "fixed_events": fixed,
        "minutes_by_tag": stats,
        "warnings": warnings,
        "preview_hash": hashlib.sha256(fingerprint.encode()).hexdigest()[:12],
    }


# ------------------------------------------------------------------- apply


def _to_helper_ops(plan: Plan, pv: dict[str, Any], overwrite_modified: bool) -> list[tuple[dict[str, Any], dict[str, Any]]]:
    """(preview op, helper op) pairs. A move is a delete followed by a create."""
    by_key = {b.key: b for b in plan.blocks}
    out = []
    for o in pv["ops"]:
        action = o["action"]
        if action == "skip_modified" and overwrite_modified:
            action = "move" if "calendar" in o.get("changed", []) else "update"
        if action in ("create", "update", "move"):
            b = by_key[o["key"]]
            fields = {
                "title": b.title, "start": timeutil.to_iso(b.start), "end": timeutil.to_iso(b.end),
                "notes": b.notes or None, "location": b.location or None, "timezone": plan.tz.key,
            }
            create = {"op": "create", "calendar_id": o["calendar_id"], "marker": plan.marker(b.key), **fields}
            if action == "create":
                out.append((o, create))
            elif action == "update":
                out.append((o, {"op": "update", "event_id": o["event_id"], "marker": plan.marker(b.key), **fields}))
            else:
                out.append(({**o, "action": "move_out"}, {"op": "delete", "event_id": o["event_id"], "marker": plan.marker(b.key)}))
                out.append(({**o, "action": "move_in"}, create))
        elif action in ("delete", "delete_duplicate"):
            out.append((o, {"op": "delete", "event_id": o["event_id"], "marker": plan.marker(o["key"])}))
    return out


def apply(
    backend: Backend,
    raw: dict[str, Any],
    confirm: str,
    allow_conflicts: bool = False,
    overwrite_modified: bool = False,
    now: datetime | None = None,
) -> dict[str, Any]:
    pv = preview(backend, raw, now=now)
    if confirm != pv["preview_hash"]:
        return {"ok": False, "error": "stale_preview", "message": "calendar or plan changed since the preview; show the new preview and confirm again", "preview": pv}
    if pv["conflicts"] and not allow_conflicts:
        return {"ok": False, "error": "conflicts", "message": "plan conflicts with existing events; resolve them or pass --allow-conflicts after the user agrees", "preview": pv}

    plan, _ = parse_plan(raw)
    pairs = _to_helper_ops(plan, pv, overwrite_modified)
    # A move only creates the new event if the old one was deleted (avoids duplicates).
    results: list[dict[str, Any]] = []
    if pairs:
        first = [p for p in pairs if p[0]["action"] != "move_in"]
        res_first = backend.apply([op for _, op in first])
        moved_ok = {o["key"] for (o, _), r in zip(first, res_first) if o["action"] == "move_out" and r.get("ok")}
        second = [p for p in pairs if p[0]["action"] == "move_in" and p[0]["key"] in moved_ok]
        res_second = backend.apply([op for _, op in second]) if second else []
        pairs = first + second
        results = res_first + res_second

    state = store.load_plan_state(plan.plan_id)
    events_state = state.setdefault("events", {})
    outcome = []
    for (o, op), r in zip(pairs, results):
        item = {"action": o["action"], "key": o["key"], "title": o.get("title"), "calendar": o.get("calendar"), "ok": r.get("ok", False)}
        if r.get("ok"):
            if op["op"] in ("create", "update"):
                ev = r["event"]
                events_state[o["key"]] = {"event_id": ev["id"], "calendar_id": ev["calendar_id"], "title": ev["title"], "start": ev["start"], "end": ev["end"]}
                item["event_id"] = ev["id"]
            elif o["action"] in ("delete", "move_out"):
                events_state.pop(o["key"], None)
        else:
            item["error"] = r.get("error")
        outcome.append(item)
    for o in pv["ops"]:  # remember unchanged blocks too (e.g. after state loss)
        if o["action"] == "unchanged" and o["key"] not in events_state:
            events_state[o["key"]] = {"event_id": o["event_id"], "calendar_id": o["calendar_id"], "title": o["title"], "start": o["start"], "end": o["end"]}
    state["plan"] = raw
    state["last_applied_at"] = timeutil.to_iso(timeutil.now(plan.tz))
    store.save_plan_state(plan.plan_id, state)

    verification = verify(backend, raw, now=now)
    failed = [x for x in outcome if not x["ok"]]
    result = {
        "ok": not failed and verification["ok"],
        "plan_id": plan.plan_id,
        "results": outcome,
        "succeeded": len(outcome) - len(failed),
        "failed": len(failed),
        "verification": verification,
        "warnings": pv["warnings"],
    }
    if failed:
        result["retry_hint"] = "re-run `plan preview` then `plan apply`; succeeded operations are idempotent and will show as unchanged"
    store.append_log("calendar", {"action": "plan.apply", "plan_id": plan.plan_id, "preview_hash": pv["preview_hash"], "results": outcome, "verification_ok": verification["ok"]})
    return result


def verify(backend: Backend, raw: dict[str, Any], now: datetime | None = None) -> dict[str, Any]:
    """Re-read the calendar and check every block exists exactly once as planned."""
    plan, _ = parse_plan(raw)
    now = now or timeutil.now(plan.tz)
    cals = writable_calendars(backend)
    _, _, span_start, span_end = _plan_window(plan)
    by_key = _plan_events(backend.events(span_start - timedelta(days=1), span_end + timedelta(days=1)), plan.marker_prefix)
    problems = []
    for b in plan.blocks:
        found = by_key.get(b.key, [])
        if not found:
            problems.append({"key": b.key, "problem": "missing"})
        elif len(found) > 1:
            problems.append({"key": b.key, "problem": "duplicate", "count": len(found)})
        else:
            ev = found[0]
            diffs = _differs(b, ev)
            if ev["calendar_id"] != resolve_calendar(cals, b.calendar)["id"]:
                diffs.append("calendar")
            if diffs and not (timeutil.utc(_ev_times(ev)[1]) <= timeutil.utc(now) and not plan.allow_past):
                problems.append({"key": b.key, "problem": "mismatch", "fields": diffs})
    plan_keys = {b.key for b in plan.blocks}
    for key, found in by_key.items():
        if key not in plan_keys:
            future = [e for e in found if timeutil.utc(_ev_times(e)[1]) > timeutil.utc(now) or plan.allow_past]
            if future:
                problems.append({"key": key, "problem": "unexpected", "count": len(future)})
    return {"ok": not problems, "checked_blocks": len(plan.blocks), "problems": problems,
            "note": "verified on this Mac via EventKit; iPhone delivery depends on iCloud sync"}


# -------------------------------------------------------------------- pull


def pull(backend: Backend, day: date, tz: ZoneInfo, plan_id: str | None = None) -> dict[str, Any]:
    """Rebuild the plan working copy for a day from the calendar (source of truth)."""
    plan_id = plan_id or day.isoformat()
    prefix = f"nous://plan/{plan_id}/"
    day_start, day_end = timeutil.day_bounds(day, tz)
    evs = [e for e in backend.events(day_start - timedelta(days=1), day_end + timedelta(days=1))
           if (e.get("url") or "").startswith(prefix) and e.get("managed")]
    evs.sort(key=lambda e: timeutil.utc(timeutil.parse_iso(e["start"])))
    path = store.plans_dir() / f"{plan_id}.json"
    previous_raw: dict[str, Any] = {}
    if path.exists():
        try:
            previous_raw = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            previous_raw = {}
    previous = {b.get("key"): b for b in previous_raw.get("blocks", []) if isinstance(b, dict)}
    blocks = []
    for e in evs:
        key = e["url"][len(prefix):]
        s, en = _ev_times(e)
        blk = {"key": key, "title": e["title"], "calendar": e.get("calendar_title"),
               "start": _hhmm(s.astimezone(tz), day), "end": _hhmm(en.astimezone(tz), day)}
        if e.get("notes"):
            blk["notes"] = e["notes"]
        if e.get("location"):
            blk["location"] = e["location"]
        if previous.get(key, {}).get("tag"):
            blk["tag"] = previous[key]["tag"]
        blocks.append(blk)
    plan: dict[str, Any] = {"plan_id": plan_id, "date": day.isoformat(), "timezone": tz.key, "blocks": blocks}
    if previous_raw.get("allow_past"):
        plan["allow_past"] = True

    # Re-baseline state so pulled (user-edited) values are no longer "external edits".
    state = store.load_plan_state(plan_id)
    state["events"] = {e["url"][len(prefix):]: {"event_id": e["id"], "calendar_id": e["calendar_id"], "title": e["title"],
                                                 "start": e["start"], "end": e["end"]} for e in evs}
    store.save_plan_state(plan_id, state)
    return plan


def _hhmm(dt: datetime, day: date) -> str:
    """HH:MM relative to `day` when unambiguous; otherwise a full ISO datetime."""
    delta = (dt.date() - day).days
    if delta in (0, 1) and not timeutil.is_ambiguous(dt):
        return f"{dt.hour + 24 * delta:02d}:{dt.minute:02d}"
    return timeutil.to_iso(dt)


# ----------------------------------------------------------------- history

_NORM_STRIP = re.compile(r"[\s|｜:：\-_·•,，.。/\\()（）\[\]【】]+")


def _norm(s: str) -> str:
    return _NORM_STRIP.sub("", s.lower())


def _bigrams(s: str) -> set[str]:
    return {s[i:i + 2] for i in range(len(s) - 1)} if len(s) > 1 else {s}


def similarity(query: str, title: str) -> float:
    """0..1 match score between a user's phrase and a past event title."""
    q, t = _norm(query), _norm(title)
    if not q or not t:
        return 0.0
    if q == t:
        return 1.0
    if q in t or t in q:
        return 0.9
    qd, td = re.sub(r"\d+", "#", q), re.sub(r"\d+", "#", t)  # same series, other version
    if qd in td or td in qd:
        return 0.8
    a, b = _bigrams(q), _bigrams(t)
    return round(2 * len(a & b) / (len(a) + len(b)), 2)


def history(
    events: list[dict[str, Any]],
    tz: ZoneInfo,
    query: str | None = None,
    limit: int = 40,
    min_score: float = 0.34,
) -> list[dict[str, Any]]:
    """Aggregate past events by (title, calendar): how often, when, how long."""
    groups: dict[tuple[str, str], list[dict[str, Any]]] = {}
    for e in events:
        if e.get("all_day") or not e.get("title"):
            continue
        groups.setdefault((e["title"], e.get("calendar_title", "")), []).append(e)
    rows = []
    for (title, cal), evs in groups.items():
        starts = [timeutil.parse_iso(e["start"]).astimezone(tz) for e in evs]
        mins = [timeutil.minutes_between(*_ev_times(e)) for e in evs]
        start_min = int(statistics.median(s.hour * 60 + s.minute for s in starts))
        row = {
            "title": title, "calendar": cal, "count": len(evs),
            "last": max(starts).date().isoformat(),
            "typical_start": f"{start_min // 60:02d}:{start_min % 60:02d}",
            "typical_minutes": int(statistics.median(mins)),
        }
        if any(e.get("managed") for e in evs):
            row["by_nous"] = sum(1 for e in evs if e.get("managed"))
        if query:
            row["score"] = similarity(query, title)
            if row["score"] < min_score:
                continue
        rows.append(row)
    if query:
        rows.sort(key=lambda r: (r["score"], r["last"]), reverse=True)
    else:
        rows.sort(key=lambda r: (r["last"], r["count"]), reverse=True)
    return rows[:limit]
