# Research: mobile access and automation (direction only)

Researched 2026-12-11. Not part of the MVP; recorded to guide Phase 3.

## Mobile options

| Option | Effort | Pros | Cons |
|---|---|---|---|
| **Codex on mobile (ChatGPT iOS → connected Mac)** 📄 [1] | ~0 (setup in ChatGPT desktop › Settings › Connections) | Start tasks, follow progress, **approve commands** from the phone; reuses Nous skills and rules unchanged | Mac must stay awake and online; rollout/workspace dependent; ❓ image/voice input not documented; ❓ network reachability from mainland China |
| Apple Shortcuts + SSH to Mac | Low | Siri/voice, share sheet, photos | Needs SSH exposure (Tailscale), output handling, Mac awake |
| Telegram / Feishu bot → `codex exec` | Medium | Chat UX, images, notifications | Running a bot service; inbound-message security; Telegram blocked in mainland China; Feishu works there |
| PWA / web UI | High | Custom UX | A new app to build and secure — avoid |

**Recommendation:** try Codex on mobile first (zero code). The `prompt` rule on `plan apply`
means calendar writes surface as approvals on the phone. Only build a bot if that proves
insufficient (e.g. for photo-based food logging).

Mac sleep: use `caffeinate`/Energy settings or a scheduled wake (`pmset`) only if mobile use
becomes routine (system setting — needs your decision).

## Automation options

| Trigger | Mechanism | When |
|---|---|---|
| Manual | Codex chat | Now (MVP) |
| Scheduled | Codex scheduled tasks in the desktop app 📄 [2]; or `launchd` + `codex exec` | After the daily flow is stable: morning draft plan, evening review |
| Event | Shortcuts automations (time/location/focus) → URL/SSH; Codex app events (web only) | Later |
| Approval-gated | Draft unattended, apply only after approval (rules `prompt`) | Default for any write |

Scheduled runs are unattended: they should only *draft* (write `data/plans/…` and notify),
never apply calendar changes.

## Sources (accessed 2026-12-11)
1. https://learn.chatgpt.com/docs/mobile
2. https://learn.chatgpt.com/docs/automations
