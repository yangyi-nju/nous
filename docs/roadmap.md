# Roadmap

No deadlines; each step starts only when the previous one is actually used.

> **2026-12-14 — new feature work paused** pending the route decision in
> [decisions/0006-adopt-vs-build.md](decisions/0006-adopt-vs-build.md). If accepted, Phases 2–3
> use platform features (Codex or OpenClaw) instead of Nous code; see
> [research/feature-gap-analysis.md](research/feature-gap-analysis.md). Next step: the 2-week
> [OpenClaw pilot](evaluation/openclaw-pilot-plan.md) (awaiting your go-ahead).

## Phase 0 — research & validation ✅ (2026-12-11)
Codex runtime, skills loading, Calendar TCC workaround, architecture choice. See `docs/research/`.

## Phase 1 — Daily Planning MVP (current)
- ✅ Workspace, AGENTS.md, context templates, `daily-planning` skill, Codex rules
- ✅ `bin/nous` calendar + plan commands, helper app with guardrails, tests (fake calendar)
- ✅ Codex workflow verified on a fake calendar (query + planning)
- ⏳ Real-calendar setup and round-trip (needs your permission grant)
- ⏳ iPhone sync check; one week of real daily use; note every friction point

## Phase 2 — daily loop (after ~1–2 weeks of use)
- Evening review: compare plan vs. what happened (user feedback is the source of completion,
  not "the event ended"); store in `data/reviews/`.
- Carry over unfinished items to tomorrow's draft.
- Weekly planning skill; link to `context/goals.md`.
- Apple Reminders as the task inbox (reuse the helper; EventKit supports reminders).
- Refine preferences from repeated corrections.

## Phase 3 — mobile & automation
- Codex on mobile (connected Mac) as the phone entry point.
- Scheduled morning draft / evening review (drafts only; writes still need approval).
- Decide on Mac wake/sleep policy.

## Phase 4+ — new domains, one at a time
Fitness log → diet → English learning → content pipeline → finance analysis → knowledge.

## Candidate improvements (do when they hurt)
- Developer ID signing for a stable helper identity.
- Private git repo / backup for `context/` + `data/`.
- Simple metrics from `data/logs` (apply success rate, user edits after apply).
- MCP adapter over `bin/nous` if a client needs it.
