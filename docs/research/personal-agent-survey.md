# Personal Agent 生态调研总览

调研日期：2026-12-14。取代 [`ecosystem-survey.md`](ecosystem-survey.md)（2026-12-11）中关于 LifeOS / OpenClaw 的结论。
深度报告：[LifeOS](lifeos-deep-dive.md) · [OpenClaw](openclaw-deep-dive.md) · [Hermes Agent](hermes-deep-dive.md)
差距分析：[feature-gap-analysis.md](feature-gap-analysis.md) · 评测：[../evaluation/personal-agent-evaluation.md](../evaluation/personal-agent-evaluation.md)
决策：[../decisions/0006-adopt-vs-build.md](../decisions/0006-adopt-vs-build.md)

## 方法

- 浅克隆 5 个仓库（`/tmp/nous-research/src`，不入库），阅读源码、官方文档（仓库内 `docs/`）、
  Issues/PRs、Release、CONTRIBUTING/SECURITY；数据来自 `gh api`（2026-12-14 07:00 UTC 左右）。
- 安装实验在 **Docker 容器**（Linux，Docker 29.2.1）中进行，宿主机 `~/.codex`、`~/.claude`、
  日历、TCC 均未触碰；实验后容器已删除，宿主机不存在 `~/.openclaw` / `~/.hermes`。
- 没有使用任何模型凭证，没有产生付费调用。依赖 LLM 的场景标为「未验证」。

证据标记：🧪 容器实验 · 💻 源码 · 📄 官方文档 · 🗣️ Issue/PR · ❓ 未验证

支持程度：✅ 原生 · ⚙️ 配置 · 🧩 插件/Skill · 🔧 少量二次开发 · 🏗️ 需改核心 · ❌ 不支持 · ❓ 未验证

## 候选项目快照（2026-12-14）

| | LifeOS | OpenClaw | Hermes Agent | NanoClaw | Gesher |
|---|---|---|---|---|---|
| 定位 | Claude Code 上的「意图层」配置+hooks+skills | 自托管 Gateway：渠道、节点、自动化、插件 | 自研 agent loop + 学习闭环 + 网关 | 小型宿主进程 + 每 agent 一个容器 | Apple 7 个 App 的 Swift CLI/MCP |
| 版本 | v10.0.311.1（12-13） | 2026.12.10 / beta 2026.12.12 | v1.0.3（12-12），canary 每日 | v2026.11.0（11-20） | v1.3.2（11-22） |
| Stars / Forks | 20.9k / 2.6k | 396k / 83k | 272k / 62k | 31k / 12.6k | 3 / 1 |
| 许可 | MIT | MIT | MIT | MIT | GPL-3.0 |
| 语言 / 规模 | TS+Bash，`install/` 约 62.6 万行 TS 💻 | TS，非测试代码约 456 万行 💻 | Python 3.14 + TS UI；安装后约 2.4 GB 🧪 | TS 约 4 万行 💻 | Swift 约 3.6 万行 💻 |
| 治理 | 个人作者；公开仓库由私有源生成，PR「移植」不直接合并（近 200 个关闭 PR 中 49 个 merged）💻🗣️ | OpenClaw Foundation（501c3），核心团队受雇；新功能多数要求做成第三方插件 📄 | Nous Research 公司；21k open issues、35k open PRs，近一月合并 3.6k PR 🗣️ | 个人+社区；鼓励**自己 fork 改代码** 📄 | 单人维护 |
| 安全公告（已发布） | 14 | **723**（14 critical / 250 high）🗣️ | 3 | 11（1 critical） | — |
| Codex 复用 | Codex「Front Door」：把 LifeOS 镜像进 `$CODEX_HOME`（改全局 Codex 配置）💻 | 官方 `codex` 插件：Codex app-server 作为 harness，可用 ChatGPT 订阅登录 📄 | 可选 Codex app-server runtime；会在 `~/.codex/config.toml` 注册 MCP 回调 📄 | `/add-codex` skill 📄 | 给 Codex 装插件/skills 📄 |
| Apple Calendar | ❌ 公共版无；作者私有 calendar skill 走 Google Calendar API 💻 | 核心无 skill；iOS 节点仅 `calendar.events`/`calendar.add`；macOS app 未实现 💻📄 | ❌ 无 calendar skill 💻 | ❌（容器内无法访问宿主 EventKit） | ✅ 完整 CRUD，但走**私有** CalendarDaemon XPC 💻 |
| Apple Reminders | ❌ | 🧩 内置 skill（`remindctl`）；iOS 节点 list/add 💻 | 🧩 内置 skill（`remindctl`）💻 | ❌ | ✅（私有框架） |
| 移动端 | iMessage（Tex，经第三方托管 Linq + Cloudflare Worker）📄 | **App Store 官方 iOS App**（iOS 26.2+）+ 20+ 渠道（含飞书、iMessage）📄 | Telegram/Discord/Slack/WhatsApp/Signal/邮件/BlueBubbles 等；无原生 iOS App 📄 | 20 渠道（含**微信**）📄 | 无 |
| 定时任务 | Pulse 守护进程（launchd）cron 📄 | `openclaw automations`（cron + 时区）🧪 | `hermes cron`（可绑定 skill、可 `--no-agent` 只跑脚本）🧪 | 有 | 无 |
| 记忆 | Cortex（KNOWLEDGE/WORK/LEARNING）📄 | 工作区 Markdown：`USER.md`/`MEMORY.md`/每日笔记 + provenance 隔离 📄 | `MEMORY.md`/`USER.md` + FTS5 会话检索 + Honcho 用户建模 📄 | 每 agent 组独立 | 无 |
| Skill 自我改进 | Learning 反思 📄 | Skill Workshop（带历史与撤销）📄 | **最强**：自动建 skill、使用中修补、curator 归档 📄 | 无 | 无 |
| 与 Nous skill 兼容 | 需搬到 `~/.claude/skills` | ✅ 原样识别 `.agents/skills`（Ready）🧪 | ✅ `hermes skills trust` 后识别为 project skill 🧪 | 需复制进容器挂载 | 不适用 |

