# Nous architecture (Phase 1)

```
 You ──(Codex chat: desktop / iPhone remote / codex exec)──▶ Codex (agent runtime, reused)
                                                              │ AGENTS.md (global rules)
                                                              │ .agents/skills/daily-planning (procedure)
                                                              │ context/*.md (personal context, on demand)
                                                              ▼
                       .codex/rules/nous.rules: reads allow · writes prompt (outside sandbox)
                                                              ▼
                     bin/nous  (Python stdlib; deterministic; JSON in/out)
                     ├─ timeutil   time, timezones, DST, free slots
                     ├─ planner    validate · conflicts · preview(diff+hash) · apply · verify · pull
                     ├─ store      data/plans, data/state, data/logs (private, git-ignored)
                     └─ calendar_backend ── FakeBackend (tests/evals)
                                         └─ HelperBackend ── open -n -W ──▶ NousCalendarHelper.app
                                                                            (Swift, EventKit, guardrails,
                                                                             own TCC identity)
                                                                                    ▼
                                                                Apple Calendar ⇄ iCloud ⇄ iPhone
```

## Responsibilities

| Layer | Owns | Does not own |
|---|---|---|
| Codex | Understanding intent, planning trade-offs, dialogue, approvals UI | Time math, writes, verification |
| `AGENTS.md` | Workspace-wide rules: safety tiers, context loading, tool use | Domain procedures |
| Skill `daily-planning` | When/how to plan; principles; output format | Data, code |
| `context/` | Who the user is, goals, preferences, routines, constraints | Logs, plans |
| `bin/nous` | Deterministic operations with structured errors | Judgement calls |
| Helper app | EventKit access; **hard** write guardrails | Planning logic |
| Apple Calendar | Storage, display, notifications, sync (source of truth for schedules and for the user's naming habits) | — |
| `data/` | Plan working copies, apply state, audit log | Source of truth |

## Key mechanisms
- **Ownership:** an event is Nous-managed iff it is in a policy write calendar **and** its URL is `nous://plan/<plan_id>/<key>`. Helper refuses all other writes, recurring events and in-place calendar changes; Python performs a move as delete + create (create only after the delete succeeded).
- **Write policy:** `~/Library/Application Support/Nous/calendar-policy.json` (outside the repo and outside Codex's writable sandbox roots) — the user's category calendars (学习, 工作, 运动, …). Changed only with `bin/nous cal allow` (Codex rule: prompt).
- **Vocabulary from history:** `cal history` aggregates past events by (title, calendar) with count, last date, typical start and duration, plus a text-similarity search. The agent maps meaning (无氧 ≈ 力量训练) and reuses titles, calendars and durations; the tool never invents titles.
- **Preview → approve → apply:** `preview_hash` fingerprints the ops and conflicts. `apply --confirm HASH` recomputes and refuses on mismatch (`stale_preview`) or unapproved conflicts.
- **Idempotency:** calendar markers are the key, so re-applying, retrying after partial failure, or losing `data/state` never duplicates events. Duplicates found are removed.
- **Past protection:** events that ended are never changed or deleted.
- **External edits:** if an event's title/time differs from what Nous last wrote, the preview marks it `skip_modified`; `plan pull` adopts the user's edits.
- **Verification:** every apply re-reads the calendar and checks each block exists once with the planned values. Partial failures are reported per op.
- **Audit:** `data/logs/calendar-YYYY-MM.jsonl`.

## Data placement

| Data | Where | Git |
|---|---|---|
| Code, skills, docs, templates, tests | repo | ✅ |
| Personal context | `context/` | ❌ ignored |
| Plans, state, logs | `data/` | ❌ ignored |
| Calendar write policy | `~/Library/Application Support/Nous/` | ❌ outside repo |
| Calendar events | Apple Calendar / iCloud | — |
| Credentials | none needed (TCC grant) | — |

Recommended later: make `context/` + `data/` a separate private git repo (or Time Machine-covered folder) for history and backup.

## Extending to a new life domain
1. Use the agent directly for the task a few times; write down what went wrong.
2. Add a skill in `.agents/skills/<domain>/` (procedure + references).
3. Move deterministic parts into `bin/nous <domain> …` with tests and a fake backend.
4. Add Codex rules for read (`allow`) vs write (`prompt`) commands.
5. Add eval scenarios. Existing modules don't need changes.
