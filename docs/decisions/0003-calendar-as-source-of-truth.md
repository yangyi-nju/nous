# 0003 — Calendar is the source of truth; plans are working copies keyed by markers

- **Status:** accepted (2026-12-11); amended by 0005 (blocks live in the user's category calendars)
- **Problem:** Idempotent writes, safe retries, user edits in Calendar.app, no duplicate data store.
- **Options:** SQLite mapping table; local JSON state as truth; markers inside events.
- **Choice:** Each block's event carries `url = nous://plan/<plan_id>/<key>`. Preview diffs the plan against events found by marker. Local state only records "what Nous last wrote" (to detect external edits) and is safe to lose. One plan per day (`plan_id` = date).
- **Why:** No database; crash between write and state save can't cause duplicates; user edits are visible.
- **Limits:** relies on `EKEvent.url` surviving iCloud sync (to verify on device); users can see the URL field in event details.
- **Revisit when:** tasks need state beyond the calendar (Phase 2 task tracking / reviews) → consider SQLite then.
