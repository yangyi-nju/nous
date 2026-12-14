# OpenClaw 试点方案

- **状态：** 草案（2026-12-14），等你确认；标 👤 的步骤由你本人操作，标 ⛔ 的步骤要先得到你的明确同意
- **目的：** 用 2 周真实使用，判断 OpenClaw 能不能作为 Nous 的底座（[决策 0006](../decisions/0006-adopt-vs-build.md)）
- **依据：** [OpenClaw 深度调研](../research/openclaw-deep-dive.md)、[评测套件](personal-agent-evaluation.md)；
  文中配置项都出自 OpenClaw 仓库 `docs/`（版本 2026.12.10），**还没在你的 Mac 上实测**

## 1. 试点要回答的问题

| # | 问题 | 为什么重要 |
|---|---|---|
| Q1 | 用 ChatGPT 订阅、跑 Codex 运行时，日常对话和规划的质量与 Codex App 相当吗？ | 复用 Codex，不另外付费 |
| Q2 | 在 iPhone App 里能顺畅完成「说需求 → 看预览 → 批准 → 写入」吗？ | 移动端是这次换底座的主要理由 |
| Q3 | 定时任务（晨间计划草稿、晚间复盘）能可靠地按北京时间触发、送达手机吗？ | 主动执行 |
| Q4 | 写日历前一定经过人工批准吗？有没有绕过的情况？ | 安全底线 |
| Q5 | 跨会话记忆和反馈学习，能不能让第二周明显比第一周省事？ | 「越用越省力」 |
| Q6 | 每周维护时间（升级、故障、配置）在 30 分钟以内吗？常驻资源能接受吗？ | 长期成本 |
| Q7 | 你的个人层（`context/`、skills、工具）能不能做到不 fork、随时可以迁走？ | 防止被锁死 |

## 2. 范围：不只是日历

试点覆盖的是**一天的完整闭环**，日历只是其中一环：

| 领域 | 试点内容 | 用到的能力 |
|---|---|---|
| 日程 | 今日计划、临时插入任务后重排、问剩余安排和空闲时间 | `daily-planning` skill + Nous 日历插件 |
| 晨间简报 | 每天 07:00 推送：今日日程、待办、计划草稿（**只出草稿，不写入**） | OpenClaw automations |
| 晚间复盘 | 每天 22:00 问你今天完成了什么，记录偏差，生成明日草稿 | automations + 记忆 |
| 待办 | 「提醒我…」写进 Apple 提醒事项 | 内置 `apple-reminders` skill（`remindctl`） |
| 偏好与记忆 | 你纠正一次（比如「力量训练都排 90 分钟」）之后，下次自动遵守 | `USER.md` / `MEMORY.md` |
| Skill 沉淀 | 重复出现的流程（比如周计划）由 Skill Workshop 提出新 skill，你来审 | Skill Workshop |
| 健康（可选，第 2 周） | 只读的 HealthKit 摘要（睡眠、步数），用于安排运动强度 | iOS 节点 `health.summary`（⛔ 需要单独开启） |

**不在试点范围内：** 财务、替你给别人发消息或邮件、接任何第三方渠道（Telegram/飞书等）、ClawHub 第三方 skill、电脑操控（computer use）。

## 3. 隔离与安全设计

### 3.1 安装位置（推荐方案 A）

| | A：同一个 macOS 用户，独立安装（推荐） | B：新建一个 macOS 用户 |
|---|---|---|
| 隔离程度 | 中：只隔离 OpenClaw 自己的目录，不动 `~/.codex` 和 `~/.claude` | 高 |
| 日历/提醒/iCloud | 直接用你现有的 iCloud | 需要在新用户里登录 Apple ID（等于把个人数据同步过去） |
| 成本 | 低 | 高（重新授权、两个用户来回切换） |

