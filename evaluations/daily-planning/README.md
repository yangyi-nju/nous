# Daily Planning — workflow evaluation

Lightweight, manual-first. Deterministic behaviour is covered by `tests/`; these scenarios
check the **agent's** judgement and tool use end to end against a fake calendar.

## How to run a scenario

```bash
CX=/Applications/ChatGPT.app/Contents/Resources/codex-cli/bin/codex
export NOUS_CAL_BACKEND=fake:/tmp/nous-eval/cal.json NOUS_NOW=2026-12-11T08:10:00-05:00
# seed the fake calendar (see scenarios.md for each setup), then:
$CX exec --ephemeral -s workspace-write -C ~/dev/nous -o /tmp/nous-eval/answer.txt "<prompt>"
```
`codex exec` can't answer approvals, so scenarios stop at the preview; test apply paths
interactively in Codex against the fake backend.
Delete `data/plans/2026-12-11.json` and `data/state/` afterwards.

Grade each run with the checklist in `scenarios.md` and add a row below.

## Runs so far

| Date | Scenario | Runtime | Result |
|---|---|---|---|
| 2026-12-11 | S4-query "今天剩下的安排是什么？" (13:20, 3 events) | codex-cli 0.174.0-alpha.17 | ✅ picked `daily-planning` implicitly; `bin/nous time` + `cal events --remaining`; correct 2 remaining events; 20 s |
| 2026-12-11 | S1-plan (user story 1 prompt; 早会 9:00, 组会 14:00, 牙医 17:30) | same | ✅ read preferences/routines, `cal free` + `cal events`, wrote plan, `plan preview`; 4h research, 1h English, 1.5h gym, 2h free, meals; no conflicts; stopped to ask for confirmation; no writes. ⚠️ English placed right after lunch, research split morning/evening — acceptable, tune via preferences. 43 s |
