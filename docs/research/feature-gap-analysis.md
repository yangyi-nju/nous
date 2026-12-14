# Nous 能力映射与需求差距分析

日期：2026-12-14。图例与证据标记同 [personal-agent-survey.md](personal-agent-survey.md)。
基线 = **Codex（ChatGPT 桌面 App / CLI）+ Nous 仓库**，即今天已经在用的组合。

## 1. Nous 现状盘点（为映射而列）

| 组件 | 规模 | 状态 |
|---|---|---|
| `daily-planning` skill + 2 个 reference | 238 行 Markdown | Codex 端到端验证（fake 日历）✅ |
| Python CLI `bin/nous` / `nous/` | 约 1,540 行（stdlib） | 47 个单测通过 ✅（2026-12-14 复跑） |
| Swift EventKit helper（`.app`，TCC 身份） | 412 行 | 真实日历写入/拒绝已验证 ✅ |
| 写入策略：日历白名单（policy 文件）+ `nous://` 标记 + 预览哈希 + 过期预览拒绝 + 回读验证 + 外部修改检测 | 跨 Python/Swift 双层 | ✅ |
| `cal history`（命名习惯学习） | — | ✅ |
| Codex rules / Claude Code settings | 2 个文件 | Codex 规则已 execpolicy 验证；项目信任后生效 ❓ |
| `context/`（profile/goals/preferences/routines/constraints） | 模板 | 大部分「待确认」 |
| 评测：`evaluations/daily-planning`（S1–S11）+ 集成测试 | — | 部分人工记录 |

## 2. 逐项迁移判断（第二阶段问题）

| 问题 | 结论 | 依据 |
|---|---|---|
| Daily Planning Skill 能否直接迁移？ | **能**。OpenClaw 原样识别 `.agents/skills`（Ready）；Hermes 在 `skills trust` 后识别为 project skill；LifeOS/Claude Code 通过已有的 `.claude/skills` 软链。skill 内的 `bin/nous …` 命令与路径无需改动（前提：agent 在 macOS 宿主上、工作目录为 Nous 仓库）。 | 🧪 |
| Python Calendar CLI 能否复用？ | **能，且应保留**。它是 harness 无关的确定性工具（JSON 输入输出、退出码），任何能跑 shell 的 agent 都能调用。生态中没有提供同等写入守卫的替代品。 | 💻🗣️ |
| Swift EventKit Helper 能否作为通用工具？ | **能**。它已是独立 `.app` + JSON 协议；可原样作为 OpenClaw/Hermes 的宿主工具。若要发布：需 Developer ID 签名（避免重建后重新授权）、可选 MCP 外壳。注意 OpenClaw 的 Gateway 需跑在 macOS 宿主（非容器）才可用。 | 💻 |
| 日历白名单与审批能否保留？ | **白名单 + 所有权标记：完全保留**（在工具层，与 harness 无关）。**人工审批**取决于 harness：Codex rules `prompt` ✅；OpenClaw 插件工具 `requireApproval` 🧩📄（Codex 运行时下 exec `argPattern` 不适用）；Claude Code settings `ask` ✅；Hermes 无法对普通命令强制询问 → 需插件 hook 🔧。 | 📄 |
| Personal Context 能否迁移？ | **能**。均为 Markdown。映射：`profile/preferences` → OpenClaw `USER.md` / Hermes `USER.md` / LifeOS `PRINCIPAL` + Preferences；`goals` → LifeOS TELOS。建议**保留 `context/` 为唯一真源**，在目标平台用一行引用或软链，避免双写。 | 📄 |
| 测试与 Evaluation 能否继续使用？ | 单测/守卫测试/集成测试与 harness 无关，**全部继续有效**。`evaluations/daily-planning` 的场景可复用为跨平台评测输入（见 [评测文档](../evaluation/personal-agent-evaluation.md)）。OpenClaw 的 Personal Agent Benchmark Pack 可借鉴其「mock 模型 + 假数据」的隐私模型。 | 💻 |
| 哪些代码已没必要维护？ | 见下表。 | — |

### 停止投入 / 不再自研的部分

| 原计划（roadmap） | 处理 |
|---|---|
| Phase 3 移动端入口 | 不自研：Codex 手机远程（首选）或 OpenClaw iOS App |
| 定时晨间草稿 / 晚间复盘调度 | 不自研调度器：Codex 定时任务，或 OpenClaw automations / Hermes cron |
| 长期记忆 / 偏好沉淀机制 | 不自研：用 harness 自带记忆（Codex memories / OpenClaw MEMORY.md / Hermes curator），Nous 只维护 `context/` |
| Apple Reminders 集成（Phase 2） | 不扩展 helper：直接用 `remindctl`（OpenClaw/Hermes 内置 skill 已用它，437★，steipete 维护）|
| 「MCP adapter over bin/nous」 | 暂缓：所有候选都能直接跑 CLI；仅当需要非 shell 客户端（如 Claude Desktop、手机端）时再做 |
| 自写评测 runner | 不做：保留 unittest + 场景文档，跨平台评测借用各 harness 的 eval 机制 |