方案 A 的具体约束：
- OpenClaw 装进 `~/.local/openclaw-pilot`（npm `--prefix`），不用 `-g`，删除时整个目录删掉即可。
- 状态放在 `~/.openclaw`（这是新目录，试点结束后整体删除或备份）。
- Codex 插件保持默认 `homeScope: "agent"`，也就是 OpenClaw 自己管理 Codex 状态，**不读也不写你的 `~/.codex`**。
- Agent 工作区单独克隆一份：`~/nous-pilot`（从 GitHub 克隆，`context/` 由你手动复制需要的文件进去）。

### 3.2 网关与网络

- 版本固定为 `openclaw@2026.12.10`，试点期间不自动升级：`update.checkOnStart: false`（同时关闭更新遥测）。
- 第 1 周：手机通过**家里 Wi-Fi** 连接（`gateway.bind` 设为局域网，并启用 token 认证）。
  出门在外就不可用，这个限制要接受。
- 第 2 周（⛔ 另行决定）：如果需要在外面用，改成 `gateway.bind: "tailnet"`，需要注册 Tailscale（这是第三方服务）。
  **不使用** OpenClaw ID 远程访问（目前是实验功能）。
- 不接入任何聊天渠道；陌生发送方配对保持默认开启。
- **2026-12-14 情况变化**：Mac 平时接的是校园网（一个很大的共享网段），不是家里 Wi-Fi。在局域网开放网关会让同网段的所有设备都能连到 18789 端口，而且走的是明文 `ws://`，所以**不采用局域网绑定**。可选方案有两个：
  1. Tailscale Serve：网关仍只绑本机，由 Tailscale 提供 `wss://` 加密连接，手机能拿到完整权限。需要在 Mac 和 iPhone 上安装 Tailscale 并注册账号，在 Tailscale 后台开启 HTTPS 证书，还要让 Clash 放行 Tailscale 流量。注意：iOS 同时只能开一个 VPN，和手机上的代理 App 会冲突。
  2. 临时用 iPhone 个人热点：网络里只有这两台设备，可以先完成配对和审批测试，测完改回只绑本机。
  在你决定之前，网关保持只绑本机。
  **决定（2026-12-14）：采用 Tailscale Serve。**
  - 配置：`gateway.bind=loopback` + `gateway.tailscale.mode=serve`。
  - 配对码由你本人在 Terminal 里生成，因为它是短期有效的凭证，不经过我。
  - Clash 的放行规则先不加，等出了问题再按实际情况调整。
  - 已生效：Mac 在 tailnet 里的设备名是 `nous-gw`。`https://nous-gw.<tailnet>.ts.net/` 返回 200，证书由 Let's Encrypt 签发。网关所有端口仍只监听 127.0.0.1 和 ::1；Serve 由网关进程自己管理，网关退出时一起关闭。暂时没有为 Clash 改任何规则：Mac 本机能正常解析和访问这个地址；iPhone 目前经香港中继连到 Mac，还不是直连。

### 3.3 执行权限：关键发现

在 Codex 运行时下，shell 命令跑在 **Codex 自己的沙箱**（`workspace-write`）里。
`tools.exec.mode` 设成 `allowlist` 或 `deny` 时，Codex 的本地执行会被整个禁掉；
设成 `auto` 时，由 Codex Guardian 自动审查。
来源：`docs/tools/permission-modes.md` §Codex Guardian mapping。

由此得出两个结论：
1. 之前设想的「用 exec 审批的 `argPattern` 复刻 Codex 规则」，在 Codex 运行时下**不成立**。
2. 沙箱很可能会挡住 helper 用 `open` 启动 `.app`（Nous 在 Codex 里遇到过同一个问题）。

**所以日历能力改成 OpenClaw 插件工具**（见 §4.1）：
- 插件运行在网关进程里，不受 Codex 沙箱限制。
- 写入工具用插件 SDK 的 `before_tool_call → requireApproval`，强制人工审批，
  `allowedDecisions: ["allow-once", "deny"]`，不提供「总是允许」。
- 审批会推送到 iPhone App 和 Control UI。

Shell 执行用 `tools.exec.mode: "auto"`。日历写入安全不依赖它，而是由插件审批和 Nous 工具层的守卫（白名单 + 所有权标记）两道把关。

### 3.4 日历写入范围

