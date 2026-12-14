# nous-calendar (OpenClaw plugin)

Guarded Apple Calendar planning for OpenClaw, backed by the Nous CLI (`bin/nous`) and its
EventKit helper. Built for the OpenClaw pilot (see `docs/evaluation/openclaw-pilot-plan.md`).

## Tools

| Tool | Writes? | What it does |
|---|---|---|
| `nous_calendar_read` | no | `cal events / free / history / calendars / policy` with validated arguments |
| `nous_plan_preview` | no | saves a plan to `<dataDir>/plans/<plan_id>.json` and returns the preview + `preview_hash` |
| `nous_plan_apply` | yes | `plan apply --confirm <hash>`; **a person must approve every call** |

## Guardrails (code, not prompt text)

`before_tool_call` hook:

- `nous_plan_apply`: the plugin recomputes the preview itself and
  - blocks when the run was not started by the user (cron, memory, heartbeat → draft only),
  - blocks when the hash does not match (calendar or plan changed since the user saw it),
  - blocks when there is nothing to write,
  - blocks when any write op (create / update / delete / move, including a move's source
    calendar) touches a calendar outside `allowedCalendars`,
  - otherwise returns `requireApproval` (allow-once / deny only; the approval text is built from
    the plugin's own preview, not the model's wording).
- Shell (`exec` / `bash` / `process`, which is also how Codex-runtime Bash is relayed): blocks
  `nous … plan apply`, `nous … cal allow|setup`, `NousCalendarHelper` and `calendar-policy.json`.

Below that, Nous itself still enforces the global write policy, `nous://` markers and
read-back verification. If a Codex hook times out the call proceeds, so those lower layers matter.

## Config (`plugins.entries.nous-calendar.config`)

```json
{
  "nousBin": "/Users/yy/dev/nous/bin/nous",
  "dataDir": "/Users/yy/nous-pilot/data",
  "allowedCalendars": ["Nous Test"]
}
```

`nousBin` points at the main checkout so the existing helper's calendar permission is reused.
`dataDir` keeps pilot plans and state apart from Codex use.

## Tests

```bash
node --test test/
```

`test/policy.test.ts` covers the decision logic. `test/e2e-fake-calendar.test.ts` runs the real
`bin/nous` against the fake calendar backend; it never touches Apple Calendar.
Needs Node ≥ 23.6 (type stripping) and Python ≥ 3.10 for `bin/nous`.

## Install (pilot)

```bash
openclaw plugins install /Users/yy/dev/nous/integrations/openclaw/nous-calendar --link
openclaw plugins inspect nous-calendar --runtime --json
```
