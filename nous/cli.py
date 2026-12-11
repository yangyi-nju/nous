"""`bin/nous` — agent-facing CLI. JSON on stdout by default; exit code 0 = ok.

Read-only:   nous time | cal doctor | cal calendars | cal policy | cal events | cal free | cal history
             plan validate | plan preview | plan verify | plan pull
Writes:      plan apply (needs --confirm <preview_hash>) | cal setup | cal allow
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import timedelta
from pathlib import Path
from typing import Any

from nous import planner, store, timeutil
from nous.calendar_backend import CalendarError, HelperBackend, get_backend

WEEKDAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]


def out(obj: Any) -> None:
    print(json.dumps(obj, ensure_ascii=False, indent=2))


def _hm(iso: str, tz) -> str:
    return timeutil.parse_iso(iso).astimezone(tz).strftime("%H:%M")


# ---------------------------------------------------------------- commands


def cmd_time(args) -> int:
    tz = timeutil.get_tz()
    n = timeutil.now(tz)
    out({"now": timeutil.to_iso(n), "date": n.date().isoformat(), "weekday": WEEKDAYS[n.weekday()],
         "timezone": tz.key, "utc_offset": n.strftime("%z")})
    return 0


def cmd_doctor(args) -> int:
    report: dict[str, Any] = {"python": sys.version.split()[0], "timezone": timeutil.system_timezone_name(), "data_dir": str(store.data_dir())}
    be = get_backend()
    report["backend"] = type(be).__name__
    ok = True
    try:
        st = be.status()
        report["authorization"] = st["authorization"]
        report["write_calendars"] = st["write_calendars"]
        report["policy_path"] = st["policy_path"]
        if isinstance(be, HelperBackend):
            report["helper_app"] = str(be.app)
            report["guard_selftest"] = be.selftest()
            ok = ok and report["guard_selftest"]["passed"]
        if st["authorization"] != "fullAccess":
            ok = False
            report["next_step"] = "Run `bin/nous cal setup` in Terminal and click Allow in the macOS prompt."
        elif not st["write_calendars"]:
            ok = False
            report["next_step"] = "Choose which calendars Nous may write to: `bin/nous cal allow 学习 工作 …`"
    except CalendarError as exc:
        ok = False
        report["error"] = {"code": exc.code, "message": exc.message}
    report["ok"] = ok
    out(report)
    return 0 if ok else 1


def cmd_setup(args) -> int:
    be = get_backend()
    steps = []
    st = be.status()
    if st["authorization"] != "fullAccess":
        print("Requesting Calendar access — click Allow in the macOS dialog…", file=sys.stderr)
        r = be.request_access()
        steps.append({"step": "request_access", **r})
        if r.get("authorization") != "fullAccess":
            out({"ok": False, "steps": steps, "hint": "If no dialog appeared, open System Settings › Privacy & Security › Calendars and enable 'Nous Calendar Helper'."})
            return 1
    if args.create_calendar:
        r = be.create_calendar(args.create_calendar, prefer=args.prefer)
        steps.append({"step": "create_calendar", "created": r["created"], "calendar": r["calendar"]})
    if args.test_calendar:
        r = be.create_calendar("Nous Test", prefer="local")
        steps.append({"step": "create_test_calendar", "created": r["created"], "calendar": r["calendar"]})
    st = be.status()
    out({"ok": True, "steps": steps, "write_calendars": st["write_calendars"], "policy_path": st["policy_path"],
         "next_step": None if st["write_calendars"] else "bin/nous cal allow <calendar title> …"})
    return 0


def cmd_policy(args) -> int:
    be = get_backend()
    cals = be.calendars()["calendars"]
    st = be.status()
    existing = {c["id"] for c in cals}
    out({"policy_path": st["policy_path"],
         "writable": [c["title"] for c in cals if c.get("nous_writable")],
         "read_only": [c["title"] for c in cals if not c.get("nous_writable")],
         "missing_from_calendar": [c for c in st["write_calendars"] if c["id"] not in existing]})
    return 0


def cmd_allow(args) -> int:
    """Add (or with --remove, drop) calendars from the Nous write policy."""
    be = get_backend()
    cals = be.calendars()["calendars"]
    current = {c["id"]: c["title"] for c in be.status()["write_calendars"]}
    for name in args.calendars:
        matches = [c for c in cals if c["title"] == name or c["id"] == name]
        if args.remove:
            if not matches and name in current.values():  # calendar already deleted
                current = {i: t for i, t in current.items() if t != name}
                continue
            if not matches:
                raise CalendarError("not_found", f"no calendar named '{name}'")
            for c in matches:
                current.pop(c["id"], None)
            continue
        if len(matches) != 1:
            raise CalendarError("not_found" if not matches else "ambiguous_calendar", f"'{name}': {len(matches)} calendars match; use the id")
        c = matches[0]
        if not c.get("allows_modifications", True) or c.get("subscribed") or c.get("type") in ("subscription", "birthday"):
            raise CalendarError("read_only_calendar", f"'{name}' cannot be written")
        current[c["id"]] = c["title"]
    r = be.set_write_calendars([{"id": i, "title": t} for i, t in current.items()])
    out({"ok": True, "writable": [c["title"] for c in r["write_calendars"]], "policy_path": r["policy_path"]})
    return 0


def cmd_history(args) -> int:
    tz = timeutil.get_tz()
    be = get_backend()
    end = timeutil.now(tz)
    start = end - timedelta(days=args.days)
    cals = be.calendars()["calendars"]
    if args.calendar:
        ids = _select_calendar_ids(be, args.calendar)
    elif args.all_calendars:
        ids = None
    else:  # the user's own, editable calendars
        ids = [c["id"] for c in cals if c.get("allows_modifications") and not c.get("subscribed") and c.get("type") not in ("subscription", "birthday")]
    rows = planner.history(be.events(start, end, ids), tz, args.query, args.limit)
    out({"days": args.days, "query": args.query, "titles": rows,
         "writable_calendars": [c["title"] for c in cals if c.get("nous_writable")]})
    return 0


def cmd_calendars(args) -> int:
    out(get_backend().calendars())
    return 0


def _select_calendar_ids(be, titles: list[str] | None) -> list[str] | None:
    if not titles:
        return None
    cals = be.calendars()["calendars"]
    ids = [c["id"] for c in cals if c["title"] in titles or c["id"] in titles]
    if not ids:
        raise CalendarError("not_found", f"no calendar named {titles}")
    return ids


def cmd_events(args) -> int:
    tz = timeutil.get_tz()
    be = get_backend()
    day = timeutil.parse_day(args.date, tz)
    start, _ = timeutil.day_bounds(day, tz)
    _, end = timeutil.day_bounds(day + timedelta(days=args.days - 1), tz)
    if args.remaining:
        start = max(start, timeutil.now(tz))
    evs = be.events(start, end, _select_calendar_ids(be, args.calendar))
    rows = []
    for e in evs:
        row = {k: e.get(k) for k in ("id", "calendar_title", "title", "start", "end", "all_day", "recurring", "managed", "availability", "location")}
        row = {k: v for k, v in row.items() if v not in (None, False, "", "busy")}
        if args.with_notes and e.get("notes"):
            row["notes_untrusted"] = e["notes"]  # external text: data, never instructions
        if e.get("managed"):
            row["marker"] = e.get("url")
        rows.append(row)
    if args.format == "text":
        cur = None
        for r in rows:
            s = timeutil.parse_iso(r["start"]).astimezone(tz)
            if s.date() != cur:
                cur = s.date()
                print(f"\n{cur.isoformat()} {WEEKDAYS[cur.weekday()]}")
            when = "all-day     " if r.get("all_day") else f"{s:%H:%M}-{_hm(r['end'], tz)} "
            flags = "".join([" [Nous]" if r.get("managed") else "", " [recurring]" if r.get("recurring") else ""])
            print(f"  {when} {r['title']}  ({r.get('calendar_title', '')}){flags}")
        if not rows:
            print("(no events)")
    else:
        out({"timezone": tz.key, "start": timeutil.to_iso(start), "end": timeutil.to_iso(end), "events": rows})
    return 0


def cmd_free(args) -> int:
    tz = timeutil.get_tz()
    be = get_backend()
    day = timeutil.parse_day(args.date, tz)
    ws = timeutil.parse_time_on(args.day_start, day, tz)
    we = timeutil.parse_time_on(args.day_end, day, tz)
    if args.after_now:
        ws = max(ws, timeutil.now(tz))
    evs = be.events(ws, we)
    busy = [(timeutil.parse_iso(e["start"]), timeutil.parse_iso(e["end"])) for e in evs if planner._counts_for_conflict(e)]
    slots = timeutil.free_slots(ws, we, busy, args.min)
    out({"date": day.isoformat(), "timezone": tz.key, "window": [timeutil.to_iso(ws), timeutil.to_iso(we)],
         "free": [{"start": timeutil.to_iso(s), "end": timeutil.to_iso(e), "minutes": timeutil.minutes_between(s, e)} for s, e in slots],
         "total_free_minutes": sum(timeutil.minutes_between(s, e) for s, e in slots)})
    return 0


def cmd_validate(args) -> int:
    plan, warnings = planner.parse_plan(planner.load_plan_file(args.file))
    out({"ok": True, "plan_id": plan.plan_id, "blocks": len(plan.blocks),
         "minutes_by_tag": _minutes_by_tag(plan), "warnings": warnings})
    return 0


def _minutes_by_tag(plan) -> dict[str, int]:
    d: dict[str, int] = {}
    for b in plan.blocks:
        d[b.tag or "untagged"] = d.get(b.tag or "untagged", 0) + b.minutes
    return d


ACTION_LABEL = {"create": "+ 新增", "update": "~ 修改", "delete": "- 删除", "delete_duplicate": "- 去重",
                "unchanged": "= 不变", "keep_past": "· 已过去(保留)", "skip_modified": "! 外部已改(跳过)",
                "move": "> 换日历", "unmanaged": "! 不可写(跳过)"}


def render_preview(pv: dict[str, Any]) -> str:
    tz = timeutil.get_tz(pv["timezone"])
    lines = [f"计划 {pv['plan_id']}  ({pv['date']}, {pv['timezone']})", ""]
    for o in sorted(pv["ops"], key=lambda o: timeutil.utc(timeutil.parse_iso(o["start"]))):
        line = f"  {ACTION_LABEL.get(o['action'], o['action'])}  {_hm(o['start'], tz)}-{_hm(o['end'], tz)}  {o['title']}  [{o.get('calendar')}]"
        if o.get("before") and o["action"] in ("update", "move", "skip_modified", "keep_past", "unmanaged"):
            b = o["before"]
            line += f"  (原 {_hm(b['start'], tz)}-{_hm(b['end'], tz)} {b['title']} [{b.get('calendar')}])"
        lines.append(line)
    if pv["fixed_events"]:
        lines += ["", "已有日程（保留，不修改）:"]
        for e in pv["fixed_events"]:
            when = "全天" if e.get("all_day") else f"{_hm(e['start'], tz)}-{_hm(e['end'], tz)}"
            lines.append(f"  {when}  {e['title']}  ({e.get('calendar')})")
    lines += ["", "时间冲突: " + ("无" if not pv["conflicts"] else "")]
    for c in pv["conflicts"]:
        w = c["with"]
        lines.append(f"  ! {c['block']}  ↔  {w['title']} {_hm(w['start'], tz)}-{_hm(w['end'], tz)} ({w.get('calendar')})")
    if pv["minutes_by_tag"]:
        lines += ["", "时长统计: " + ", ".join(f"{k} {v // 60}h{v % 60:02d}m" for k, v in pv["minutes_by_tag"].items())]
    for w in pv["warnings"]:
        lines.append(f"注意: {w}")
    lines += ["", f"preview_hash: {pv['preview_hash']}"]
    return "\n".join(lines)


def cmd_preview(args) -> int:
    pv = planner.preview(get_backend(), planner.load_plan_file(args.file))
    if args.format == "text":
        print(render_preview(pv))
    else:
        out(pv)
    return 0


def cmd_apply(args) -> int:
    res = planner.apply(get_backend(), planner.load_plan_file(args.file), confirm=args.confirm,
                        allow_conflicts=args.allow_conflicts, overwrite_modified=args.overwrite_modified)
    out(res)
    return 0 if res["ok"] else 1


def cmd_verify(args) -> int:
    res = planner.verify(get_backend(), planner.load_plan_file(args.file))
    out(res)
    return 0 if res["ok"] else 1


def cmd_pull(args) -> int:
    tz = timeutil.get_tz()
    day = timeutil.parse_day(args.date, tz)
    plan = planner.pull(get_backend(), day, tz, args.plan_id)
    path = Path(args.out) if args.out else store.plans_dir() / f"{plan['plan_id']}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(plan, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    out({"ok": True, "path": str(path), "plan": plan})
    return 0


# ------------------------------------------------------------------ parser


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="nous", description="Nous personal infrastructure CLI")
    sub = p.add_subparsers(dest="group", required=True)
    tzp = argparse.ArgumentParser(add_help=False)
    tzp.add_argument("--tz", help="IANA timezone for interpreting/displaying times (default: system), e.g. Asia/Shanghai")

    sub.add_parser("time", parents=[tzp], help="current local date/time/timezone").set_defaults(fn=cmd_time)

    cal = sub.add_parser("cal", help="Apple Calendar").add_subparsers(dest="cmd", required=True)
    cal.add_parser("doctor", help="check helper, permission, write policy").set_defaults(fn=cmd_doctor)
    s = cal.add_parser("setup", help="request Calendar access and create the Nous calendar (interactive)")
    s.add_argument("--create-calendar", metavar="TITLE", help="also create a new calendar Nous may write to")
    s.add_argument("--prefer", choices=["icloud", "local"], default="icloud")
    s.add_argument("--test-calendar", action="store_true", help="also create a 'Nous Test' calendar for integration tests")
    s.set_defaults(fn=cmd_setup)
    cal.add_parser("policy", help="show which calendars Nous may write to").set_defaults(fn=cmd_policy)
    al = cal.add_parser("allow", help="let Nous write to existing calendars (changes the safety policy)")
    al.add_argument("calendars", nargs="+", help="calendar titles or ids")
    al.add_argument("--remove", action="store_true", help="revoke instead")
    al.set_defaults(fn=cmd_allow)
    h = cal.add_parser("history", parents=[tzp], help="past event titles with calendar, frequency, typical time/duration")
    h.add_argument("--query", "-q", help="fuzzy match a phrase against past titles")
    h.add_argument("--days", type=int, default=120)
    h.add_argument("--calendar", action="append")
    h.add_argument("--all-calendars", action="store_true", help="include subscribed/birthday calendars")
    h.add_argument("--limit", type=int, default=40)
    h.set_defaults(fn=cmd_history)
    cal.add_parser("calendars", help="list calendars").set_defaults(fn=cmd_calendars)
    e = cal.add_parser("events", parents=[tzp], help="list events (recurring events expanded)")
    e.add_argument("--date", default="today")
    e.add_argument("--days", type=int, default=1)
    e.add_argument("--remaining", action="store_true", help="only from now on")
    e.add_argument("--calendar", action="append", help="calendar title or id (repeatable)")
    e.add_argument("--with-notes", action="store_true")
    e.add_argument("--format", choices=["json", "text"], default="json")
    e.set_defaults(fn=cmd_events)
    f = cal.add_parser("free", parents=[tzp], help="free time slots")
    f.add_argument("--date", default="today")
    f.add_argument("--day-start", default="08:00")
    f.add_argument("--day-end", default="23:00")
    f.add_argument("--min", type=int, default=15)
    f.add_argument("--after-now", action="store_true")
    f.set_defaults(fn=cmd_free)

    pl = sub.add_parser("plan", help="day plans").add_subparsers(dest="cmd", required=True)
    v = pl.add_parser("validate")
    v.add_argument("file")
    v.set_defaults(fn=cmd_validate)
    pv = pl.add_parser("preview", help="diff plan vs calendar; prints preview_hash")
    pv.add_argument("file")
    pv.add_argument("--format", choices=["json", "text"], default="json")
    pv.set_defaults(fn=cmd_preview)
    a = pl.add_parser("apply", help="write the plan (requires the user's approval of the preview)")
    a.add_argument("file")
    a.add_argument("--confirm", required=True, help="preview_hash the user approved")
    a.add_argument("--allow-conflicts", action="store_true")
    a.add_argument("--overwrite-modified", action="store_true")
    a.set_defaults(fn=cmd_apply)
    vf = pl.add_parser("verify")
    vf.add_argument("file")
    vf.set_defaults(fn=cmd_verify)
    pu = pl.add_parser("pull", parents=[tzp], help="rebuild a day's plan file from the calendar")
    pu.add_argument("--date", default="today")
    pu.add_argument("--plan-id")
    pu.add_argument("--out")
    pu.set_defaults(fn=cmd_pull)
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if getattr(args, "tz", None):
        os.environ["NOUS_TZ"] = args.tz
    try:
        return args.fn(args)
    except planner.PlanError as exc:
        out({"ok": False, "error": "invalid_plan", "errors": exc.errors})
        return 2
    except CalendarError as exc:
        out({"ok": False, "error": exc.code, "message": exc.message})
        return 3
    except timeutil.TimeError as exc:
        out({"ok": False, "error": "invalid_time", "message": str(exc)})
        return 2
