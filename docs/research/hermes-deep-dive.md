# Hermes Agent 深度调研

- 仓库：https://github.com/NousResearch/hermes-agent · 文档在仓库 `apps/docs/content/`
- 版本：v1.0.3（2026-12-12）；实验用 main@5feb54af（2026-12-13，`hermes --version` 显示 2026.9.24 构建线）· MIT · 272k★
- 调研日期：2026-12-14 · 方式：源码 + 仓库内文档 + Issues/PRs + **Docker 安装实验**

## 1. 架构

Python 自研 agent loop（`run_agent.py`、`agent/`）+ 工具注册（`tools/`、`toolsets.py`）+ 消息网关
（`gateway/`，平台适配在 `plugins/platforms/`）+ TUI（`ui-tui`）+ Desktop App + Web dashboard。
终端后端可选 local / Docker / SSH / Modal / Daytona / Vercel Sandbox。状态在 `~/.hermes/`
（`config.yaml`、`SOUL.md`、`memories/`、`skills/`、`sessions/`、`cron/`…）。🧪

## 2. 关键能力逐项

| 能力 | 结论 | 依据 |
|---|---|---|
| Agent Runtime | ✅ 自有 loop；多 provider（Nous Portal、OpenRouter、OpenAI…） | 📄 README |
| **Codex 兼容** | ✅（opt-in）**Codex App-Server Runtime**：`openai/*`、`openai-codex/*` 回合交给 `codex app-server` 执行（shell/apply_patch/沙箱都在 Codex 内），可用 **ChatGPT 订阅**；Hermes 作为外壳（会话库、网关、记忆与 skill 复盘）。⚠️ 会在 **`~/.codex/config.toml` 注册 Hermes MCP 回调**，并迁移你已安装的 Codex 插件 | 📄 `user-guide/features/codex-app-server-runtime.md` |
| 另：Codex 作为推理 provider | ✅ `openai-codex` provider（ChatGPT OAuth） | 💻 `hermes_cli/auth_codex.py` |
| Personal Context | ✅ `SOUL.md`（人格）、`USER.md`、上下文文件 | 📄 |
| 长期记忆 | ✅ agent 自管 `MEMORY.md`/`USER.md` + 周期性提醒持久化 + FTS5 会话检索 + 可选 Honcho 用户建模 | 📄 README、`features/memory.md` |
| **Skill 自我改进** | ✅ **最强**：复杂任务后自动建 skill，使用中修补（`skill_manage`）；**Curator** 定期（默认 7 天、空闲 2 小时）把 14 天未用标 stale、30 天归档，辅助模型提合并建议；never auto-delete；`--dry-run` 可预览 | 📄 `features/skills.md`、`features/curator.md` |
| Skills 标准 | ✅ agentskills.io；项目 `.agents/skills` **需 `hermes skills trust` 后才加载**（安全门）；curator 不改项目 skill | 📄 · 🧪 |
| MCP | ✅ | 📄 `features/mcp.md` |
| 调度 | ✅ `hermes cron create <cron> <prompt> --skill … --timezone … --script … --no-agent`；`--no-agent` 可只跑确定性脚本 | 🧪 |
| 主动执行 | ✅ heartbeat、loops、kanban、webhook | 📄 |
| **权限 / 审批** | ⚠️ 硬编码危险模式 + 用户 `approvals.deny`（glob，绝对拒绝）+ `command_allowlist`（放行）；模式 `smart`（**辅助 LLM 判风险**）/ `manual` / YOLO。**不能声明「某条普通命令必须问我」**——`bin/nous plan apply` 不属危险模式，smart 下由模型决定。cron / 无人值守默认 `deny` 危险命令 | 📄 `user-guide/security.md` |
| 移动端 | ⚙️ Telegram、Discord、Slack、WhatsApp、Signal、Email、BlueBubbles(iMessage)、LINE、Matrix…；Android 走 Termux；**无原生 iOS App** | 💻 `plugins/platforms/` |
| Apple Calendar | ❌ 无 skill；`weekly-review-planning` 只说「Apple Calendar or Google Calendar」 | 💻 |
| Apple Reminders | 🧩 内置 `apple-reminders`（`remindctl`） | 💻 `skills/apple/` |
| macOS TCC | ⚠️ 已知问题：LaunchAgent 在隐私设置里显示为 `osascript`（#123118 open）；Desktop App 缺日历用途说明（#39827 已修） | 🗣️ |
| 数据所有权 | ✅ 本地 `~/.hermes`；`hermes backup`（zip，含配置/skills/会话）；可从其他 agent 导入 | 🧪📄 |
| Evaluation | ⚙️ `evals/`、batch runner、trajectory 生成（面向训练） | 💻 |
| 安装/维护 | ⚠️ **不支持 pip 构建**（`Building wheels or sdists for hermes-agent is not supported`）；官方安装器通过自研 PM 拉取 Python 3.14、Node、pnpm、ripgrep、FFmpeg；安装后 `~/.hermes` **2.0 GB** + 源码 353 MB | 🧪 |

## 3. 安装实验（🧪 2026-12-14，Docker `python:3.12-slim`）

| 步骤 | 结果 |
|---|---|
| `pip install git+…@v1.0.3` | 失败（容器内克隆大仓库超时）|
| `pip install <源码目录>` | 失败：项目明确禁止 wheel/sdist 构建 |
| `bash setup-hermes.sh`（源码官方开发入口） | 成功，约 2 分 49 秒；PM 安装 Python 3.14.9 |
| `hermes --version`（PATH 中的 shim） | 报错「checkout is active … refusing」；改用 `python -m hermes_cli.main` 正常 |
| Nous 工作区 `hermes skills list` | 未出现 → `hermes skills trust` 后显示 `daily-planning │ project │ enabled` |
| `hermes cron create "0 7 * * *" … --skill daily-planning` | 成功写入；提示「Scheduler is not ready … no gateway」（预期，需常驻 gateway） |
| `hermes backup --help` | 支持完整/快速备份 |

未做：模型接入、Codex runtime（需你的 ChatGPT 登录且会改 `~/.codex/config.toml`）、消息渠道。

## 4. 项目健康、治理与贡献

- 体量与积压：**21,107 open issues、34,874 open PRs**；近一个月合并约 3,659 个 PR（大量由 agent 产生）。🗣️
- CONTRIBUTING：优先级 bug > 跨平台 > 安全 > 健壮性 > **仅广泛有用的新 skill** > 新工具（很少需要）；
  小众 skill 应发到 Skills Hub 而非主仓库；提交前必须搜重复。📄
- 安全公告 3 条（已发布）。
- LifeOS 曾用「Hermes sidecar」承载 iMessage，2026-11-01 被自研 Relay 取代 📄（侧面说明作为组件被集成过）。

## 5. 对 Nous 的意义

- **最值得借鉴**：skill 自我改进 + curator 的生命周期管理（active → stale → archived、pin、dry-run），
  正对应你的目标「沉淀和改进 Skills」。
- **不适合作为唯一底座**：审批模型无法强制「写日历前由人确认」；无 iOS App；macOS TCC 身份问题未解；
  上游积压巨大，贡献难以被看见。
- 若采用，Nous 的写入安全必须完全依赖 `bin/nous` / helper 层自身（这正是 Nous 设计的初衷：守卫在工具层）。
