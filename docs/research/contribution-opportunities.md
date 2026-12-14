# 开源贡献机会分析

日期：2026-12-14。**以下均未提交**——向外部仓库提 Issue/PR、发布 ClawHub 包都需你逐项确认，
且提交内容不得包含 `context/`、`data/` 或真实日历数据。

评估维度：通用价值 · 能否靠扩展机制解决 · 已有 Issue/PR · 维护者接受度 · 契合架构 · 可测试性 · 维护成本。

## 机会清单（按「价值 ÷ 成本」排序）

### 1. 发布「带守卫的 Apple Calendar 工具」作为 ClawHub skill / OpenClaw 插件 —— Extend（推荐首选）

- **通用价值：高。** 生态中所有 Apple Calendar skill/插件都是无守卫 CRUD（apple-calendar-cli 9★、
  calmly 1★、openclaw-apple-calendar 5★、accli、mac-calendar 等）🗣️；TCC 不稳定是反复出现的问题（#67187、#123118）。
- **扩展机制：完全可行。** OpenClaw 明确把日历集成放在 ClawHub/插件（#63142 维护者回复）；Hermes 建议小众 skill 进 Skills Hub。
- **差异化：** 日历白名单 · `nous://` 所有权标记（只改自己创建的事件）· 预览哈希确认 · 回读验证 · 命名习惯学习 · `.app` TCC 身份。
- **前置工作：** Developer ID 签名或稳定的自签名身份（否则每次重建都要重新授权）、去掉 Nous 专有命名、
  英文 README、Homebrew tap 或预编译包；skill 的 metadata 补 `openclaw.requires.bins` / `os: darwin`。
- **维护成本：中**（macOS 大版本升级时 EventKit API 变化；目前代码量约 2k 行）。
- **职业价值：高**（独立可展示作品，跨 agent 可用）。

### 2. OpenClaw：节点「日历/提醒事项修改契约」提案 —— Contribute（Issue 先行）

- **已有上下文：** #191004（Android calendar.update/delete，not planned）、#118597（iOS reminders 修改，not planned）、
  #163274（calendar.events 字段，open）。steipete 在 #118597 写道欢迎
  「a focused proposal or PR with the allowlist and authorization design」。🗣️
- **贡献内容：** 一份设计提案（不急于写代码），把 Nous 已验证的授权模型泛化到节点命令：
  只允许修改「由 OpenClaw 创建并带标记」的事件（EventKit `url` 或 `notes` 标记）；每日历 allowlist；
  `calendar.update`/`calendar.delete` 归入 `DEFAULT_DANGEROUS_NODE_COMMANDS`，需 `gateway.nodes.commands.allow`；
  预览 → 确认的两段式；回读验证。附 Nous 的测试矩阵作为证据。
- **契合度：高**（与 `node-command-policy.ts` 现有危险命令机制一致）。
- **接受概率：中低**（多次以「需产品决策」关闭；可能长期 stale）。**维护成本：** 若被接受，iOS Swift + 测试由我们写，需跟进评审。
- **建议：** 先完成机会 1 积累真实使用数据，再提提案（有实证更容易推动）。

### 3. OpenClaw：macOS 节点 `calendar.events` 策略与实现不一致 —— Contribute（Bug/Docs）

- `src/gateway/node-command-policy.ts` 与 `docs/nodes/command-policy.md` 都列出 macOS 支持
  `calendar.events`、`reminders.list`，但 `apps/macos/Sources` 中未找到对应处理器 💻。
- **❓ 需先在真实 Mac 节点上复现**（可能由其他路径实现）。若属实：提 docs bug 或小修 PR，成本低。

### 4. OpenClaw：为 Personal Agent Benchmark Pack 增加日历规划场景 —— Contribute（评测）

- 现有 10 个场景无日历规划/冲突重排 📄。可贡献「fake calendar：读取 → 规划 → 预览 → 拒绝/确认 → 验证」场景。
- 价值中；需要源码 checkout + pnpm 构建（仓库 1.1 GB）；维护者对 test-only PR 态度谨慎（CONTRIBUTING：已知失败的
  test-only PR 会被关闭，但新场景不在此列）→ 先开 Issue 询问。

### 5. Hermes：macOS TCC 身份 —— Contribute（经验分享）

- #123118（LaunchAgent 在隐私设置里显示为 `osascript`，open）、#134775（误报隐私提示）。Nous 的
  「独立 `.app` + `open -n -W -g`」方案与 LifeOS RelayHost 一致，可在 Issue 中分享实证。
- 成本低；但 Hermes 有 2 万+ open issues，影响力有限。

### 6. Gesher / remindctl —— 暂不贡献

- Gesher 走私有框架，写入面过宽，单人维护、GPL；remindctl 已足够成熟。仅作为参考。

## 不建议的贡献

- 向 OpenClaw / Hermes 核心提交新的 Apple Calendar skill：两者都明确拒绝小众集成进核心。
- 向 LifeOS 提 PR：公开仓库由私有源生成，PR 被「移植」而非合并，且日历走 Google。
- 维护任何候选项目的长期 Fork。

## 建议顺序

1（Extend，自主可控）→ 3（低成本 bug，先实机复现）→ 2（有实证后提设计提案）→ 4、5（视时间）。