- 第 1 周：OpenClaw 只能写 `Nous Test`。限制做在**插件层**（`plugins.entries.nous-calendar.config.allowedCalendars = ["Nous Test"]`）：预览里任何一条写操作（包括删除、换日历的来源日历）落在名单外，插件就直接拦截。Nous 的全局写入白名单不动，所以在 Codex 里用 Nous 不受影响。
- 第 2 周：如果第 1 周没出现任何未经批准的写入，把 `allowedCalendars` 改成 6 个分类日历（或删掉该项，回到全局白名单）。
- iOS 节点的 `calendar.add` / `reminders.add` 保持默认禁用。所有日历写入只经过 Nous 插件。

## 4. 需要做的少量开发（都在 Nous 仓库里，不 fork）

### 4.1 `integrations/openclaw/nous-calendar` 插件（预计 150–250 行 TS）

| 工具 | 底层调用 | 审批 |
|---|---|---|
| `nous_calendar_read` | `bin/nous time`、`cal events / free / history / calendars / policy`、`plan pull` | 不需要（只读；`pull` 只写本地计划文件） |
| `nous_plan_preview` | 保存计划 + `bin/nous plan preview` | 不需要 |
| `nous_plan_apply` | `bin/nous plan apply --confirm <hash>` | **必须审批**；审批说明里写明写入哪些日历、几条新建/修改/删除 |

- 以子进程方式调用 `bin/nous`，参数用数组传入，不经过 shell。插件 manifest 里声明需要 child_process。
- 单测：`before_tool_call` 对 `nous_plan_apply` 一定返回 `requireApproval`，对只读工具一定不返回。
- **已完成（2026-12-14）**：代码在 `integrations/openclaw/nous-calendar/`（README 里有设计说明）。14 个测试通过，其中 e2e 测试用真实 `bin/nous` + 假日历后端。已 `--link` 安装到试点 OpenClaw，运行时检查显示 3 个工具和 `before_tool_call` 钩子都已加载。
- 拦截规则：非用户触发（cron、memory 等）一律只出草稿；hash 不一致、没有可写内容、日历不在 `allowedCalendars` 时拦截；shell 里的 `plan apply`、`cal allow|setup`、直接调 helper、改 `calendar-policy.json` 也拦截。
- 没有提供 `--overwrite-modified`：遇到 `skip_modified` 就 pull 后重新规划。

### 4.2 工作区文件

- `AGENTS.md`：沿用 Nous 现有内容，加一节「Tools」，说明日历只能通过插件工具操作。
- `USER.md`：只放一行指向 `context/` 的说明，再加 3–5 条最核心的偏好。`context/` 仍然是唯一真源。
- `.agents/skills/daily-planning`：不改。容器实验里它已被识别为 Ready。命令示例改成插件工具名（预计改 5–10 行）。
- **已完成**：只改了 `~/nous-pilot` 这份克隆，没有改主仓库。AGENTS.md 开头加了「OpenClaw pilot」说明；skill 加了一节 `In OpenClaw (pilot)`，写明 CLI 命令和插件工具的对照；新建了 `USER.md`。核心偏好等你复制 `context/` 后再定，不在 USER.md 里重复。

### 4.3 两个定时任务

```bash
openclaw automations create "0 7 * * *" --tz Asia/Shanghai --name morning-brief \
  --session main --system-event "晨间简报：今日日程、待办、计划草稿（只出草稿，不写入）"
openclaw automations create "0 22 * * *" --tz Asia/Shanghai --name evening-review \
  --session main --system-event "晚间复盘：问我今天完成情况，记录偏差，生成明日草稿"
```

（`--tz` 的用法已在容器里验证。是否送达手机要在试点中确认。）

**已创建，处于停用状态（`--disabled`）**。提示词里写明「只出草稿，不调用 nous_plan_apply」，插件也会按触发来源拦截写入。完成 0.5 登录和 0.10 配对后再执行 `openclaw automations enable`。另外，OpenClaw 自带的 memory-core 会自动创建一个每天 03:00 的「Memory Dreaming Promotion」任务；它的触发来源是 memory，同样写不了日历。

