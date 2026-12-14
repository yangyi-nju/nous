# OpenClaw 深度调研

- 仓库：https://github.com/openclaw/openclaw · 文档 https://docs.openclaw.ai
- 版本：npm `openclaw@2026.12.10`（实验所用，build 0f68edc）；最新 beta v2026.12.12-beta.3 · MIT · 396k★
- 调研日期：2026-12-14 · 方式：源码 + 仓库内 `docs/` + Issues/PRs + **Docker 安装实验**

## 1. 架构

- **Gateway**：本地控制平面（会话、工具、事件、渠道连接），WebSocket，默认 18789 端口。
- **客户端**：Control UI（Web）、CLI、TUI。
- **Channels**：Discord、iMessage（`imsg`）、Slack、Telegram、WhatsApp、飞书、Signal 等 20+。
- **Nodes**：配对设备（iOS / Android / macOS / Windows / Linux）提供设备本地能力
  （相机、位置、通讯录、日历、提醒事项、`system.run`、`computer.act`）。
- **Agent runtimes**：内置 harness，或通过插件换成 Codex app-server、Claude 等。
- **扩展**：Tools / Skills（SKILL.md）/ Plugins（plugin SDK）/ ClawHub 注册表。
- 治理：OpenClaw Foundation（501c3），核心团队受雇；OpenAI 是捐助方。📄 README

## 2. 关键能力逐项

| 能力 | 结论 | 依据 |
|---|---|---|
| Agent Runtime | ✅ 自有 runtime + 可插拔 harness | 📄 `docs/concepts/agent-runtimes.md` |
| **Codex 兼容** | ✅ 官方 `codex` 插件：用 Codex app-server 跑 agent turn（原生线程、压缩、工具续接），OpenClaw 负责渠道、审批、会话镜像；支持 **ChatGPT/Codex 订阅登录**；默认 `homeScope: agent` 隔离 Codex 状态，`user` 才共享 `~/.codex`。还能浏览/接管本机 Codex CLI/桌面会话（supervision） | 📄 `docs/plugins/codex-harness*.md`、`extensions/codex/README.md` |
| Personal Context | ✅ 工作区 `USER.md` / `SOUL.md` / `AGENTS.md` | 📄 `docs/concepts/memory.md` |
| 长期记忆 | ✅ 纯 Markdown：`MEMORY.md`、`memory/YYYY-MM-DD.md`、`DREAMS.md`；**provenance**：不可信来源写入的 MEMORY.md 会被隔离 | 📄 |
| Skills | ✅ 加载顺序：`<workspace>/skills` > **`<workspace>/.agents/skills`** > `~/.agents/skills` > managed > workshop > bundled | 📄 `docs/tools/skills.md` · 🧪 Nous skill 原样识别为 `agents-skills-project`，Ready |
| Skill 自我改进 | 🧩 Skill Workshop：agent 自学 skill，带变更历史与撤销 | 📄 |
| MCP | ✅ `openclaw mcp`（mcp.servers 配置 + 渠道桥） | 🧪 CLI help |
| 调度 | ✅ `openclaw automations`（cron 别名），支持时区、one-shot、投递到渠道 | 🧪 创建 `0 7 * * * @ Asia/Shanghai` 成功 |
| 主动执行 | ✅ standing orders、heartbeat、Gmail PubSub、webhook | 📄 `docs/automation/` |
| **权限 / 审批** | ✅ exec approvals：`deny / allowlist / ask / auto / full`；allowlist 支持 **`argPattern`（按参数正则）**；审批可转发到聊天渠道；⚠️ **Codex 运行时下**命令在 Codex 沙箱内执行，`tools.exec.mode` 为 allowlist/deny 时会整个禁掉 Codex 本地执行，auto 时由 Codex Guardian 审查（`docs/tools/permission-modes.md`）；插件工具可用 `before_tool_call → requireApproval` 强制人工审批（`docs/plugins/plugin-permission-requests.md`）；节点上的危险命令（`calendar.add`、`reminders.add`…）需显式 `gateway.nodes.commands.allow` | 📄 `docs/tools/exec-approvals*.md`、`docs/nodes/command-policy.md` |
| 安全默认 | ✅ 容器内未配 token 时**拒绝**绑定 0.0.0.0（🧪 实测）；未知私信发送方默认需配对 | 🧪📄 |
| **移动端** | ✅ App Store 官方 iOS App（iOS 26.2+），Apple Watch；聊天、语音 Talk、作为节点 | 📄 `docs/platforms/ios.md` |
| **Apple Calendar** | ⚠️ iOS 节点：`calendar.events`（读）、`calendar.add`（危险，需 opt-in）；**无 update/delete**。macOS 节点：策略表列出 `calendar.events`，但 macOS App 源码中**未找到处理器**（❓ 需实机确认）。核心不收录 calendar skill，维护者引导到 ClawHub | 💻 `apps/ios/Sources/Calendar/CalendarService.swift`、`src/gateway/node-command-policy.ts`；🗣️ #63142 |
| Apple Reminders | 🧩 内置 skill `apple-reminders`（`remindctl`，macOS）；iOS 节点 list/add | 💻 `skills/apple-reminders/SKILL.md` |
| 数据所有权 | ✅ 状态在 `~/.openclaw`（JSON 配置 + SQLite + Markdown）；`openclaw backup create`（带 SQLite 完整性校验）🧪；`openclaw migrate` 可从 Hermes / Claude 导入 | 🧪📄 |
| Evaluation | ✅ QA Lab + **Personal Agent Benchmark Pack**（10 个场景：提醒、记忆偏好、密钥不泄露、审批拒绝即停、无虚假进度…，mock 模型，需源码 checkout） | 📄 `docs/concepts/personal-agent-benchmark-pack.md` |
| 遥测 | ⚠️ 每日更新检查默认开（版本、平台、粗略位置）；`update.checkOnStart: false` 关闭 | 📄 README |

