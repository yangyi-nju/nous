# 0002 — Apple Calendar via a small EventKit helper app launched with `open`

- **Status:** accepted (2026-12-11)
- **Problem:** Read/write Apple Calendar reliably from agents; macOS attributes calendar permission to the responsible app (agent hosts lack usage strings → silent denial); Codex sandbox blocks EventKit/LaunchServices.
- **Options:** AppleScript; PyObjC; CalDAV; third-party MCP servers; own Swift CLI; own Swift app bundle.
- **Choice:** `NousCalendarHelper.app` (Swift, ~400 lines, no deps) with its own Info.plist, launched via `open -n -W -g --stdout`, so it is its own TCC principal. Python `bin/nous` holds all other logic. Codex rules run `bin/nous` outside the sandbox (reads allow, writes prompt).
- **Why:** Works under any host (Terminal, Codex, Claude); EventKit handles recurrence/timezones; guardrails live in the binary that holds the permission.
- **Limits:** ad-hoc signature → rebuild may require re-granting; ~80 ms launch overhead per call; macOS-only.
- **Revisit when:** a Developer ID cert is available (stable identity) or Codex fixes TCC attribution.