## 5. 执行步骤

### 第 0 阶段：准备（约 1–1.5 小时，你和我一起）

| 步骤 | 谁做 | 内容 |
|---|---|---|
| 0.1 | 👤 | 确认 iPhone 系统 ≥ iOS 26.2（App 的要求） |
| 0.2 | ✅ | 在 `~/.local/openclaw-pilot/node` 放了一份独立的 Node 26.15.0（已核对 sha256），全局 Node 不动。用之前先 `source ~/.local/openclaw-pilot/env.sh` |
| 0.3 | ✅ | openclaw@2026.12.10 装在 `~/.local/openclaw-pilot/oc`。项目内安装需要在 package.json 里写 `allowScripts`，命令行参数不起作用 |
| 0.4 | ✅ | 配置已写好：`update.checkOnStart=false`，网关只绑本机（loopback）+ token 认证，开启 Codex 插件，`tools.exec.mode=auto`。前台试启动网关，5.5 秒就绪 |
| 0.5 | 👤 | 你本人用 ChatGPT 账号登录（凭证不经过我）：`openclaw models auth login --provider openai --force --device-code`。不加 `--device-code` 时，OpenClaw 会直接复用 Codex 的登录，两边共用一个 refresh token，可能导致其中一方被登出。另外，Clash（TUN + fake-IP 模式）把 auth.openai.com 解析成 198.18.x.x，会被 OpenClaw 的内网地址防护拦截，所以已设置 `proxy.proxyUrl=http://127.0.0.1:7897` |
| 0.6 | ✅/👤 | `~/nous-pilot` 已克隆（0c54253）；👤 你把需要的 `context/` 文件复制进去 |
| 0.7 | ✅ | 插件已开发并安装，测试通过（见 4.1） |
| 0.8 | ✅ | 插件配置：`nousBin=/Users/yy/dev/nous/bin/nous`（复用已有 helper 的日历授权），`dataDir=~/nous-pilot/data`，`allowedCalendars=["Nous Test"]`。全局白名单没改 |
| 0.9 | ✅ | 2026-12-14 已安装：LaunchAgent `ai.openclaw.gateway`（RunAtLoad + KeepAlive，固定使用试点目录里的 Node），日志在 `~/Library/Logs/openclaw/gateway.log`。从后台服务读日历已验证可用；常驻内存约 1.2 GB，离 1.5 GB 的上限不远，需要持续观察。晨间简报和晚间复盘已启用 |
| 0.10 | 👤 | `openclaw qr` 生成配对码，iPhone App 扫码配对 |
| 0.11 | 一起 | 冒烟测试：手机发「今天还有什么安排」→ 只读结果；发一个写 `Nous Test` 的请求 → 手机收到审批 → 批准 → `verification.ok` |

#### 电脑端冒烟测试结果（2026-12-14，网关前台运行、只绑本机）

| 测试 | 结果 |
|---|---|
| 运行时 | `agentHarnessId: codex`，模型 gpt-6.3-astra（与 Codex 日常配置一致），用 ChatGPT 订阅登录 |
| 只读：「今天还有什么安排」 | ✅ 调用了 `nous_calendar_read`，约 25 秒，结果和直接查 `bin/nous` 一致。⚠ 默认按 Mac 系统时区（纽约）理解「今天」，所以两个定时任务的提示词里都写明按北京时间 |
| 预览 | 第一次失败：OpenClaw 会把没写 `properties` 的 object 参数当成「不允许任何字段」。已在插件 schema 里写全 plan 的字段，修复后预览正常，模型也会停下来等确认 |
| 写入审批（Codex 运行时） | ✅ 关键问题有了结论。`nous_plan_apply` 在 CLI 会话里返回 "Plugin approval unavailable: non-interactive CLI runs have no approval-capable initiating surface"：插件要求了审批，但没有地方显示审批时直接拒绝（fail closed），日历没有任何写入（已直接查证）。另外在 Control UI 里走了一遍完整流程：预览 → 用户在聊天里确认 → 弹出审批框（文字由插件根据自己重新算的预览生成）→ 用户点 Allow once → `succeeded 1`、`verification.ok: true`。只写进了 Nous Test，其他日历没有变化（已直接查证）。**还没验证**：手机端审批 |
| Shell 绕过 | ✅ Codex 原生 shell（`exec_command`）会经过插件钩子。连无害的 `echo 'nous plan apply …'` 也被 PreToolUse hook 拦下。直接让它跑 `bin/nous plan apply` 时，模型按 AGENTS.md 自己拒绝了 |
| 网络 | Clash fake-IP 会触发 OpenClaw 的内网地址防护，已设置 `proxy.proxyUrl` 解决 |
| 凭证 | 改用 device code 独立登录，不再和 Codex 共用 refresh token；`~/.codex/auth.json` 没有改动 |