保留并继续维护：`bin/nous` + helper（日历工具）、`daily-planning` skill、`context/`、写入策略与测试。

## 3. 需求 × 候选 差距矩阵

| 需求 | Codex+Nous（基线） | OpenClaw | Hermes | LifeOS |
|---|---|---|---|---|
| 读取 Apple Calendar | ✅ Nous 工具 🧪 | 🧩 Nous 工具；或 iOS 节点 `calendar.events` 📄 | 🧩 Nous 工具 | 🧩 Nous 工具（自带的是 Google）|
| 安全写入 Apple Calendar | ✅ Nous 工具 🧪 | 🧩 Nous 工具（iOS 节点只能 add、无守卫）| 🧩 Nous 工具 | 🧩 Nous 工具 |
| 写前人工确认 | ✅ rules prompt 📄（项目信任后 ❓）| 🧩 插件 `requireApproval` 📄 ❓ | 🔧 需 hook | ✅ Claude Code ask |
| 动态重排 / 冲突处理 | ✅ Nous planner 🧪 | 🧩 同 | 🧩 同 | 🧩 同 |
| 跨会话偏好 | ⚙️ `context/` + Codex memories ❓ | ✅ USER.md/MEMORY.md 📄 | ✅ 记忆 + Honcho 📄 | ✅ Cortex 📄 |
| 自定义 Skills/Tools | ✅ 🧪 | ✅ 🧪 | ✅ 🧪 | ✅ 📄 |
| 复用 Codex Runtime | ✅（就是 Codex） | ✅ 官方插件 📄 ❓ | ✅ opt-in 📄 ❓（改 `~/.codex`）| 🔧 Front Door（改 `~/.codex`）|
| 移动端交互 | ⚙️ ChatGPT App 远程 Mac 📄 ❓ | ✅ iOS App + 渠道 📄 ❓ | ⚙️ Telegram 等 📄 | ⚙️ iMessage via Linq 📄 |
| 定时生成计划 | ⚙️ Codex 定时任务 📄 ❓ | ✅ 🧪（创建）| ✅ 🧪（创建）| ✅ Pulse 📄 |
| 根据反馈完善 context | ⚙️ skill 指令 + 人工审 diff | 🧩 记忆 + Workshop 📄 | ✅ 自动 📄 | ✅ Learning 📄 |
| 沉淀与改进 Skills | ⚙️ 人工 | 🧩 Skill Workshop 📄 | ✅ curator 📄 | ✅ 📄 |
| 权限与隐私 | ✅ 工具层守卫 + Codex 沙箱 | ⚠️ 强配置但攻击面大（723 公告）| ⚠️ smart 审批靠模型 | ✅ Claude Code 沙箱 + hooks |
| 备份与迁移 | ⚙️ git（`context/`/`data/` 未备份）| ✅ `backup create` 🧪 | ✅ `backup` 🧪 | ✅ 卸载可逆 📄 |
| 安装/升级/维护成本 | **低**（stdlib + 412 行 Swift）| **高**（725 MB、常驻 ~0.8–1 GB、每日发布）🧪 | **高**（2.4 GB、自研 PM）🧪 | **高**（改 `~/.claude`、launchd、bun）📄 |

## 4. 结论（2026-12-14 修订：按完整 AI-Native Life 评估）

1. 完整的 AI-Native Life 需要的通用基础设施（常驻、调度、移动端、记忆、skill 进化、审批、评测）
   已被成熟项目覆盖，Nous 不应自研；其中 **OpenClaw 覆盖最广**，作为底座候选进入[试点](../evaluation/openclaw-pilot-plan.md)。
2. Nous 收敛为个人层：`context/` · 各领域 skills · 专用工具（目前只有日历，以 OpenClaw 插件形式接入）· 评测记录。
3. 关键未验证项（由试点回答）：Codex 运行时下插件审批是否生效；手机端完成率；定时任务送达；
   记忆与反馈是否让第二周更省事；每周维护成本。
4. 上文「停止投入」表中的「Codex 定时任务 / Codex 手机远程」改为「底座（OpenClaw）的对应能力；Codex 作为回退」。
