// Nous Calendar Helper — the only component that talks to EventKit.
//
// It is deliberately small and rarely changed: macOS ties the Calendar
// permission (TCC) to this app's code signature, so every rebuild of an
// ad-hoc-signed binary may require granting access again.
//
// Invocation (always through LaunchServices so this app is its own
// "responsible process" for TCC, independent of Terminal / Codex / Claude):
//
//   open -n -W -g --stdout OUT --stderr ERR NousCalendarHelper.app --args --request REQ.json
//
// REQ.json: {"cmd": "<command>", ...}. One JSON object is written to stdout:
//   {"ok": true, "result": ...}  or  {"ok": false, "error": {"code": "...", "message": "..."}}
//
// Hard write guardrails (enforced here, not just in prompts):
//   * writes only to calendars listed in the policy file (write_calendars);
//   * every created event must carry a nous:// URL marker;
//   * update/delete only on events whose URL equals the expected nous:// marker;
//   * never modifies recurring events or changes an event's calendar.

import EventKit
import Foundation

// MARK: - JSON helpers

typealias JSON = [String: Any]

struct HelperError: Error {
    let code: String
    let message: String
}

func emit(_ obj: JSON) {
    let data = (try? JSONSerialization.data(withJSONObject: obj, options: [.sortedKeys])) ?? Data("{\"ok\":false}".utf8)
    FileHandle.standardOutput.write(data)
    FileHandle.standardOutput.write(Data("\n".utf8))
}

let isoOut: ISO8601DateFormatter = {
    let f = ISO8601DateFormatter()
    f.formatOptions = [.withInternetDateTime]
    f.timeZone = TimeZone.current
    return f
}()

func parseDate(_ s: Any?) throws -> Date {
    guard let s = s as? String else { throw HelperError(code: "bad_request", message: "missing date") }
    let f = ISO8601DateFormatter()
    f.formatOptions = [.withInternetDateTime]
    if let d = f.date(from: s) { return d }
    f.formatOptions = [.withInternetDateTime, .withFractionalSeconds]
    if let d = f.date(from: s) { return d }
    throw HelperError(code: "bad_request", message: "invalid ISO-8601 datetime with offset: \(s)")
}

// MARK: - Policy

let policyURL: URL = {
    let base = FileManager.default.urls(for: .applicationSupportDirectory, in: .userDomainMask)[0]
    return base.appendingPathComponent("Nous/calendar-policy.json")
}()

struct Policy {
    var writeCalendars: [JSON]  // [{"id": ..., "title": ...}]
    var writeIDs: Set<String> { Set(writeCalendars.compactMap { $0["id"] as? String }) }
}

func loadPolicy() -> Policy {
    guard let data = try? Data(contentsOf: policyURL),
          let obj = try? JSONSerialization.jsonObject(with: data) as? JSON else {
        return Policy(writeCalendars: [])
    }
    return Policy(writeCalendars: obj["write_calendars"] as? [JSON] ?? [])
}

func savePolicy(_ p: Policy) throws {
    try FileManager.default.createDirectory(at: policyURL.deletingLastPathComponent(), withIntermediateDirectories: true)
    let obj: JSON = ["version": 1, "write_calendars": p.writeCalendars]
    let data = try JSONSerialization.data(withJSONObject: obj, options: [.prettyPrinted, .sortedKeys])
    try data.write(to: policyURL, options: .atomic)
}

// MARK: - Guard (pure; covered by `selftest`)

let markerPrefix = "nous://"

struct EventFacts {
    let calendarID: String
    let url: String?
    let recurring: Bool
}

/// Returns nil when the write is allowed, otherwise a refusal reason.
func guardCreate(calendarID: String, marker: String?, writeIDs: Set<String>) -> String? {
    if !writeIDs.contains(calendarID) { return "calendar_not_writable: calendar is not in the Nous write policy" }
    guard let m = marker, m.hasPrefix(markerPrefix), m.count > markerPrefix.count else {
        return "missing_marker: created events must carry a nous:// marker"
    }
    return nil
}

func guardModify(event: EventFacts, expectedMarker: String?, writeIDs: Set<String>) -> String? {
    if !writeIDs.contains(event.calendarID) { return "calendar_not_writable: event is not in a Nous write calendar" }
    guard let url = event.url, url.hasPrefix(markerPrefix) else { return "not_managed: event has no nous:// marker" }
    guard let exp = expectedMarker, exp == url else { return "marker_mismatch: event marker differs from expected marker" }
    if event.recurring { return "recurring_event: Nous never modifies recurring events" }
    return nil
}

