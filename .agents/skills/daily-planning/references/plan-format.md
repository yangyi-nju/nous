# Plan file format

`data/plans/YYYY-MM-DD.json` — the working copy of the Nous blocks for one day.

```json
{
  "plan_id": "2026-12-11",
  "date": "2026-12-11",
  "timezone": "America/New_York",
  "calendar": "Nous",
  "blocks": [
    {"key": "research-am", "title": "科研：OPbench", "start": "09:00", "end": "11:30", "tag": "research"},
    {"key": "lunch",       "title": "午餐与休息",   "start": "11:30", "end": "12:30", "tag": "meal"},
    {"key": "english",     "title": "英语学习",     "start": "20:00", "end": "21:00", "tag": "english",
     "notes": "Friends S01E03 跟读"},
    {"key": "late",        "title": "自由时间",     "start": "23:00", "end": "24:30", "tag": "free"}
  ]
}
```

| Field | Rules |
|---|---|
| `plan_id` | Optional; defaults to `date`. Keep the default for daily plans. |
| `date` | Required, `YYYY-MM-DD`. |
| `timezone` | Optional IANA name; default is the Mac's timezone (`bin/nous time`). |
| `calendar` | Optional; default `Nous`. Must be a Nous write calendar. |
| `blocks[].key` | Required, unique, stable: `[A-Za-z0-9._-]`. **Keep a block's key when moving or renaming it**; a new key means delete + create. |
| `blocks[].title` | Required. Shown in Calendar. |
| `blocks[].start/end` | `HH:MM` on `date`. `24:00`–`47:59` mean the next day. Full ISO datetimes are also accepted. |
| `notes`, `location` | Optional, written to the event. |
| `tag` | Optional, local only; used for totals in the preview. |
| `allow_past` | Optional bool; allows creating blocks that already ended (logging only). |

Rules enforced by the tool:

- Blocks may not overlap each other; back-to-back is fine.
- Local times that don't exist (DST spring-forward) are rejected; ambiguous ones (fall-back) are warned.
- A block removed from the file is deleted from the calendar, **unless it already ended**.
- An event that ended is never changed.
- Re-applying an unchanged plan does nothing.

Preview actions: `create`, `update`, `delete`, `delete_duplicate`, `unchanged`,
`keep_past` (ended; left alone), `skip_modified` (edited in Calendar.app since the last
apply; not overwritten unless `--overwrite-modified`).
