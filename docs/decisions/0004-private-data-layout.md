# 0004 — Private data stays in git-ignored folders; templates are committed

- **Status:** accepted (2026-12-11)
- **Choice:** `context/` and `data/` are git-ignored; `context.example/` holds templates. The write policy lives outside the repo in `~/Library/Application Support/Nous/`. No credentials are needed for the MVP.
- **Why:** The repo can be shared/pushed safely; the agent can still read context inside its workspace.
- **Limits:** No backup/history of private data by default.
- **Revisit:** when context grows — make `context/`+`data/` a separate private repo.