func selftest() -> JSON {
    let w: Set<String> = ["CAL-NOUS"]
    var failures: [String] = []
    func check(_ name: String, _ cond: Bool) { if !cond { failures.append(name) } }
    check("create ok", guardCreate(calendarID: "CAL-NOUS", marker: "nous://plan/p/k", writeIDs: w) == nil)
    check("create other calendar", guardCreate(calendarID: "CAL-WORK", marker: "nous://plan/p/k", writeIDs: w) != nil)
    check("create no marker", guardCreate(calendarID: "CAL-NOUS", marker: nil, writeIDs: w) != nil)
    check("create bad marker", guardCreate(calendarID: "CAL-NOUS", marker: "https://x", writeIDs: w) != nil)
    check("create empty marker", guardCreate(calendarID: "CAL-NOUS", marker: "nous://", writeIDs: w) != nil)
    check("create empty policy", guardCreate(calendarID: "CAL-NOUS", marker: "nous://a", writeIDs: []) != nil)
    let managed = EventFacts(calendarID: "CAL-NOUS", url: "nous://plan/p/k", recurring: false)
    check("modify ok", guardModify(event: managed, expectedMarker: "nous://plan/p/k", writeIDs: w) == nil)
    check("modify wrong marker", guardModify(event: managed, expectedMarker: "nous://plan/p/other", writeIDs: w) != nil)
    check("modify no expected", guardModify(event: managed, expectedMarker: nil, writeIDs: w) != nil)
    check("modify user event", guardModify(event: EventFacts(calendarID: "CAL-NOUS", url: nil, recurring: false), expectedMarker: "nous://plan/p/k", writeIDs: w) != nil)
    check("modify other calendar", guardModify(event: EventFacts(calendarID: "CAL-WORK", url: "nous://plan/p/k", recurring: false), expectedMarker: "nous://plan/p/k", writeIDs: w) != nil)
    check("modify recurring", guardModify(event: EventFacts(calendarID: "CAL-NOUS", url: "nous://plan/p/k", recurring: true), expectedMarker: "nous://plan/p/k", writeIDs: w) != nil)
    return ["passed": failures.isEmpty, "failures": failures, "checks": 12]
}

// MARK: - EventKit

let store = EKEventStore()

func authString() -> String {
    switch EKEventStore.authorizationStatus(for: .event) {
    case .notDetermined: return "notDetermined"
    case .restricted: return "restricted"
    case .denied: return "denied"
    case .fullAccess: return "fullAccess"
    case .writeOnly: return "writeOnly"
    @unknown default: return "unknown"
    }
}

func requireAccess() throws {
    let s = authString()
    if s != "fullAccess" {
        throw HelperError(code: "no_calendar_access", message: "Calendar access is \(s). Run `bin/nous cal setup` from Terminal and click Allow.")
    }
}

func requestAccess() -> JSON {
    var granted = false
    var errMsg: String? = nil
    var done = false
    store.requestFullAccessToEvents { ok, err in
        granted = ok
        errMsg = err?.localizedDescription
        done = true
    }
    let deadline = Date().addingTimeInterval(180)
    while !done && Date() < deadline {
        RunLoop.main.run(until: Date().addingTimeInterval(0.1))
    }
    var r: JSON = ["granted": granted, "authorization": authString(), "timed_out": !done]
    if let e = errMsg { r["error"] = e }
    return r
}

func sourceTypeName(_ t: EKSourceType) -> String {
    switch t {
    case .local: return "local"
    case .exchange: return "exchange"
    case .calDAV: return "calDAV"
    case .mobileMe: return "mobileMe"
    case .subscribed: return "subscribed"
    case .birthdays: return "birthdays"
    @unknown default: return "unknown"
    }
}

func calendarTypeName(_ t: EKCalendarType) -> String {
    switch t {
    case .local: return "local"
    case .calDAV: return "calDAV"
    case .exchange: return "exchange"
    case .subscription: return "subscription"
    case .birthday: return "birthday"
    @unknown default: return "unknown"
    }
}

func calendarJSON(_ c: EKCalendar, writeIDs: Set<String>) -> JSON {
    return [
        "id": c.calendarIdentifier,
        "title": c.title,
        "type": calendarTypeName(c.type),
        "source": ["id": c.source?.sourceIdentifier ?? "", "title": c.source?.title ?? "", "type": c.source.map { sourceTypeName($0.sourceType) } ?? ""],
        "allows_modifications": c.allowsContentModifications,
        "subscribed": c.isSubscribed,
        "nous_writable": writeIDs.contains(c.calendarIdentifier),
    ]
}

func availabilityName(_ a: EKEventAvailability) -> String {
    switch a {
    case .notSupported: return "notSupported"
    case .busy: return "busy"
    case .free: return "free"
    case .tentative: return "tentative"
    case .unavailable: return "unavailable"
    @unknown default: return "unknown"
    }
}

