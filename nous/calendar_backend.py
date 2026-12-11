"""Calendar backends.

* HelperBackend — the real Apple Calendar via NousCalendarHelper.app (EventKit),
  launched through LaunchServices so the helper owns its Calendar permission.
* FakeBackend — an in-memory/JSON-file calendar with the same contract and the
  same write guardrails, used by tests and evaluations.

Select with NOUS_CAL_BACKEND: unset/"helper" (default) or "fake:/path/state.json".
"""

from __future__ import annotations

import json
import os
import subprocess
import tempfile
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any, Protocol

from nous import timeutil

ROOT = Path(__file__).resolve().parent.parent
MARKER_PREFIX = "nous://"


class CalendarError(RuntimeError):
    def __init__(self, code: str, message: str):
        super().__init__(f"{code}: {message}")
        self.code = code
        self.message = message


class Backend(Protocol):
    def status(self) -> dict[str, Any]: ...
    def request_access(self) -> dict[str, Any]: ...
    def calendars(self) -> dict[str, Any]: ...
    def events(self, start: datetime, end: datetime, calendar_ids: list[str] | None = None) -> list[dict[str, Any]]: ...
    def create_calendar(self, title: str, prefer: str = "icloud") -> dict[str, Any]: ...
    def apply(self, ops: list[dict[str, Any]]) -> list[dict[str, Any]]: ...
    def set_write_calendars(self, calendars: list[dict[str, str]]) -> dict[str, Any]: ...


# ---------------------------------------------------------------- guardrails
# Mirrors helper/NousCalendarHelper/main.swift (the authoritative boundary).


def guard_create(calendar_id: str, marker: str | None, write_ids: set[str]) -> str | None:
    if calendar_id not in write_ids:
        return "calendar_not_writable: calendar is not in the Nous write policy"
    if not marker or not marker.startswith(MARKER_PREFIX) or len(marker) <= len(MARKER_PREFIX):
        return "missing_marker: created events must carry a nous:// marker"
    return None


def guard_modify(event: dict[str, Any], expected_marker: str | None, write_ids: set[str]) -> str | None:
    if event.get("calendar_id") not in write_ids:
        return "calendar_not_writable: event is not in a Nous write calendar"
    url = event.get("url")
    if not url or not url.startswith(MARKER_PREFIX):
        return "not_managed: event has no nous:// marker"
    if expected_marker != url:
        return "marker_mismatch: event marker differs from expected marker"
    if event.get("recurring"):
        return "recurring_event: Nous never modifies recurring events"
    return None


# ------------------------------------------------------------------- helper


class HelperBackend:
    def __init__(self, app_path: Path | None = None, timeout: float = 200.0):
        self.app = Path(os.environ.get("NOUS_HELPER_APP", app_path or ROOT / "build" / "NousCalendarHelper.app"))
        self.timeout = timeout

    def _call(self, request: dict[str, Any], timeout: float | None = None) -> dict[str, Any]:
        if not (self.app / "Contents" / "MacOS" / "NousCalendarHelper").exists():
            raise CalendarError("helper_missing", f"{self.app} not found; run helper/build.sh")
        with tempfile.TemporaryDirectory(prefix="nous-cal-") as tmp:
            req = Path(tmp) / "request.json"
            out = Path(tmp) / "stdout.json"
            err = Path(tmp) / "stderr.txt"
            req.write_text(json.dumps(request), encoding="utf-8")
            cmd = ["open", "-n", "-W", "-g", "--stdout", str(out), "--stderr", str(err), str(self.app), "--args", "--request", str(req)]
            try:
                proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout or self.timeout)
            except subprocess.TimeoutExpired as exc:
                raise CalendarError("helper_timeout", "calendar helper did not finish in time") from exc
            raw = out.read_text(encoding="utf-8").strip() if out.exists() else ""
            if not raw:
                detail = (proc.stderr or "").strip() or (err.read_text() if err.exists() else "")
                hint = ""
                if "kLSNoExecutableErr" in detail or "cannot be opened" in detail:
                    hint = " (LaunchServices blocked — inside the Codex sandbox? run outside the sandbox; see .codex/rules/nous.rules)"
                raise CalendarError("helper_failed", f"no output from calendar helper{hint}: {detail[:500]}")
        resp = json.loads(raw.splitlines()[-1])
        if not resp.get("ok"):
            e = resp.get("error", {})
            raise CalendarError(e.get("code", "unknown"), e.get("message", "unknown error"))
        return resp["result"]

    def status(self) -> dict[str, Any]:
        return self._call({"cmd": "status"}, timeout=30)

    def selftest(self) -> dict[str, Any]:
        return self._call({"cmd": "selftest"}, timeout=30)

    def request_access(self) -> dict[str, Any]:
        return self._call({"cmd": "request-access"})

    def calendars(self) -> dict[str, Any]:
        return self._call({"cmd": "calendars"}, timeout=60)

    def events(self, start: datetime, end: datetime, calendar_ids: list[str] | None = None) -> list[dict[str, Any]]:
        req: dict[str, Any] = {"cmd": "events", "start": timeutil.to_iso(start), "end": timeutil.to_iso(end)}
        if calendar_ids:
            req["calendar_ids"] = calendar_ids
        return self._call(req, timeout=60)["events"]

    def create_calendar(self, title: str, prefer: str = "icloud") -> dict[str, Any]:
        return self._call({"cmd": "create-calendar", "title": title, "prefer": prefer}, timeout=60)

    def apply(self, ops: list[dict[str, Any]]) -> list[dict[str, Any]]:
        return self._call({"cmd": "apply", "ops": ops}, timeout=120)["results"]

    def set_write_calendars(self, calendars: list[dict[str, str]]) -> dict[str, Any]:
        """Rewrite the helper's write policy (same file main.swift reads)."""
        path = Path(self.status()["policy_path"])
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps({"version": 1, "write_calendars": calendars}, ensure_ascii=False, indent=2), encoding="utf-8")
        tmp.replace(path)
        return {"policy_path": str(path), "write_calendars": calendars}