## 3. 安装实验（🧪 2026-12-14，Docker `node:26-bookworm-slim`）

| 步骤 | 结果 |
|---|---|
| `npm install -g openclaw@2026.12.10 --allow-scripts=openclaw` | 成功，约 2 分钟，包体积 **725 MB** |
| `openclaw --version` | `OpenClaw 2026.12.10 (0f68edc)` |
| 工作区放入 Nous `.agents/skills/daily-planning` → `openclaw skills info daily-planning` | **✓ Ready**，Source `agents-skills-project`，Visible to model: yes，可作命令 |
| `openclaw gateway run --allow-unconfigured`（无 token） | **拒绝启动**：「Refusing to bind gateway to auto without auth」 |
| 配置随机 token、`--bind loopback` 启动 | 成功；空闲 RSS 约 **777 MB**，容器总内存约 **986 MiB** |
| `openclaw automations create "0 7 * * *" --tz Asia/Shanghai --system-event …` | 成功，下次运行时间正确；另有内置「Memory Dreaming」每日 03:00 任务 |
| `openclaw backup create` | 成功（72 KB 归档，SQLite vacuum+hash+完整性检查） |

未做：接入模型 / Codex 登录（需要你的凭证）、配对 iOS App、macOS 节点上的真实日历读写。

## 4. 项目健康、治理与贡献

- 发布：每日 stable + beta；配置 schema 只认当前版本，旧配置靠 `openclaw doctor --fix` 迁移。📄 VISION.md
- 规模：非测试 TS 约 456 万行；open issues 1 万+；安全公告 **723**（14 critical / 250 high；
  最近一条 2026-11-19「delegation could skip approval for restricted agents」）。🗣️
- 贡献规则：bug / 小修直接 PR；**新功能先开 Issue 或 Discord，「Most features are not accepted and should be
  third party plugins」**；每作者最多 20 个 open PR；欢迎 AI 辅助 PR，但需写清问题与验证证据。📄 CONTRIBUTING.md
- 机器人 `openclaw-barnacle` / `clawsweeper` 自动标记 stale 并关闭。

**与日历相关的 Issue（直接影响 Nous）**

| Issue | 状态 | 要点 |
|---|---|---|
| #191004 Android `calendar.update`/`delete` | 关闭（not planned，stale） | 标签 `needs-product-decision`；用户补充用例 |
| #118597 iOS reminders update/complete/delete | 关闭（not planned） | steipete：「a new write contract … **a focused proposal or PR with the allowlist and authorization design is welcome**」 |
| #163274 iOS `calendar.events` 增加参会状态等 | open | `impact:security`、待产品决策 |
| #63142 mac-calendar（AppleScript）漏 iCloud 事件 | 关闭 | 「calendar-specific integrations → ClawHub/workspace skills」 |
| #67187 ekcli TCC 不稳定 | 关闭 | 社区工具，非上游；问题本质 = TCC 身份（Nous ADR 0002 已解决） |

## 5. 对 Nous 的意义

- 作为 **always-on 层 / 移动端 / 渠道 / 调度**，OpenClaw 原生覆盖 Nous 路线图 Phase 2–3 的大部分。
- Nous 的 `daily-planning` skill 可零改动加载（🧪）。日历能力应包装成 **OpenClaw 插件工具**：
  只读工具直接放行，`apply` 用 `requireApproval` 强制审批；插件跑在网关进程中，不受 Codex 沙箱限制
  （exec `argPattern` 方案只适用于内置 harness，Codex 运行时下不成立）📄。见 [试点方案](../evaluation/openclaw-pilot-plan.md)。
- Nous 的日历写入守卫（白名单 + `nous://` 所有权标记 + 预览哈希 + 回读验证）在生态中**没有替代品**，
  适合包装成 ClawHub 插件/skill，并以此为基础向上游提「节点日历修改契约」提案（见
  [contribution-opportunities.md](contribution-opportunities.md)）。
- 风险：Gateway 是常驻、大体量、高频发布、攻击面大的服务；若采用，应只绑定 loopback、关闭不需要的渠道/插件、
  关闭更新遥测、固定版本手动升级。
