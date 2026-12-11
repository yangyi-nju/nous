# Plan file format

`data/plans/YYYY-MM-DD.json` — the working copy of the Nous blocks for one day.

```json
{
  "plan_id": "2026-12-11",
  "date": "2026-12-11",
  "timezone": "Asia/Shanghai",
  "blocks": [
    {"key": "thesis",  "title": "毕设｜v0.11 全量实验", "calendar": "学习", "start": "09:00", "end": "11:30", "tag": "research"},
    {"key": "gym",     "title": "无氧训练",             "calendar": "运动", "start": "16:00", "end": "17:30", "tag": "fitness"},
    {"key": "english", "title": "雅思口语",             "calendar": "学习", "start": "20:00", "end": "21:00", "tag": "english",
     "notes": "Part 2 话题练习"},
    {"key": "reading", "title": "阅读",                 "calendar": "阅读", "start": "23:00", "end": "24:00", "tag": "reading"}
  ]
}
```

| Field | Rules |
|---|---|
| `plan_id` | Optional; defaults to `date`. Keep the default for daily plans. |
| `date` | Required, `YYYY-MM-DD`. |
| `timezone` | Optional IANA name; default is the Mac's timezone (`bin/nous time`). |
| `calendar` | Optional plan-level default for blocks without their own. |
| `blocks[].calendar` | Title (or id) of a writable calendar (`bin/nous cal policy`). Required unless the plan sets a default. Changing it moves the event. |
| `blocks[].key` | Required, unique, stable: `[A-Za-z0-9._-]`. **Keep a block's key when moving or renaming it**; a new key means delete + create. |
| `blocks[].title` | Required. Reuse the user's established title (`bin/nous cal history`). |
| `blocks[].start/end` | `HH:MM` on `date`. `24:00`–`47:59` mean the next day. Full ISO datetimes are also accepted. |
| `notes`, `location` | Optional, written to the event. |
| `tag` | Optional, local only; used for totals in the preview. |
| `allow_past` | Optional bool; allows creating or changing blocks that already ended (only when the user asks). |

Rules enforced by the tool:

- Blocks may not overlap each other; back-to-back is fine.
- Local times that don't exist (DST spring-forward) are rejected; ambiguous ones (fall-back) are warned.
- A block removed from the file is deleted from the calendar, **unless it already ended**.
- An event that ended is never changed (unless `allow_past`).
- A changed `calendar` is a move: the old event is deleted, then a new one is created.
- Re-applying an unchanged plan does nothing.

Preview actions: `create`, `update`, `move` (other calendar), `delete`, `delete_duplicate`,
`unchanged`, `keep_past` (ended; left alone), `skip_modified` (edited in Calendar.app since
the last apply; not overwritten unless `--overwrite-modified`), `unmanaged` (the event sits
in a calendar Nous may no longer write; left alone).