func statusName(_ s: EKEventStatus) -> String {
    switch s {
    case .none: return "none"
    case .confirmed: return "confirmed"
    case .tentative: return "tentative"
    case .canceled: return "canceled"
    @unknown default: return "unknown"
    }
}

func eventJSON(_ e: EKEvent, writeIDs: Set<String>) -> JSON {
    let url = e.url?.absoluteString
    var j: JSON = [
        "id": e.eventIdentifier ?? "",
        "external_id": e.calendarItemExternalIdentifier ?? "",
        "calendar_id": e.calendar?.calendarIdentifier ?? "",
        "calendar_title": e.calendar?.title ?? "",
        "title": e.title ?? "",
        "start": isoOut.string(from: e.startDate),
        "end": isoOut.string(from: e.endDate),
        "all_day": e.isAllDay,
        "recurring": e.hasRecurrenceRules,
        "availability": availabilityName(e.availability),
        "status": statusName(e.status),
        "has_attendees": (e.attendees?.isEmpty == false),
        "managed": (url?.hasPrefix(markerPrefix) ?? false) && writeIDs.contains(e.calendar?.calendarIdentifier ?? ""),
    ]
    if let tz = e.timeZone?.identifier { j["timezone"] = tz }
    if let loc = e.location, !loc.isEmpty { j["location"] = loc }
    if let n = e.notes, !n.isEmpty { j["notes"] = n }
    if let u = url { j["url"] = u }
    if let od = e.occurrenceDate { j["occurrence_start"] = isoOut.string(from: od) }
    if let lm = e.lastModifiedDate { j["last_modified"] = isoOut.string(from: lm) }
    return j
}

func listEvents(_ req: JSON) throws -> JSON {
    try requireAccess()
    let start = try parseDate(req["start"])
    let end = try parseDate(req["end"])
    if end <= start { throw HelperError(code: "bad_request", message: "end must be after start") }
    if end.timeIntervalSince(start) > 4 * 366 * 86400 { throw HelperError(code: "bad_request", message: "range too large (max ~4 years, EventKit limit)") }
    let policy = loadPolicy()
    var cals: [EKCalendar]? = nil
    if let ids = req["calendar_ids"] as? [String], !ids.isEmpty {
        cals = store.calendars(for: .event).filter { ids.contains($0.calendarIdentifier) }
        if cals!.isEmpty { return ["events": []] }
    }
    let pred = store.predicateForEvents(withStart: start, end: end, calendars: cals)
    let events = store.events(matching: pred).sorted { $0.startDate < $1.startDate }
    return ["events": events.map { eventJSON($0, writeIDs: policy.writeIDs) }]
}

func createCalendar(_ req: JSON) throws -> JSON {
    try requireAccess()
    guard let title = req["title"] as? String, !title.isEmpty else { throw HelperError(code: "bad_request", message: "missing title") }
    var policy = loadPolicy()
    // Idempotent: reuse an existing Nous-writable calendar with this title.
    if let existing = store.calendars(for: .event).first(where: { $0.title == title && policy.writeIDs.contains($0.calendarIdentifier) }) {
        return ["calendar": calendarJSON(existing, writeIDs: policy.writeIDs), "created": false]
    }
    let sources = store.sources
    var source: EKSource? = nil
    if let sid = req["source_id"] as? String {
        source = sources.first { $0.sourceIdentifier == sid }
        if source == nil { throw HelperError(code: "not_found", message: "source not found: \(sid)") }
    } else {
        let pref = (req["prefer"] as? String) ?? "icloud"
        let icloud = sources.first { $0.sourceType == .calDAV && $0.title.lowercased().contains("icloud") }
        let local = sources.first { $0.sourceType == .local }
        source = pref == "local" ? (local ?? icloud) : (icloud ?? local)
    }
    guard let src = source else { throw HelperError(code: "no_source", message: "no iCloud or local calendar source available") }
    let cal = EKCalendar(for: .event, eventStore: store)
    cal.title = title
    cal.source = src
    try store.saveCalendar(cal, commit: true)
    policy.writeCalendars.append(["id": cal.calendarIdentifier, "title": title])
    try savePolicy(policy)
    return ["calendar": calendarJSON(cal, writeIDs: policy.writeIDs), "created": true]
}

func applyFields(_ e: EKEvent, _ op: JSON) throws {
    if let t = op["title"] as? String { e.title = t }
    if op["start"] != nil { e.startDate = try parseDate(op["start"]) }
    if op["end"] != nil { e.endDate = try parseDate(op["end"]) }
    if let a = op["all_day"] as? Bool { e.isAllDay = a }
    if let tz = op["timezone"] as? String {
        guard let z = TimeZone(identifier: tz) else { throw HelperError(code: "bad_request", message: "unknown timezone \(tz)") }
        e.timeZone = z
    }
    if op.keys.contains("notes") { e.notes = op["notes"] as? String }
    if op.keys.contains("location") { e.location = op["location"] as? String }
    if e.endDate <= e.startDate && !e.isAllDay { throw HelperError(code: "bad_request", message: "end must be after start") }
}