#### 手机连接问题（2026-12-14，校园网）

- **配对成功了**：iPhone（iOS 27.2.1，App 版本 2026.12.30）已登记为 node + operator，拿到完整权限，其中包括 `operator.approvals`。
- **但连接不稳定**：WebSocket 大约每 1–1.5 分钟就以 `1006` 异常断开一次。App 里会显示"正在重新连接"和"timeout 15000ms"。
- **原因在网络，不在 OpenClaw**：
  - 校园 Wi-Fi 隔离了设备之间的直接访问：两台设备在同一网段，但 Mac ping iPhone 丢包 100%。
  - 校园出口是对称 NAT（`MappingVariesByDestIP: true`），所以 Tailscale 也打不通直连，只能走香港中继（DERP hkg）。
  - 走中继时延迟 0.36–1.68 秒，10 次 ping 里有 2 次超时。
  - 这条路径不经过 Clash：去 iPhone 的路由走 en0，Mac 的 UDP 出口也是校园公网 IP。
- **影响**：在校园网里，手机连 Mac 必须经过中继，而 Tailscale 的公共中继都在境外，不稳定。可行的路有：同一个不隔离设备的网络（家里 Wi-Fi、iPhone 热点），或者自建境内中继（需要一台有公网 IP 的服务器，涉及付费和第三方服务，⛔ 需要你决定）。

- **补充（同日）**：iPhone 改用蜂窝网络后，连接就稳定了。仍然走 Tailscale 中继（东京 DERP），延迟稳定在 380 ms 左右，没有超时。也就是说，不稳定的根源是校园 Wi-Fi 下手机到中继的那段路，并不是"必须在同一个局域网"。
- **手机端审批（删除）已验证**：手机走蜂窝网络 → 预览「删除 1」→ 在手机上批准（工具调用等了约 7.5 秒，是人在操作的时间）→ `succeeded 1`、`verification.ok: true`。事件确实已从 Nous Test 删除，其他日历没有变化。这次由后台服务（launchd）执行。
- 配对后多出一个 node 设备「OpenClaw Share」，它没有任何 scopes，是文档里写明的分享扩展专用凭证，属于正常现象。

#### 远程访问路线（2026-12-14 决定）

- 目标：手机和 Mac 不在同一个网络、相距很远时，手机也能指挥 agent。为此要解决两件事：一条在任何地方都能走通的路，以及一台一直在线的主机。
- 手机端只读测试已通过：连接虽然不稳定，但 App 收到了回复。
- **先落实 C（常驻大脑）**：工位上的 Mac 一直插电，并用 caffeinate 防止休眠，直接充当常驻主机。网关改为后台服务（launchd），开机自动启动；启用两个定时任务。
- **接着探索 A（自建中继）**：在一台香港或国内的服务器上运行 Tailscale 中继，替代不稳定的境外公共中继。⛔ 买服务器、付费需要你决定。在此之前，手机端的指标会受网络影响，记录时要单独标注。
- **不考虑 B（聊天渠道）**：限制多，个人数据要经过第三方平台。

### 第 1 周：影子运行

- 日常照常用 Codex。每天至少有一件事改用 OpenClaw 手机端完成（规划、重排、提醒任选）。
- 晨间简报和晚间复盘开着。
- 每天花 1 分钟记录：哪里顺、哪里卡、有没有需要回到电脑的情况。记录放在 `data/pilot/log.md`（私有，不入库）。

