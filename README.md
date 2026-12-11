# Nous

> Human intention. Intelligent execution. Continuous evolution.

Nous (νοῦς, "mind") is my personal AI infrastructure: personal context, skills and
deterministic tools that let an existing agent (Codex, Claude Code) run parts of my
everyday life. It does not implement an agent; it gives agents the context and safe
tools they need.

**Phase 1 — Daily Planning:** plan, reschedule and query my day in my existing Apple Calendar
categories (学习, 运动, …), reusing how I already name things, from one natural-language
request plus one confirmation.

## Quick start
```bash
helper/build.sh              # build the EventKit helper app
bin/nous cal setup           # in Terminal: allow Calendar access
bin/nous cal allow 学习 运动 …  # calendars Nous may add events to
bin/nous cal doctor          # should print "ok": true
cp -n context.example/*.md context/   # then fill in preferences/routines
```
Open the folder in Codex (trust the project) and say: *"帮我安排今天的日程…"*.
Details: [docs/usage.md](docs/usage.md).

## Layout
```
AGENTS.md                     agent instructions (CLAUDE.md imports it)
.agents/skills/daily-planning skill (also .claude/skills via symlink)
.codex/rules/nous.rules       Codex: reads allowed, calendar writes need approval
bin/nous, nous/               deterministic CLI (Python stdlib)
helper/                       NousCalendarHelper.app (Swift/EventKit, write guardrails)
context.example/              personal context templates (context/ is private)
docs/                         research, architecture, decisions, usage, roadmap
evaluations/                  workflow evaluation scenarios
tests/                        unit, workflow and guardrail tests
```
`context/` and `data/` hold personal data and are git-ignored.

## Principles
Reuse mature agents · real needs first · local-first · data outlives agents ·
deterministic code for deterministic work · human in the loop for anything that matters.
See [docs/vision.md](docs/vision.md) and [docs/architecture/architecture.md](docs/architecture/architecture.md).
