# 0006 — 技术路线：Adopt, Extend, Contribute or Build

- **状态：** 提议（2026-12-14，修订 1），等 [OpenClaw 试点](../evaluation/openclaw-pilot-plan.md) 结果确认；
  确认前暂停 Nous 新业务功能
- **输入：** [personal-agent-survey](../research/personal-agent-survey.md) ·
  [LifeOS](../research/lifeos-deep-dive.md) · [OpenClaw](../research/openclaw-deep-dive.md) ·
  [Hermes](../research/hermes-deep-dive.md) · [差距分析](../research/feature-gap-analysis.md) ·
  [贡献机会](../research/contribution-opportunities.md) · [评测](../evaluation/personal-agent-evaluation.md)
- **取代：** [0001](0001-reuse-codex-as-runtime.md)（Nous 不再以 Codex 为唯一运行时）
- **修订说明：** 初稿把 Apple 日历当作主线，因此推荐「Codex 为主，OpenClaw 视情况再加」。
  你指出日历只是 AI-Native Life 的一小部分，于是按完整目标重新评估，结论改为「OpenClaw 作为底座候选」。

## 问题

目标是一个成熟的 AI-Native Life 项目，覆盖日程、复盘、健身饮食、英语学习、内容创作、财务分析、知识与职业，而不只是日程。
那么，是在成熟项目上开发，还是自己开发 Nous、只借鉴成熟项目的做法？

## 第一性原理拆解

一个成熟的 AI-Native Life 需要两类东西：

**A. 通用基础设施（与「你是谁」无关）**
- agent loop 与模型接入
- 常驻运行与主动执行（定时、事件触发）
- 手机和消息入口
- 长期记忆
- skill 的沉淀与自我改进
- 多 agent 协作
- 权限审批、沙箱、防注入
- 备份迁移、评测、多模型与故障切换

**B. 个人层（只有你能提供）**
- 个人上下文：目标、偏好、习惯、约束
- 各领域的 skill 与验收标准
- 生态中缺失的专用工具（例如带写入防护的 Apple 日历）
- 你自己的评测：它是否真的省时间

调研事实：
- **A 的规模远超个人能力。** OpenClaw 有基金会全职团队、约 456 万行代码，仍累计 723 条安全公告；
  Hermes 每月合并 3,000 多个 PR。一个人自研 A，要么停在「能用但不成熟」，要么时间全花在基础设施上。
- **A 已经被成熟项目覆盖。** 而且它们都支持扩展机制（skills / 插件 / MCP / 配置），
  B 可以挂上去而不用 fork；Nous 的 skill 已实测可直接被 OpenClaw 和 Hermes 加载。
- **B 是 Nous 的全部价值。** 其中日历工具是唯一需要写代码的部分，其余是内容。

## 方案对比

评分 1–5，5 最好。成本类维度按「成本越低分越高」计分。

| 维度 | A 直接用，停掉 Nous | **B 成熟底座 + Nous 作为个人层** | C B + 向上游贡献 | D 自研 Nous，借鉴成熟项目 | E 完全自研 |
|---|---|---|---|---|---|
| 需求满足（完整 AI-Native Life） | 3 | **4** | 4–5 | 2（基础设施长期不成熟） | 2 |
| 开发成本 | 5 | **4** | 3 | 1 | 1 |
| 长期维护 | 4 | **4** | 3 | 1 | 1 |
| 实际使用体验 | 3（没有个人层） | **4** | 4 | 2 | 2 |
| 技术成熟度 | 4 | **4** | 4 | 2 | 1 |
| 隐私与安全 | 2（全靠平台和第三方 skill） | **3–4**（平台攻击面大，关键写入有自己的守卫） | 4 | 3（自己写的安全层未经实战） | 3 |
| 数据所有权 | 3 | **5**（个人层是纯文件、可迁移） | 5 | 5 | 5 |
| 可扩展性 | 4 | **5** | 5 | 2 | 2 |
| 社区生态 | 5 | **5** | 5 | 1 | 1 |
| 职业与技术成长 | 2 | 4 | **5** | 4（造轮子能学到东西，但产出难以成熟） | 3 |

## 决策（推荐，待试点确认）

**B 为架构，C 为推进方式：在成熟底座上，以扩展机制构建 Nous 个人层；对通用缺口向上游贡献。**

1. **底座：OpenClaw（首选候选）**。理由是它对完整目标的覆盖最广：
   - 官方 iOS App 和 Apple Watch，外加 20 多个渠道（含飞书）
   - iPhone 节点：日历、提醒、定位、HealthKit
   - 定时任务与事件触发
   - Markdown 记忆，带来源隔离
   - Skill Workshop
   - 官方 Codex 插件，可用 ChatGPT 订阅
   - 插件 SDK 支持调用前审批
   - 基金会治理

   **前提：** 通过 [2 周试点](../evaluation/openclaw-pilot-plan.md) 的决策门（0 次未经批准的写入、手机端完成率 ≥ 80% 等）。
2. **Nous 重新定位为个人层**，用扩展机制挂在底座上：
   - `context/`：唯一真源；底座的 `USER.md` 只引用它
   - 各领域 skills（SKILL.md 通用格式）
   - 专用工具：日历 CLI 和 helper，外面包一层 OpenClaw 插件，写入前强制审批
   - 权限与安全配置
   - 评测与使用记录
3. **不 fork 底座**。固定版本、手动升级；个人层只用通用格式（SKILL.md、Markdown、CLI/MCP），确保随时能换底座。
4. **借鉴而不采用**：
   - LifeOS：TELOS 式的目标结构；「先定义完成标准，再用证据验证」
   - Hermes：curator 式的 skill 生命周期（active → stale → archived，dry-run）
5. **Contribute**（都要先经你确认）：
   - 把日历工具发布为 ClawHub 插件
   - 试点产生实证后，向 OpenClaw 提「节点日历修改契约」设计提案
   - 实机复现 macOS 节点 `calendar.events` 的问题后报 bug
6. **备选：**
   - 试点「部分通过」时，OpenClaw 只承担移动端和定时任务，深度工作留在 Codex。
   - 「不通过」时，回到 Codex 基线，再评估 Hermes。

## 停止 / 继续

- **停止：** 自研调度器、移动端入口、记忆机制、消息渠道、通用 MCP 层、评测 runner；
  Apple 提醒事项改用 `remindctl`，不再扩展 helper。
- **继续：**
  - 个人上下文的内容质量
  - 各领域 skill（按路线图逐个，且都在底座上做）
  - 日历工具的可靠性：签名，以及验证 iCloud 同步后标记是否保留
  - 单测与守卫测试

## 风险与回退

- **OpenClaw 攻击面大、发版频繁。** 固定版本，只在局域网或 tailnet 内访问，不装第三方 skill，敏感写入走插件审批加工具层守卫。
- **Codex 运行时下插件审批能否生效还没验证。** 试点第 0 阶段的冒烟测试专门验证这一点，不生效就停止写入功能。
- **底座失败的回退成本低。** 个人层是纯文件加 CLI，可以迁到 Codex 基线或 Hermes。
- **上游提供更好的能力时直接替换**（例如带守卫的官方日历能力）：Nous 删除对应工具。
