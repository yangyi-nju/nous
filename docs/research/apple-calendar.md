# Research: Apple Calendar integration

Researched 2026-12-11. ✅ verified locally, 📄 documented, ❓ unverified.

## Options

| Option | Read | Write | Recurring instances | Permission model | Verdict |
|---|---|---|---|---|---|
| **EventKit (Swift)** | ✅ full fields | ✅ | ✅ `predicateForEvents` expands occurrences | TCC "Full Calendar Access" per responsible app | **Chosen** |
| EventKit via PyObjC | same | same | same | same TCC issue; needs `pyobjc` install; no app bundle | Rejected (extra deps, no clean TCC identity) |
| AppleScript / JXA → Calendar.app | slow, launches Calendar.app | yes | poor (series vs occurrence unclear) | Automation (Apple Events) permission | Rejected (slow, brittle) |
| Shortcuts | via Shortcuts actions | yes | limited | Shortcuts permissions | Possible for mobile later, not as the core tool |
| CalDAV to iCloud | yes | yes | must expand RRULEs yourself | app-specific password stored locally | Rejected (credentials, reimplements EventKit) |
| Existing MCP servers (che-ical-mcp, apple-calendar-mcp variants, orchard-mcp, eventkit-mcp) | yes | yes | most yes | same TCC problem; third-party code with full calendar access | Not adopted (see below) |

Existing projects reviewed [1–5]: many Swift/EventKit MCP servers exist (e.g. `PsychQuant/che-ical-mcp`
with 29 tools and a `--cli` mode, `dvnrsn/eventkit-mcp` with confirmation guardrails,
`jason21wc/apple-calendar-mcp` for Claude Code + Codex). All hit the same TCC attribution
problem, and none provides Nous's specific guarantees (write allow-list enforced in the binary,
`nous://` ownership markers, plan-level diff/idempotency). Granting a third-party binary full
calendar access also widens the trust surface. Writing ~400 lines of Swift was cheaper than
auditing and constraining one of them. Re-evaluate if one of them adds ownership markers and a
write allow-list.

## How each requirement is met

| Question | Answer |
|---|---|
| List calendars | `EKEventStore.calendars(for: .event)` → `bin/nous cal calendars` |
| Events in a range | `predicateForEvents(withStart:end:calendars:)`; max span ~4 years 📄 → `cal events` |
| Create / update / delete | `save(_:span: .thisEvent)` / `remove(_:span: .thisEvent)` — one commit per op so partial failures are reported individually |
| All-day events | read with `all_day: true`; ignored for conflict detection; Nous creates timed blocks only |
| Recurring events | occurrences are expanded on read (`recurring: true`, `occurrence_start`); Nous **refuses** to modify any recurring event (guard in the helper) |
| Timezones / DST | Python `zoneinfo`; all comparisons in UTC; nonexistent local times rejected, ambiguous ones warned; tests cover NY spring-forward / fall-back |
| macOS permission | helper app with `NSCalendarsFullAccessUsageDescription`, `requestFullAccessToEvents` (macOS 14+) via `bin/nous cal setup` run once in Terminal |
| Separating accounts/calendars | read from all calendars; write only to calendars recorded in `~/Library/Application Support/Nous/calendar-policy.json` (by `calendarIdentifier`, not title) |
| Idempotency | event URL `nous://plan/<plan_id>/<key>`; calendar is the source of truth; re-apply = no-op; duplicates are cleaned |
| Verify writes | `plan apply` always re-reads and runs `verify` |
| Mac ↔ iPhone sync | Nous calendar created in the iCloud source → syncs by iCloud. ❓ Not verifiable by the tool; check on the phone once |
| Reusable CLI/MCP | see above — not adopted |

## Experiments (✅, 2026-12-11)

1. `EKEventStore.authorizationStatus` from a plain CLI under Claude's app: `notDetermined`; the responsible process is the agent app.
2. Minimal `.app` + Info.plist launched with `open -n -W -g --stdout F --args …`: runs with ppid 1, arguments passed, stdout captured; ~3.2 s first launch, ~80 ms afterwards. `--stdout` **appends**, so each call uses a fresh temp file.
3. Same launch inside `codex sandbox` (Seatbelt): fails with `kLSNoExecutableErr` → needs Codex rules to run outside the sandbox.
4. Helper guard self-test (12 cases) passes through the real `open` path.
5. ❓ Pending your approval: grant access, create the `Nous` calendar, real read/write/verify round-trip (see `docs/usage.md`).

## Known limits
- Ad-hoc signing: macOS ties the grant to the code signature, so **rebuilding the helper may require granting access again**. `helper/build.sh` only rebuilds when sources change. A Developer ID certificate would make the identity stable (none installed).
- `EKEvent.url` is used as the ownership marker. ❓ It syncs through iCloud CalDAV in our expectation; confirm with an event created on the Mac and inspected after a round-trip.
- iCloud may rewrite `lastModifiedDate` after sync, so external-edit detection compares content (title/start/end), not timestamps.

## Sources
1. https://github.com/psychquant/che-ical-mcp
2. https://github.com/dvnrsn/eventkit-mcp
3. https://github.com/jason21wc/apple-calendar-mcp
4. https://github.com/l22-io/orchard-mcp
5. https://github.com/miguelarios/macos-calendar-mcp — notes that TCC is attributed to the parent process
6. https://github.com/openai/codex/issues/21228
(all accessed 2026-12-11)
