# 0001 — Reuse Codex as the agent runtime; keep everything else runtime-neutral

- **Status:** accepted (2026-12-11)
- **Problem:** Need an agent that understands requests, plans and calls tools, without building a framework.
- **Options:** Codex (desktop/CLI); Claude Code; own loop on an LLM API / LangGraph.
- **Choice:** Codex for daily use; Claude Code for building Nous. No custom agent loop.
- **Why:** Verified locally that Codex discovers repo skills implicitly, follows AGENTS.md, runs the CLI, and stops for confirmation. Rules + sandbox give a hard approval gate. Mobile remote control exists.
- **Limits:** Codex desktop can't obtain Calendar TCC itself (openai/codex#21228); usage limits depend on plan; alpha CLI.
- **Portability:** AGENTS.md (+ CLAUDE.md import), `.agents/skills` (+ `.claude/skills` symlink), plain CLI, files as state.
- **Revisit when:** Codex usage limits or reliability hurt daily use, or a runtime offers clearly better mobile/scheduling.
