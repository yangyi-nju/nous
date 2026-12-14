# 0007 — 长期上下文：OpenClaw 负责记忆机制，Nous 负责所有权

- **状态：** 已采纳（2026-12-14），实施中
- **依赖：** [0006](0006-adopt-vs-build.md)。OpenClaw 底座的技术可行性已由试点第 0 阶段验证，
  长期运行指标仍按[试点方案](../evaluation/openclaw-pilot-plan.md)第 6 节继续观察。
  因此恢复功能开发，但以下一阶段的开发本身作为试点内容
- **输入：** OpenClaw 2026.12.10 文档：`concepts/memory*.md`、`user-model.md`、`dreaming.md`、
  `memory-provenance.md`、`plugins/codex-harness-reference/workspace-bootstrap-files.md`

## 问题

用户认为最重要的能力是「让 AI 记住我」：拥有长期上下文，并持续维护。日程、健身、英语等领域只是载体。
要回答的问题是：长期上下文由谁来实现，由谁拥有，以及怎么保证它可信。

## 事实

- OpenClaw 自带分层记忆：
  - `USER.md`：画像和偏好，写成指令。每轮注入，上限 4000 字符；
  - `MEMORY.md`：长期事实和决定；
  - `memory/YYYY-MM-DD.md`：每日记录，按需检索。
- 每晚由 dreaming 把被反复用到的内容提升进 `MEMORY.md`。门槛由代码规则决定；
  每次改写都保留原版本，并在 `DREAMS.md` 写变更摘要。
- 来源追踪：来自网络或外部的内容（`untrusted`）结构上不能被提升，`USER.md` 和 `MEMORY.md`
  被这类内容写过之后会被隔离。
- `sharedUserDir` 可以让 agent 从工作区外的目录加载 `USER.md`。agent 的文件工具碰不到这个目录。
- Codex 运行时下，`USER.md` 作为 developer instructions 注入；`MEMORY.md` **不会**直接注入，
  需要模型调用 `memory_search` 或 `memory_get`。
- 2026-12-14 的现状：试点工作区没有 `MEMORY.md`，也没有任何每日记录；`USER.md` 只是一行指向
  `context/` 的说明，而 `context/` 还没有内容。

## 决定

不自研记忆系统。分工如下：

| 层 | 内容 | 写入方 | 把关 |
|---|---|---|---|
| 画像 `USER.md` | 你是谁、偏好、长期目标、当前项目 | agent 只能**提出**修改 | 代码层强制：通过 `sharedUserDir` 放在 Nous 私有的 `context/`；修改走插件工具 `nous_profile_propose` / `nous_profile_apply`，后者使用 `requireApproval` |
| 长期记忆 `MEMORY.md` | 事实、决定、经验 | OpenClaw dreaming | 不逐条审批；每周复盘时审 `DREAMS.md`，可以否决或回滚 |
| 每日记录 `memory/` | 对话观察、晚间复盘 | agent | 不需要审批 |

- `context/` 是画像的唯一来源，Codex 回退时也读它，不双写。
- 开启跨对话回忆：`agents.entries.main.memory.search.rememberAcrossConversations = true`。
- 用户在 Claude Code 和 Codex 中的记忆可以导入，导入后放在 `memory/imports/` 下，只能被检索，
  不会进入 `MEMORY.md`。
- 备份只在本地，**不推远程仓库**。

## 验证（边开发边验证）

1. Codex 运行时下模型会不会主动调用 `memory_search`：待观察（需要先有记忆）。
   已开启 Active Memory 插件（`plugins.entries.active-memory.enabled`）。它在回复前主动做检索，可以降低对模型自觉调用的依赖。
   另外，`rememberAcrossConversations` 必须配合这个插件才会生效（`openclaw doctor` 提示）。
2. ✅ 2026-12-14：`agents.entries.main.sharedUserDir = ~/dev/nous/context` 可用。
   在 Codex 运行时下，agent 不调用任何工具，就能答出画像里的学校、去向和句式禁忌。
   doctor 没有报 Bootstrap size 或 Memory provenance 问题。
3. dreaming 按 `0 3 * * *` 运行，用的是网关所在主机的时区（纽约），即北京时间 16:00。
   提升效果待第一次运行后看 `DREAMS.md`。

**发现：** `tools.exec.mode: auto` 下，Codex 的沙箱是 `workspace-write`，写工作区之外需要提权，
而提权由模型审查员（`auto_review`）批准。所以画像的「只能提议」必须靠插件拦截 shell 来硬性保证（实施第 3 步）。

## 实施顺序

1. ✅ 接入画像：`context/USER.md`（精简指令版，约 1.1K 字符），由用户 2026-12-14 批准写入。
2. 建档访谈：补齐作息等空白项。
3. ✅ 2026-12-14：插件拦截，加上画像工具 `nous_profile_read` / `nous_profile_propose` / `nous_profile_apply`。
   实测结果：
   - Codex 原生 shell 执行 `ls ~/dev/nous/context` 被 PreToolUse 拦截；
   - propose 返回的 diff 由插件计算；
   - 命令行无人审批时，apply 失败关闭（`Plugin approval unavailable`），文件未改动。
4. 晚间复盘写入每日记录。
5. 记忆评测：准备 10～20 个关于用户的问题，每周测一次；再加上「重复纠正次数」这个指标。

## 后果

- Nous 新增的代码只有画像工具和几项配置。记忆的捕获、检索和整理都依赖 OpenClaw。
- 如果换掉 OpenClaw：`context/`（画像）和 `memory/`（Markdown）可以直接带走；dreaming 的整理能力需要在新平台上重新找对应方案。
