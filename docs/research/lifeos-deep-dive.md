# LifeOS 深度调研

- 仓库：https://github.com/danielmiessler/LifeOS （原 Personal AI Infrastructure）
- 版本：v10.0.311.1（2026-12-13）· HEAD b0f3e24 · MIT · 20.9k★
- 调研日期：2026-12-14 · 方式：源码 + 仓库内文档 + Issues/PRs；**未执行安装**（原因见文末）

## 1. 它是什么

LifeOS 自称「intent engineering platform」：在 Claude Code 之上加一层「你是谁、要什么」的意图，
并把每个任务对照这个意图做验证。分发形式是**一个自包含 skill 目录** `LifeOS/`，安装时铺进
`~/.claude/`，用户数据放在 `~/.config/LIFEOS/USER`（软链进 `~/.claude/LIFEOS/USER`）。💻

核心组件（README · `install/LIFEOS/DOCUMENTATION/`）：

| 组件 | 作用 | 与 Nous 对应 |
|---|---|---|
| CONSTITUTION.md + The Algorithm | 系统提示词；把模糊请求转为可验证的 ISA（Ideal State Artifact） | AGENTS.md + skill 的「预览→确认→验证」 |
| TELOS | 使命、目标、信念、挑战等结构化文件 | `context/goals.md`、`profile.md` |
| Cortex | 记忆：KNOWLEDGE / WORK / LEARNING | 无（Nous 依赖 Codex 会话 + context 文件） |
| Hooks（55 个 `*.hook.ts`） | 生命周期确定性拦截 | `.claude/settings.json` 的 deny + Codex rules |
| Pulse | launchd 守护进程（端口 31337）：cron、语音、仪表盘、Today 页 | 无 |
| Tex / Relay | 通过 iMessage 与 DA 对话 | 无（计划用 Codex 手机远程） |
| Assay | 统一 eval 系统 | `tests/` + `evaluations/` |
| Workflows | 带 JSON Schema 契约的类型化流程图 | 无 |

## 2. 关键能力逐项

| 能力 | 结论 | 依据 |
|---|---|---|
| Agent Runtime | 不自带 runtime；Claude Code 是「最完整路径」，其他 harness 只拿到 skill+数据+Pulse | 📄 README FAQ |
| Codex 兼容 | 🔧 **Codex Front Door**：`bun LIFEOS/CODEX/Mount.ts` 把 `$CODEX_HOME` 变成 LifeOS 镜像（生成 AGENTS.md、symlink skills、写 hooks.json、改 config.toml 的托管行）。plugin 级的子代理安全简报、git 沙箱、Bash 改写**不随行**。 | 💻 `DOCUMENTATION/Codex/CodexFrontDoor.md` |
| Codex 已知问题 | 多个 open bug：`--help` 触发全量同步、配置表破坏 resync（#3228）、Windows 不可用（#3247）、单词 deny 规则误伤（#3322） | 🗣️ |
| Personal Context | ✅ TELOS + Preferences + 身份文件，`/interview` 引导填写 | 📄 |
| 长期记忆 | ✅ Cortex；文本会话还有 nightly fold、one-pager | 📄 TexSystem.md |
| Skills | ✅ 22 个 Core + 共 96 个；`lifeos add <skill>` | 📄 |
| MCP / Tools | ⚙️ 依赖 Claude Code 自身 MCP；TOOLS/ 下大量 Bun CLI | 💻 |
| 主动执行 / 调度 | ✅ Pulse cron（5 字段、错过补跑、熔断）；Vigil 统一事件日志 | 📄 PulseSystem.md |
| 移动端 | ⚙️ Tex：iMessage，号码来自 **Linq**（第三方托管 iMessage API）+ 你自己的 Cloudflare Worker；可选 Twilio 电话 | 📄 TexSystem.md |
| Apple 生态 | ⚠️ RelayHost.app 申请 Contacts/Calendars/Reminders/Photos 的 TCC 授权（与 Nous helper 同样的 `.app` + `open` 方案）；但**日历数据源是 Google Calendar API**，calendar skill 是私有的（`PRIVATE_SKILL_NAMES.calendar` → `Tools/gcal.ts`），公共发行版不含 | 💻 `RELAY/host/RelayHost.swift`、`PULSE/modules/today.ts:1512` |
| 数据所有权 | ✅ 本地文件；USER/ 与系统代码结构分离；卸载时移到 `~/.lifeos-uninstalled-*` | 📄 |
| 权限管理 | ✅ Claude Code 原生 deny/ask + 新安装默认开启 Bash 沙箱 + 文本会话 TextingGuard hook；「auto mode」需用户同意 | 📄 README、SECURITY.md |
| Evaluation | ✅ Assay（所有 eval/judge 走一处）；「修复需记录证明，检查需先在已知坏例上失败一次」 | 📄 |
| 自我改进 | ✅ 每次运行反思、写入 LEARNING | 📄 |
| 安装/升级/维护 | ⚠️ 一键安装但改动面大：`~/.claude/settings.json`（hooks、deny/ask、sandbox）、launchd 服务、字体、shell alias、bun；滚动发布，只支持最新版 | 📄 README「What the installer does」 |

## 3. 项目健康与治理

- 节奏：两天内两个大版本（10.0.215.1 → 10.0.311.1），版本号随每次变更自动递增（Ledger）。
- **贡献方式**：公开仓库由私有源生成，「community PRs are ported into source with credit rather than
  merged directly」。最近 200 个关闭 PR 中仅 49 个 merged。🗣️ → 上游贡献可行但不可控。
- Open issues 60；最近的 issue 多为 Linux / Codex front door 适配。
- 安全公告 14 条（已发布）。

## 4. 对 Nous 的意义

**可借鉴**
- TELOS / Preferences 「两份 doctrine」的结构 → Nous `context/` 可对齐（goals = TELOS 精简版）。
- 「检查必须先在已知坏例上失败一次」→ Nous 测试原则（守卫测试已部分做到）。
- Pulse 的 sentinel 规则：「没东西可说」和「失败」必须区分 → 未来定时晨间草稿要遵守。
- RelayHost 再次证实：给后台进程一个 `.app` 身份是 macOS TCC 的正确解法（Nous ADR 0002）。

**不适合作为底座**
- 体量（`install/` 约 62.6 万行 TS）与强主张（Algorithm、ISA、Euphoric Surprise）远超 Nous 需求。
- 主路径是 Claude Code；Codex 路径需要改写全局 `$CODEX_HOME`，且有未关闭的同步 bug。
- 日历能力不覆盖 Apple Calendar；iMessage 通道依赖第三方托管服务（Linq）。

## 5. 为何未安装

安装会写入 `~/.claude/settings.json`、启动 launchd 服务（Pulse、菜单栏）、安装 bun；Codex Front Door 会
改写 `~/.codex`。按要求，这些修改全局配置的操作需先经你确认。若想实测，建议用一台独立 macOS 用户账户或虚拟机。