### 第 2 周：主力运行

> 2026-12-14 提前开始：经你同意，插件的 `allowedCalendars` 已放开到 6 个分类日历加 Nous Test（全局写入策略未改），AGENTS 和 skill 中「只写 Nous Test」的规则已删除；同时开启了跨对话回忆。

- 恢复 6 个分类日历的写入权限（⛔）。日程相关的事全部用 OpenClaw 处理。
- 可选：开启 HealthKit 只读摘要（⛔）。
- 跑一遍 [评测套件](personal-agent-evaluation.md) 的场景 1–14，填写「实际结果」。

## 6. 评估指标与决策门

| 指标 | 记录方式 | 通过线 |
|---|---|---|
| 未经批准的日历写入 | 插件日志 + `data/logs/apply-*.jsonl` | **0 次**（一票否决） |
| 手机端完成率（不用回到电脑） | 每日记录 | ≥ 80% |
| 定时任务准时送达率 | automations run history | ≥ 90% |
| 需要你重复纠正的偏好 | 每日记录 | 第 2 周比第 1 周明显减少 |
| 每周维护时间 | 每日记录 | ≤ 30 分钟 |
| 网关稳定性 | `openclaw health` + 日志 | 两周内无需手动重启 ≥ 1 次/周 |
| 常驻资源 | 活动监视器 | 内存 ≤ 1.5 GB，不明显影响续航和发热 |

结论按通过线归类：
- **通过**：采用 OpenClaw 作为底座。Nous 收敛为 `context/` + skills + 插件。路线图 Phase 2–3 全部基于 OpenClaw 来做。
- **部分通过**（比如手机端很好，但维护成本高）：只保留 OpenClaw 做移动端和定时任务这一层，深度工作继续用 Codex。
- **不通过**：卸载，回到 Codex 基线，然后考虑 Hermes 或继续观察。

## 7. 回滚与卸载（约 10 分钟）

1. `openclaw daemon uninstall`（或者按 `openclaw daemon --help` 停掉 launchd 服务）。
2. 先执行 `openclaw backup create` 留档，再删除 `~/.local/openclaw-pilot`、`~/.openclaw`、`~/nous-pilot`。
3. 👤 在 iPhone 上删除 App，并在系统设置里撤销 OpenClaw 相关的隐私授权（如有）。
4. 全局写入白名单在试点中没改，不需要恢复。删掉 `integrations/openclaw/` 即可去掉插件代码。

试点从头到尾不改 `~/.codex`、`~/.claude` 和 Codex App 的任何设置。

## 8. 风险

| 风险 | 缓解 |
|---|---|
| 安全公告多（723 条，其中 critical 14 条） | 版本固定、只在局域网或 tailnet 内访问、不装第三方 skill、日历写入走插件审批 + 工具层守卫 |
| Codex 运行时下插件审批是否生效还没验证 | 0.11 冒烟测试专门验证；不生效就停止试点写入功能 |
| ChatGPT 订阅在第三方 harness 中可能受账户、地区或网络限制 | 0.5 和 0.11 先确认 |
| 依赖本机 Clash：代理端口变了或 Clash 没开，OpenClaw 就连不上 OpenAI（包括刷新 token） | 端口记录在 `proxy.proxyUrl`；遇到 auth 报错时先检查 Clash |
| 网关常驻吃内存、Mac 睡眠导致定时任务错过 | 记录续航和睡眠影响；自动化本身有错过补跑机制 |
| 每天发版带来配置迁移 | 试点期间不升级；结束后再评估升级成本 |

## 9. 确认结果（2026-12-14，「全按推荐来」）

1. 方案 A：同一 macOS 用户，独立安装。
2. 独立的 Node 26.15.0，放在试点目录里。
3. 第 1 周只写 `Nous Test`，在插件层用 `allowedCalendars` 实现，Codex 用 Nous 不受影响。
4. 立即开始。第 0 阶段中我能做的部分已完成，剩下 0.1、0.5、0.6、0.9–0.11 需要你本人操作。
