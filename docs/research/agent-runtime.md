# Research: Agent Runtime (Codex / Claude Code)

Researched 2026-12-11. ✅ = verified on this Mac, 📄 = from official docs, ❓ = unverified assumption.

## Local environment (✅)

| Item | Value |
|---|---|
| OS | macOS 26.5.1 (25F80), arm64 |
| Codex | `codex-cli 0.174.0-alpha.17`, bundled in ChatGPT.app: `/Applications/ChatGPT.app/Contents/Resources/codex-cli/bin/codex` (not on PATH) |
| Claude Code | 2.1.261 |
| Python | 3.12.13 (Homebrew) — stdlib only, no packages needed |
| Swift | 6.3.2 (Command Line Tools; no Xcode; no signing identities) |
| Timezone | America/New_York (DST-observing) |

Codex features present (✅ `codex features list`): `hooks`, `plugins`, `in_app_local_automation`, `computer_use`, `apps`, `browser_use`. Existing user setup: `~/.codex/automations/` (heartbeat-style scheduled task), user skills in `~/.codex/skills/`, several MCP servers in `~/.codex/config.toml`.

## Answers to the ten questions

1. **Codex as the main runtime?** Yes. ✅ `codex exec` in this repo picked the `daily-planning` skill implicitly, loaded `AGENTS.md`, ran `bin/nous` and stopped for confirmation before writing (see `evaluations/daily-planning/README.md`). Nothing needs wrapping.
2. **Reading context and skills.** 📄 Codex reads `AGENTS.md` from `~/.codex` then root→cwd (32 KiB combined cap) [1]; skills from `$CWD/.agents/skills` up to the repo root, `~/.agents/skills`, `/etc/codex/skills`, bundled [2]. Only name+description+path are preloaded (≤2% context or 8,000 chars); the body is read on use [2]. Personal context is plain Markdown that skills tell the agent to read on demand.
3. **Calling local CLIs / scripts / MCP.** ✅ Plain shell commands work. 📄 MCP via `codex mcp add` / `config.toml`. Nous uses a CLI (no MCP needed: lower overhead, testable, runtime-neutral).
4. **Interactive vs non-interactive.** ✅ Interactive: ChatGPT desktop app (Codex) or `codex` TUI. Non-interactive: `codex exec` (`--json`, `--output-schema`, `-o`, `--ephemeral`, `resume`). 📄 Codex SDK and `app-server` exist for embedding — not needed now.
5. **Sessions, permissions, approvals.** 📄 Sandbox modes `read-only` / `workspace-write` / `danger-full-access`; on macOS via Seatbelt [3]. **Rules** (`prefix_rule` in `.rules`, Starlark) decide per command prefix: `allow` (run *outside* the sandbox without prompting), `prompt`, `forbidden` [4]. Project rules in `<repo>/.codex/rules/` load only once the project is trusted [4]. ✅ `codex execpolicy check` confirms `.codex/rules/nous.rules`: reads → `allow`, `plan apply` / `cal setup` → `prompt`, everything else → default.
6. **Scheduling / events.** 📄 "Scheduled tasks" (formerly automations) are created in the ChatGPT desktop app/web; local ones need the Mac awake and the app running; they run unattended with `approval_policy = "never"` where allowed [5]. Alternative: `launchd` + `codex exec`. Not needed for MVP.
7. **Cost control.** Use the subscription (no API key). Keep `AGENTS.md` short, load context per skill, push deterministic work into the CLI (fewer tokens, fewer turns). Measured: a query ≈ 20 s, a full day plan ≈ 43 s.
8. **Subscription / API / ToS limits.** ❓ Usage limits depend on the ChatGPT plan; not measured. Model availability changes (docs note model retirements) — skills must not depend on a specific model.
9. **What must be built ourselves.** Calendar access (no EventKit tool in Codex), plan validation / conflict detection / idempotency, the write guardrails, personal context content. Everything else is reused.
10. **Lowering runtime switching cost.** Runtime-neutral layers: `AGENTS.md` (Codex) + `CLAUDE.md` = `@AGENTS.md` (Claude Code); one skill directory `.agents/skills/` symlinked to `.claude/skills/`; tools are a plain CLI with JSON I/O; state is in files and Apple Calendar, never in agent sessions.

## Critical finding: macOS Calendar permission (TCC) under agents

- 📄 openai/codex#21228 (open, 2026-12-11): EventKit CLIs launched from the Codex desktop app get "access denied" with **no permission prompt**, because macOS attributes the request to the responsible app (Codex/ChatGPT.app), whose Info.plist lacks calendar usage strings [6]. A second report: `workspace-write` sandbox also blocks EventKit [6].
- ✅ Our shell's parent here is Claude's app bundle — same class of problem.
- ✅ **Fix used by Nous:** ship the EventKit code as a tiny `.app` with its own `Info.plist` and launch it via LaunchServices (`open -n -W -g --stdout … --args …`). It then runs as its own responsible process (ppid = 1), so the permission belongs to *Nous Calendar Helper* regardless of which agent or terminal calls it. Measured latency ≈ 80 ms per call after first launch.
- ✅ `open` is blocked inside Codex's Seatbelt sandbox (`kLSNoExecutableErr`, tested with `codex sandbox`). Hence the project rules run `bin/nous` outside the sandbox (reads: allow; writes: prompt).

## Claude Code compatibility (📄, ✅ structure)
Claude Code reads `CLAUDE.md` (which imports `AGENTS.md`) and skills from `.claude/skills/` (symlink to `.agents/skills/`). Project permissions in `.claude/settings.json` mirror the Codex rules (reads allowed, `plan apply` asks).

## Sources
1. https://learn.chatgpt.com/docs/agent-configuration/agents-md (2026-12-11)
2. https://learn.chatgpt.com/docs/build-skills (2026-12-11)
3. https://learn.chatgpt.com/docs/agent-approvals-security (2026-12-11)
4. https://learn.chatgpt.com/docs/agent-configuration/rules (2026-12-11)
5. https://learn.chatgpt.com/docs/automations (2026-12-11)
6. https://github.com/openai/codex/issues/21228 (2026-12-11)
