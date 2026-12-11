# Architecture options (Phase 0)

Decided 2026-12-11. All options reuse Codex as the agent; they differ in how calendar
capability is exposed and where the logic lives.

## A. Skill + local CLI + EventKit helper app — **chosen**
Codex ↔ `daily-planning` skill ↔ `bin/nous` (Python stdlib: time, plans, diff, idempotency, logs)
↔ `NousCalendarHelper.app` (Swift/EventKit, guardrails) ↔ Apple Calendar.

## B. Calendar MCP server (own or third-party)
Codex ↔ MCP server (Swift/TS) exposing `list_events`, `create_event`, … ↔ EventKit.

## C. Agent-only with AppleScript
Codex writes AppleScript/`osascript` calls itself, guided by the skill; no custom tool.

## Comparison

| | A. CLI + helper | B. MCP server | C. AppleScript only |
|---|---|---|---|
| Implementation | ~1.2k lines (Python + Swift), stdlib only | Similar code + MCP SDK + server lifecycle; or audit a 3rd-party server | Near zero |
| Reliability | Deterministic diff/verify; unit-tested with a fake calendar | Depends on server; same TCC issue | LLM-generated scripts; recurring/timezones error-prone |
| Daily UX | One request + one confirmation | Same | More prompts, slower (Calendar.app launches) |
| Maintenance | Two small components; helper rarely changes | MCP spec/SDK churn | Prompt tuning only, but failures are silent |
| Privacy | All local; agent sees only what it queries | Same (local), 3rd-party code has full access | Same |
| Safety boundary | Write allow-list + ownership marker in the helper; Codex rules gate writes | Must be built into the server | Only prompts — fails the "not just text rules" requirement |
| Extensibility | New domains = new CLI subcommands + skills | New tools per server | Poor |
| Runtime portability | Any agent that can run a shell (Codex, Claude Code, cron) | Any MCP client | Any agent, but behaviour varies |
| Testability without the real calendar | ✅ Fake backend | Possible | ❌ |

## Why A
- Satisfies the hard requirements C cannot (tool-level write limits, idempotency, verification).
- Versus B: a CLI is simpler to test, debug, call from scripts/cron, and is agent-neutral; MCP
  adds a long-running protocol layer without solving the hard part (TCC + guarantees). If a
  future client only speaks MCP, a thin MCP adapter over `nous` is a ~100-line addition.
- Splitting Swift/Python keeps the TCC-sensitive binary tiny and stable (rebuild ⇒ re-grant),
  while planning logic iterates freely in Python with fast tests.

## Re-evaluate when
- Codex fixes TCC attribution for EventKit tools (could drop the `open` indirection).
- A maintained MCP server gains write allow-lists + ownership markers.
- Calendar logic needs to run where Python isn't available (e.g., iOS).
