# Using Nous

## One-time setup (≈5 minutes)

1. **Build the calendar helper**
   ```bash
   helper/build.sh
   ```
2. **Grant Calendar access and create the `Nous` calendar.** Run in **Terminal.app** (not inside Codex):
   ```bash
   bin/nous cal setup
   ```
   Click **Allow** on the macOS dialog for "Nous Calendar Helper". This creates an iCloud calendar
   named `Nous` (falls back to "On My Mac" if iCloud Calendar is off) and records it as the only
   write target in `~/Library/Application Support/Nous/calendar-policy.json`.
   Add `--test-calendar` to also create a local `Nous Test` calendar for integration tests.
3. **Check:** `bin/nous cal doctor` → `"ok": true`.
4. **Fill in your context:** edit `context/preferences.md` and `context/routines.md` (wake/sleep,
   meals, best focus hours). Unknown items can stay `(待确认)`.
5. **Codex:** open this folder as a project in the ChatGPT desktop app (Codex) and **trust** it, so
   `.codex/rules/nous.rules` loads (reads run without prompts, calendar writes ask for approval).
   CLI alternative:
   ```bash
   alias codex=/Applications/ChatGPT.app/Contents/Resources/codex-cli/bin/codex
   cd ~/dev/nous && codex
   ```
6. **iPhone:** in Calendar on the iPhone, make sure the `Nous` calendar is visible. Create one plan and
   check that it shows up on the phone (sync is iCloud's job; Nous can't verify it).

## Daily use (in Codex, from the Nous project)

| You say | What happens |
|---|---|
| 今天主要推进 OPbench，预计4小时。下午健身，英语1小时，晚上留点自由时间。帮我安排今天的日程。 | Reads calendar + preferences, drafts a plan, shows preview → you reply "确认" → writes + verifies |
| 帮我把明天下午2点到4点安排为科研工作，晚上8点到9点学习英语。 | Direct preview of the two blocks → confirm → write |
| 下午两点临时有一个会议，预计一小时。帮我重新安排今天剩下的计划。 | Keeps past blocks, moves the rest, shows the diff → confirm |
| 今天剩下的安排是什么？/ 这周有哪些空闲时间？ | Read-only answer |
| 把今天的 Nous 安排都清掉 | Preview deletes of future Nous blocks → confirm |

You can mention `$daily-planning` to force the skill, but it is picked automatically.
Codex asks for approval before `bin/nous plan apply`; approving it is your second confirmation.

You can still edit or drag Nous events in Calendar.app; the next planning run adopts your edits
(`plan pull`). Events in your other calendars are never changed.

## Command reference

```bash
bin/nous time
bin/nous cal doctor | calendars
bin/nous cal events --date today|tomorrow|YYYY-MM-DD [--days 7] [--remaining] [--format text]
bin/nous cal free --date today [--day-start 08:00 --day-end 23:00] [--after-now]
bin/nous plan pull --date D
bin/nous plan validate|preview|verify data/plans/D.json [--format text]
bin/nous plan apply data/plans/D.json --confirm <preview_hash> [--allow-conflicts] [--overwrite-modified]
```

Exit codes: 0 ok · 1 not ok (e.g. verification failed, stale preview) · 2 invalid input · 3 calendar error.

## Testing

```bash
python3 -m unittest discover -s tests -t .
```
Uses a fake calendar (no access needed); also runs the helper's Swift guard self-test if built.
Try the CLI against the fake calendar without touching real data:
```bash
export NOUS_CAL_BACKEND=fake:/tmp/nous-fake.json NOUS_DATA_DIR=/tmp/nous-data NOUS_NOW=2026-12-11T08:00:00-05:00
bin/nous cal setup && bin/nous cal events --format text
```

## Troubleshooting

| Symptom | Fix |
|---|---|
| `no_calendar_access` | Run `bin/nous cal setup` in Terminal; or System Settings › Privacy & Security › Calendars › enable *Nous Calendar Helper* |
| Access lost after `helper/build.sh --force` | Expected (new ad-hoc signature). Re-run `bin/nous cal setup` |
| `helper_failed … LaunchServices blocked` | Command ran inside the Codex sandbox: trust the project so the rules load, or approve running it outside the sandbox |
| `calendar_not_writable` | The plan targets a calendar not in the write policy |
| `stale_preview` | Calendar changed after the preview; preview again |
| Events not on iPhone | Check the `Nous` calendar is iCloud-backed and visible on the phone; iCloud sync delay |

## Known issues
- Helper permission tied to an ad-hoc signature (see above).
- `EKEvent.url` marker sync through iCloud not yet verified on device.
- Codex CLI is not on PATH (bundled in ChatGPT.app).
- `context/` and `data/` have no backup by default.
- Ambiguous DST times (one night a year) resolve to the first occurrence with a warning.
