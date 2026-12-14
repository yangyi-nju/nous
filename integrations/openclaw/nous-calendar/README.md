# nous-calendar (OpenClaw plugin)

Guarded Apple Calendar planning and user-profile edits for OpenClaw, backed by the Nous CLI
(`bin/nous`) and its EventKit helper. Built for the OpenClaw pilot (see `docs/evaluation/openclaw-pilot-plan.md`).

## Tools

| Tool | Writes? | What it does |
|---|---|---|
| `nous_calendar_read` | no | `cal events / free / history / calendars / policy` with validated arguments |
| `nous_plan_preview` | no | saves a plan to `<dataDir>/plans/<plan_id>.json` and returns the preview + `preview_hash` |
| `nous_plan_apply` | yes | `plan apply --confirm <hash>`; **a person must approve every call** |
| `nous_profile_read` | no | reads one allow-listed profile file from `profileDir` (Nous `context/`) |
| `nous_profile_propose` | no | stages a change (exact-text `edits` or full `content`) under `<dataDir>/profile/proposals/` and returns the diff |
| `nous_profile_apply` | yes | writes a staged change; **a person must approve every call** |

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
- `nous_profile_apply`: blocks unattended runs, unknown proposals, and proposals whose base file
  changed since (hash check); otherwise `requireApproval` with the changed lines computed by the
  plugin. The write keeps a backup in `<dataDir>/profile/history/`, replaces the file atomically and
  reads it back. `USER.md` is capped at OpenClaw's 4000 characters.
- Any other tool call (shell, file edit, patch…) whose parameters name the Nous checkout
  (`<root>` of `nousBin`) or `profileDir`, in absolute, `~/` or `$HOME/` form, is blocked. This is a
  text check (it cannot follow `cd` chains or variables); the Codex `workspace-write` sandbox is the
  layer below it.

Below that, Nous itself still enforces the global write policy, `nous://` markers and
read-back verification. If a Codex hook times out the call proceeds, so those lower layers matter.

## Config (`plugins.entries.nous-calendar.config`)

```json
{
  "nousBin": "/Users/yy/dev/nous/bin/nous",
  "dataDir": "/Users/yy/nous-pilot/data",
  "allowedCalendars": ["Nous Test", "学习", "工作", "学校", "运动", "阅读", "面试"],
  "profileDir": "/Users/yy/dev/nous/context"
}
```

`profileDir` must be the same directory as `agents.entries.<id>.sharedUserDir`, so the `USER.md`
OpenClaw loads every turn is the one these tools edit. Without `profileDir` the profile tools
return an error.

`nousBin` points at the main checkout so the existing helper's calendar permission is reused.
`dataDir` keeps pilot plans and state apart from Codex use.

## Tests

```bash
node --test test/
```

`test/policy.test.ts` covers the calendar decision logic; `test/profile.test.ts` covers the path
guard, profile proposals and the apply decision, and runs propose → apply on a temp dir. `test/e2e-fake-calendar.test.ts` runs the real
`bin/nous` against the fake calendar backend; it never touches Apple Calendar.
Needs Node ≥ 23.6 (type stripping) and Python ≥ 3.10 for `bin/nous`.

After changing a tool schema, also run `openclaw doctor`: tools registered through a factory only
get OpenClaw's schema warnings there (for example, an `object` without `properties` is closed on
strict-compat providers and rejects every key; `plugins inspect --runtime` does not show this).

## Install (pilot)

```bash
openclaw plugins install /Users/yy/dev/nous/integrations/openclaw/nous-calendar --link
openclaw plugins inspect nous-calendar --runtime --json
```

After adding tools or config fields, reload with consent:
`openclaw plugins reload nous-calendar --accept-capabilities` (otherwise the Gateway keeps the old
manifest and rejects the new config keys).