# --------------------------------------------------------------------- fake


class FakeBackend:
    """A deterministic calendar persisted to a JSON file.

    State: {"authorization": str, "write_ids": [...], "calendars": [...],
            "events": [...], "fail_titles": [...], "clock": int}
    `fail_titles` makes create/update of events with those titles fail, to
    exercise partial-failure handling.
    """

    def __init__(self, path: str | Path):
        self.path = Path(path)
        if not self.path.exists():
            self._save(self.default_state())

    @staticmethod
    def default_state() -> dict[str, Any]:
        return {
            "authorization": "fullAccess",
            "write_ids": [],
            "calendars": [
                {"id": "CAL-HOME", "title": "Home", "type": "calDAV", "allows_modifications": True},
                {"id": "CAL-WORK", "title": "Work", "type": "calDAV", "allows_modifications": True},
            ],
            "events": [],
            "fail_titles": [],
            "clock": 0,
        }

    def _load(self) -> dict[str, Any]:
        return json.loads(self.path.read_text(encoding="utf-8"))

    def _save(self, state: dict[str, Any]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps(state, ensure_ascii=False, indent=1), encoding="utf-8")

    def _require_access(self, st: dict[str, Any]) -> None:
        if st["authorization"] != "fullAccess":
            raise CalendarError("no_calendar_access", f"Calendar access is {st['authorization']}")

    def _decorate(self, st: dict[str, Any], e: dict[str, Any]) -> dict[str, Any]:
        cal = next((c for c in st["calendars"] if c["id"] == e["calendar_id"]), {})
        out = dict(e)
        out["calendar_title"] = cal.get("title", "")
        out["managed"] = bool(e.get("url", "").startswith(MARKER_PREFIX)) and e["calendar_id"] in st["write_ids"]
        return out

    # contract -------------------------------------------------------------
    def status(self) -> dict[str, Any]:
        st = self._load()
        wc = [{"id": c["id"], "title": c["title"]} for c in st["calendars"] if c["id"] in st["write_ids"]]
        return {"authorization": st["authorization"], "policy_path": str(self.path), "write_calendars": wc, "version": "fake"}

    def request_access(self) -> dict[str, Any]:
        st = self._load()
        st["authorization"] = "fullAccess"
        self._save(st)
        return {"granted": True, "authorization": "fullAccess"}

    def calendars(self) -> dict[str, Any]:
        st = self._load()
        self._require_access(st)
        cals = [dict(c, nous_writable=c["id"] in st["write_ids"], source={"id": "SRC", "title": "iCloud", "type": "calDAV"}) for c in st["calendars"]]
        return {"calendars": cals, "sources": [{"id": "SRC", "title": "iCloud", "type": "calDAV"}]}

    def events(self, start: datetime, end: datetime, calendar_ids: list[str] | None = None) -> list[dict[str, Any]]:
        st = self._load()
        self._require_access(st)
        out = []
        for e in st["events"]:
            if calendar_ids and e["calendar_id"] not in calendar_ids:
                continue
            if timeutil.overlaps(timeutil.parse_iso(e["start"]), timeutil.parse_iso(e["end"]), start, end):
                out.append(self._decorate(st, e))
        return sorted(out, key=lambda e: timeutil.utc(timeutil.parse_iso(e["start"])))

    def create_calendar(self, title: str, prefer: str = "icloud") -> dict[str, Any]:
        st = self._load()
        self._require_access(st)
        for c in st["calendars"]:
            if c["title"] == title and c["id"] in st["write_ids"]:
                return {"calendar": dict(c, nous_writable=True), "created": False}
        cid = f"CAL-{title.upper().replace(' ', '-')}"
        cal = {"id": cid, "title": title, "type": "calDAV", "allows_modifications": True}
        st["calendars"].append(cal)
        st["write_ids"].append(cid)
        self._save(st)
        return {"calendar": dict(cal, nous_writable=True), "created": True}

    def set_write_calendars(self, calendars: list[dict[str, str]]) -> dict[str, Any]:
        st = self._load()
        st["write_ids"] = [c["id"] for c in calendars]
        self._save(st)
        return {"policy_path": str(self.path), "write_calendars": calendars}

    # test helpers ---------------------------------------------------------
    def add_event(self, calendar_id: str, title: str, start: str, end: str, **extra: Any) -> dict[str, Any]:
        """Insert an event directly, bypassing guardrails (simulates the user)."""
        st = self._load()
        st["clock"] += 1
        e = {
            "id": f"EV-{uuid.uuid4().hex[:8]}", "external_id": uuid.uuid4().hex, "calendar_id": calendar_id,
            "title": title, "start": start, "end": end, "all_day": False, "recurring": False,
            "availability": "busy", "status": "none", "has_attendees": False, "last_modified": f"c{st['clock']:06d}",
        }
        e.update(extra)
        st["events"].append(e)
        self._save(st)
        return e

    def edit_event(self, event_id: str, **fields: Any) -> None:
        """Simulate a manual edit in Calendar.app (bypasses guardrails)."""
        st = self._load()
        st["clock"] += 1
        for e in st["events"]:
            if e["id"] == event_id:
                e.update(fields)
                e["last_modified"] = f"c{st['clock']:06d}"
        self._save(st)

    def apply(self, ops: list[dict[str, Any]]) -> list[dict[str, Any]]:
        st = self._load()
        self._require_access(st)
        write_ids = set(st["write_ids"])
        if not write_ids:
            raise CalendarError("no_policy", "no Nous write calendar configured")
        results = []
        for i, op in enumerate(ops):
            r: dict[str, Any] = {"index": i, "op": op.get("op")}
            if op.get("marker"):
                r["marker"] = op["marker"]
            try:
                kind = op.get("op")
                if kind == "create":
                    reason = guard_create(op.get("calendar_id", ""), op.get("marker"), write_ids)
                    if reason:
                        raise CalendarError("refused", reason)
                    if op.get("title") in st["fail_titles"]:
                        raise CalendarError("eventkit_error", "simulated failure")
                    st["clock"] += 1
                    e = {
                        "id": f"EV-{uuid.uuid4().hex[:8]}", "external_id": uuid.uuid4().hex,
                        "calendar_id": op["calendar_id"], "title": op.get("title", ""),
                        "start": op["start"], "end": op["end"], "all_day": bool(op.get("all_day")),
                        "recurring": False, "availability": "busy", "status": "none", "has_attendees": False,
                        "url": op["marker"], "last_modified": f"c{st['clock']:06d}",
                    }
                    if op.get("notes"):
                        e["notes"] = op["notes"]
                    if op.get("location"):
                        e["location"] = op["location"]
                    if timeutil.utc(timeutil.parse_iso(e["end"])) <= timeutil.utc(timeutil.parse_iso(e["start"])):
                        raise CalendarError("bad_request", "end must be after start")
                    st["events"].append(e)
                    r["event"] = self._decorate(st, e)
                elif kind in ("update", "delete"):
                    e = next((x for x in st["events"] if x["id"] == op.get("event_id")), None)
                    if e is None:
                        raise CalendarError("not_found", "event not found")
                    reason = guard_modify(e, op.get("marker"), write_ids)
                    if reason:
                        raise CalendarError("refused", reason)
                    if kind == "update":
                        if "calendar_id" in op:
                            raise CalendarError("refused", "changing an event's calendar is not allowed")
                        if op.get("title", e["title"]) in st["fail_titles"]:
                            raise CalendarError("eventkit_error", "simulated failure")
                        for f in ("title", "start", "end", "notes", "location", "all_day"):
                            if f in op:
                                e[f] = op[f]
                        st["clock"] += 1
                        e["last_modified"] = f"c{st['clock']:06d}"
                        r["event"] = self._decorate(st, e)
                    else:
                        st["events"].remove(e)
                        r["event_id"] = e["id"]
                else:
                    raise CalendarError("bad_request", f"unknown op {kind}")
                r["ok"] = True
            except CalendarError as ce:
                r["ok"] = False
                r["error"] = {"code": ce.code, "message": ce.message}
            results.append(r)
        self._save(st)
        return results


def get_backend() -> Backend:
    spec = os.environ.get("NOUS_CAL_BACKEND", "helper")
    if spec.startswith("fake:"):
        return FakeBackend(spec[len("fake:"):])
    if spec == "helper":
        return HelperBackend()
    raise CalendarError("bad_config", f"unknown NOUS_CAL_BACKEND: {spec}")