## 一句话结论

- **LifeOS**：理念最接近（TELOS ≈ Nous 的 `context/`），但它是一个庞大、强主张的 Claude Code
  发行版，PR 不直接合并、日历走 Google；作为「思想来源」价值高，作为底座成本高。
- **OpenClaw**：能力面最全（Codex harness、iOS App、渠道、自动化、按参数审批、插件 SDK），
  是**最有潜力的平台型候选**，已进入[试点](../evaluation/openclaw-pilot-plan.md)；代价是体量、攻击面与资源占用（空闲 Gateway 约 0.8–1 GB 内存 🧪）。注意：Codex 运行时下 exec 的按参数审批不适用，敏感写入应做成带 `requireApproval` 的插件工具。
  维护者明确把日历集成推给 ClawHub/插件，并邀请「带白名单和授权设计的提案」— 与 Nous 的强项正好互补。
- **Hermes Agent**：学习闭环最强，Codex runtime 可用；但审批模型无法表达「某条命令必须问我」，
  无原生 iOS App，Issue/PR 积压巨大，上游贡献的边际影响低。
- **NanoClaw**：容器隔离理念好、支持微信；但「自己 fork 改代码」的定制模式与「避免长期 Fork」冲突，
  且容器内拿不到宿主 EventKit。
- **Gesher**：工具层最强的 Apple 集成，但依赖私有框架、单人维护、GPL，且写入面过宽（可发邀请、删日历），
  不宜作为写入通道；可作为只读参考或灵感。
- **Codex 本身（基线）**：Nous 当前已在用；skills + rules（按参数 prompt）+ 定时任务 + 手机远程审批
  已覆盖大部分 harness 需求（见 [agent-runtime.md](agent-runtime.md)、[mobile-and-automation.md](mobile-and-automation.md)）。

## 共同缺口（全生态）

1. **安全的 Apple Calendar 写入**：没有任何成熟项目提供「日历白名单 + 只改自己创建的事件 + 预览确认 +
   回读验证」。社区 CLI（apple-calendar-cli 9★、calmly 1★、openclaw-apple-calendar 5★、accli）都是全权限 CRUD。🗣️📄
2. **TCC 权限归属**：OpenClaw（#67187）、Hermes（#123118）、LifeOS（RelayHost.swift）都踩过同一个坑，
   LifeOS 的解法与 Nous helper 相同（独立 `.app` 身份 + `open` 启动）。💻🗣️
3. **设备节点的修改/删除契约**：OpenClaw 的 Android `calendar.update/delete`（#191004）与 iOS
   `reminders.update/complete/delete`（#118597）均以「需要产品决策」关闭，维护者表示欢迎带授权设计的提案。🗣️

## 来源

- 仓库：https://github.com/danielmiessler/LifeOS （b0f3e24）· https://github.com/openclaw/openclaw （98962d0a2）·
  https://github.com/NousResearch/hermes-agent （5feb54af）· https://github.com/nanocoai/nanoclaw （eab5159）·
  https://github.com/EphraimElgrabli/gesher （7eed2c4）— 括号内为调研时 HEAD。
- ClawHub 日历相关：https://clawhub.ai/gopaljigaur/accli-plus ·
  https://github.com/androidStern-personal/openclaw-apple-calendar · https://github.com/sichengchen/apple-calendar-cli ·
  https://github.com/halbotley/calmly · https://github.com/steipete/remindctl
- 安全公告数：`gh api repos/<repo>/security-advisories?state=published`（2026-12-14）。