func applyOps(_ req: JSON) throws -> JSON {
    try requireAccess()
    guard let ops = req["ops"] as? [JSON] else { throw HelperError(code: "bad_request", message: "missing ops") }
    let policy = loadPolicy()
    if policy.writeIDs.isEmpty { throw HelperError(code: "no_policy", message: "no Nous write calendar configured; run `bin/nous cal setup`") }
    var results: [JSON] = []
    for (i, op) in ops.enumerated() {
        let kind = op["op"] as? String ?? ""
        var r: JSON = ["index": i, "op": kind]
        if let m = op["marker"] as? String { r["marker"] = m }
        do {
            switch kind {
            case "create":
                let calID = op["calendar_id"] as? String ?? ""
                let marker = op["marker"] as? String
                if let reason = guardCreate(calendarID: calID, marker: marker, writeIDs: policy.writeIDs) {
                    throw HelperError(code: "refused", message: reason)
                }
                guard let cal = store.calendar(withIdentifier: calID) else { throw HelperError(code: "not_found", message: "calendar not found") }
                let e = EKEvent(eventStore: store)
                e.calendar = cal
                e.url = URL(string: marker!)
                if e.url == nil { throw HelperError(code: "bad_request", message: "marker is not a valid URL") }
                e.timeZone = TimeZone.current
                try applyFields(e, op)
                try store.save(e, span: .thisEvent, commit: true)
                r["event"] = eventJSON(e, writeIDs: policy.writeIDs)
            case "update", "delete":
                guard let id = op["event_id"] as? String, let e = store.event(withIdentifier: id) else {
                    throw HelperError(code: "not_found", message: "event not found")
                }
                let facts = EventFacts(calendarID: e.calendar?.calendarIdentifier ?? "", url: e.url?.absoluteString, recurring: e.hasRecurrenceRules)
                if let reason = guardModify(event: facts, expectedMarker: op["marker"] as? String, writeIDs: policy.writeIDs) {
                    throw HelperError(code: "refused", message: reason)
                }
                if kind == "update" {
                    if op["calendar_id"] != nil { throw HelperError(code: "refused", message: "changing an event's calendar is not allowed") }
                    try applyFields(e, op)
                    try store.save(e, span: .thisEvent, commit: true)
                    r["event"] = eventJSON(e, writeIDs: policy.writeIDs)
                } else {
                    try store.remove(e, span: .thisEvent, commit: true)
                    r["event_id"] = id
                }
            default:
                throw HelperError(code: "bad_request", message: "unknown op \(kind)")
            }
            r["ok"] = true
        } catch let he as HelperError {
            r["ok"] = false
            r["error"] = ["code": he.code, "message": he.message]
        } catch {
            r["ok"] = false
            r["error"] = ["code": "eventkit_error", "message": error.localizedDescription]
        }
        results.append(r)
    }
    return ["results": results]
}

// MARK: - Main

func run() -> JSON {
    let args = CommandLine.arguments
    guard let i = args.firstIndex(of: "--request"), i + 1 < args.count else {
        return ["ok": false, "error": ["code": "bad_request", "message": "usage: --request <file.json>"]]
    }
    do {
        let data = try Data(contentsOf: URL(fileURLWithPath: args[i + 1]))
        guard let req = try JSONSerialization.jsonObject(with: data) as? JSON else {
            throw HelperError(code: "bad_request", message: "request must be a JSON object")
        }
        let result: JSON
        switch req["cmd"] as? String ?? "" {
        case "status":
            let p = loadPolicy()
            result = ["authorization": authString(), "policy_path": policyURL.path, "write_calendars": p.writeCalendars, "version": "0.1.0"]
        case "request-access": result = requestAccess()
        case "selftest": result = selftest()
        case "calendars":
            try requireAccess()
            let p = loadPolicy()
            result = [
                "calendars": store.calendars(for: .event).map { calendarJSON($0, writeIDs: p.writeIDs) },
                "sources": store.sources.map { ["id": $0.sourceIdentifier, "title": $0.title, "type": sourceTypeName($0.sourceType)] },
            ]
        case "events": result = try listEvents(req)
        case "create-calendar": result = try createCalendar(req)
        case "apply": result = try applyOps(req)
        default: throw HelperError(code: "bad_request", message: "unknown cmd")
        }
        return ["ok": true, "result": result]
    } catch let he as HelperError {
        return ["ok": false, "error": ["code": he.code, "message": he.message]]
    } catch {
        return ["ok": false, "error": ["code": "internal", "message": error.localizedDescription]]
    }
}

emit(run())
exit(0)
