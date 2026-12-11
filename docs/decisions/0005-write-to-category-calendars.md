# 0005 — Write into the user's existing category calendars; learn names from history

- **Status:** accepted (2026-12-11), supersedes the single "Nous" calendar from 0002/0003
- **Problem:** The user already organizes life by calendar (学习, 工作, 学校, 运动, 阅读, 面试) and
  has naming habits (`毕设v0.9 开发`, `力量训练-胸、三头`). A separate "Nous" calendar fragments the
  view, and copying the user's wording ("健身｜无氧训练") breaks consistency.
- **Options:** (a) one Nous calendar; (b) category calendars + per-block calendar; (c) b plus a
  stored title→calendar mapping file.
- **Choice:** (b). Each block names its calendar; the write policy lists the category calendars
  (chosen by the user via `bin/nous cal allow`). Ownership is still the `nous://` marker, so the
  user's own events in those calendars stay untouchable. A new `cal history` command exposes past
  titles/calendars/typical durations; the skill makes the agent reuse them. No mapping file — the
  calendar history *is* the mapping and stays current by itself.
- **Moving between calendars:** EventKit can change an event's calendar, but the helper forbids
  it (keeps the guard simple and the helper unchanged, avoiding a TCC re-grant). Python does
  delete + create; the create is only sent after the delete succeeded, so a failure can't
  duplicate an event (worst case: the block is missing and the next apply recreates it).
- **Limits:** text similarity can't see synonyms (无氧 vs 力量训练) — that's the agent's job,
  guided by listing a calendar's titles; history window defaults to 120 days.
- **Revisit when:** naming decisions are often wrong → add explicit aliases to `context/preferences.md`.
