# Research: related projects and lessons for Nous

Researched 2026-12-11. Only projects that change a design decision are listed.

> Superseded for LifeOS / OpenClaw by the deeper 2026-12-14 survey:
> [personal-agent-survey.md](personal-agent-survey.md).

## Daniel Miessler — Personal AI Infrastructure (PAI) → LifeOS
- **What:** open-source personal AI layer built on Claude Code; skills + hooks + Markdown context; v5 has ~45 skills, 171 workflows, 37 hooks and a local dashboard daemon [1][2].
- **Useful ideas:** "Context *is* the skills" (domain knowledge lives next to the procedure); "prompts wrap code, code doesn't wrap prompts" (routing: code → CLI → workflow → SKILL.md); filesystem + ripgrep instead of RAG [2].
- **Limits:** Claude-Code-specific; heavy context load; large surface to maintain [2].
- **Applied to Nous:** deterministic CLI behind a thin skill; Markdown context; no vector DB. Not adopted: dozens of skills/hooks up front.

## OpenClaw (formerly Clawdbot/Moltbot)
- **What:** self-hosted always-on personal agent gateway (TypeScript): chat channels (Telegram/WhatsApp/…), cron/heartbeats, Markdown memory, SKILL.md skills, ClawHub registry [3][4].
- **Useful ideas:** memory as readable Markdown; per-channel sessions; pairing codes + allow-lists for inbound messages.
- **Limits / warnings:** its own agent loop to maintain; the third-party skill registry became a major attack surface (malicious skills, exposed instances, CVEs in 2026) [3][4].
- **Applied to Nous:** don't run a home-grown always-on gateway yet; vet any third-party skill/MCP; keep the write boundary in code, not prompts.

## Apple Calendar MCP servers
See `apple-calendar.md`. Lesson: TCC attribution is the #1 practical problem everyone hits; guardrails (confirmation, allow-lists) are rare and inconsistent.

## Codex native capabilities (official)
Skills, rules, scheduled tasks, mobile remote control and the app-server cover most "harness" needs (see `agent-runtime.md`). Lesson: the scarce part is personal context + reliable domain tools, not agent plumbing.

## Takeaways for Nous
1. Reuse the harness (Codex/Claude Code); invest in tools that are deterministic and testable.
2. Enforce safety at the tool boundary; prompts are advisory.
3. Plain files (Markdown/JSON) beat databases and vector stores at this scale.
4. Grow the number of skills only from real repeated needs.
5. Treat third-party skills/MCPs like dependencies with full access to your life — review before installing.

## Sources (accessed 2026-12-11)
1. https://github.com/danielmiessler/Personal_AI_Infrastructure
2. https://danielmiessler.com/blog/personal-ai-infrastructure-december-2025
3. https://en.wikipedia.org/wiki/OpenClaw
4. https://ocdevel.com/mlg/mla-29
