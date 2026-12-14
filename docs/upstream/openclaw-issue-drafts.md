# OpenClaw 上游 issue 草稿（待你审阅，**均未提交**）

日期：2026-12-14。草稿根据试点中的三个发现整理，对照的是上游 `main`（2026-12-14）和 npm 最新稳定版 2026.12.10。
按仓库约定，任何提交都要你逐条确认，并以你的 GitHub 身份公开。草稿里没有个人信息（没有 IP、tailnet 名、邮箱、账号 ID）。

## 结论一览

| 发现 | 上游现状 | 建议 |
|---|---|---|
| 1. 插件参数里没写 `properties` 的 object 被当成「不允许任何字段」 | **已处理**：#180041（10 月合并）会在注册时给出警告，并提供 `openRecord()`。我们没看到警告，是因为工具通过工厂函数注册，这种情况下警告只出现在 `openclaw doctor` 里 | **不提交**。我们自己的做法改为：每次改插件后跑 `openclaw doctor` |
| 2. `models auth login --provider openai` 默认静默复用 Codex 登录，两边共用一个会轮换的 refresh token | `main` 上仍是这样（`src/commands/models/auth.ts` 的 `tryImportProviderCredential`）；2026-12-14 复查：没有重复 issue，导入写入的是普通 OAuth 副本（含 refresh token），且与 `providers/openai/setup.md`「不再从 ~/.codex 导入」的说法矛盾。官方文档 `concepts/oauth.md` 自己写了这种情况会导致「其中一方被随机登出」 | 提 **Feature request**（草稿 B）。注意：我们**没有实际观察到**被登出，依据是代码和文档 |
| 3. 设备码登录在 fake-IP 代理下被内网防护拦截（**已提交 [openclaw/openclaw#222319](https://github.com/openclaw/openclaw/issues/222319)，2026-12-14**） | **`main` 上仍存在**，而且前后不一致：同一个插件里，换 token 和刷新 token 的请求明确放行了 fake-IP（`OAUTH_TOKEN_SSRF_POLICY`），设备码请求访问的是同一个 host，却没有带这个策略。fake-IP 相关的 issue 有一批（#152765、#112470、#77345、#195792），但都不涉及登录 | 提 **Bug report**（草稿 A），之后可以跟一个小 PR |

**建议顺序**：先提 A（证据最硬，修复最小），再视反馈提 B。

---

## 草稿 A —— Bug report（已提交为 #222319；提交时补充了与 #110096 的关系）

> 审查状态（2026-12-14）：ClawSweeper 已从源码复现，标为 `P2`、`impact:security`、`clawsweeper:needs-security-review`、`clawsweeper:no-new-fix-pr`。现在等维护者决定是否放行 fake-IP。在维护者表态之前，先不提 PR。

**Title:** OpenAI device-code sign-in is blocked behind fake-IP proxies, although the OAuth token request to the same host allows them

**Bug type:** Behavior bug

**Summary**
With a fake-IP DNS proxy (Clash / mihomo in TUN mode), `openclaw models auth login --provider openai --device-code` fails immediately: the device-code request to `auth.openai.com` is rejected by the SSRF guard because the host resolves into `198.18.0.0/15`. The token exchange and refresh requests to the same host already allow that range through `OAUTH_TOKEN_SSRF_POLICY`, so the device-code path looks like an inconsistency rather than a deliberate restriction.

**Steps to reproduce**
1. Run a fake-IP DNS proxy so that `auth.openai.com` resolves to an address in `198.18.0.0/15` (e.g. Clash Verge Rev / mihomo, TUN + fake-ip). Do not set `HTTPS_PROXY`.
2. `openclaw models auth login --provider openai --device-code`

**Expected behavior**
The device-code flow starts, as the token exchange would, since both target `auth.openai.com` and fake-IP answers are trusted for the token request.

**Actual behavior**
```
[security] blocked URL fetch (openai-chatgpt-device-code) targetOrigin=https://auth.openai.com reason=Blocked: resolves to private/internal/special-use IP address
Blocked: resolves to private/internal/special-use IP address
```

**Where it comes from (current main)**
- `extensions/openai/openai-chatgpt-oauth-token.runtime.ts` defines
  `OAUTH_TOKEN_SSRF_POLICY = { allowRfc2544BenchmarkRange: true, allowIpv6UniqueLocalRange: true, hostnameAllowlist: ["auth.openai.com"] }`
  and passes it for the token request.
- `extensions/openai/openai-chatgpt-device-code.ts` (`runOpenAICodexDeviceRequest`) builds its guarded options without a `policy`, so the default policy applies unless an env HTTP proxy is configured (`shouldUseEnvHttpProxyForUrl`).

**Suggested fix**（2026-12-14 按 ClawSweeper 审查意见收窄后已更新到 issue 正文）
Give both device-code requests (code issuance and polling) a policy scoped to `auth.openai.com` that allows only the IPv4 benchmark range `198.18.0.0/15`. The IPv6 unique-local exception in `OAUTH_TOKEN_SSRF_POLICY` is not needed for this report. Add resolver-backed regression tests: a `198.18.x.x` answer for `auth.openai.com` is accepted for issuance and polling, while other hosts, redirects off that host, and IPv6 unique-local answers stay blocked.

**Workaround**
Set `HTTPS_PROXY=http://127.0.0.1:<proxy port>` for the login command (the trusted env-proxy mode skips the local DNS check). Configuring `proxy.proxyUrl` also lets the Gateway reach OpenAI afterwards.

**OpenClaw version:** 2026.12.10 (npm); code path unchanged on `main` as of 2026-12-14
**Operating system:** macOS 26 (Darwin 25.5)
**Install method:** npm, project-local prefix
**Model / provider route:** `openai/gpt-6.3-astra` via the Codex runtime, ChatGPT sign-in

**Impact and severity**
Users behind fake-IP proxies (common in mainland China) cannot use the device-code sign-in, which is also the recommended way to avoid sharing a refresh token with the Codex CLI (see the related feature request). The change is limited to one fixed host and one IPv4 range, following the precedent of #110096.

**Related:** fake-IP handling in other subsystems: #152765, #112470, #77345, #195792

---

## 草稿 B —— Feature request（已提交为 [openclaw/openclaw#222324](https://github.com/openclaw/openclaw/issues/222324)，2026-12-14；按模板整理，PR 意向选 “Maybe, with maintainer guidance”）

> 审查状态（2026-12-14）：ClawSweeper 已从源码复现，标为 `P2`、`impact:auth-provider`、`impact:ux-friction`、`clawsweeper:needs-product-decision`，安全方面判定为 None。待维护者做产品决定（导入前先问 / 保留导入只加提示）。审查指出的两处不准确已经改进正文：`--force` 会删除已有登录配置；本地 CLI 登录本来就要求交互式终端。

**Title:** `models auth login --provider openai` silently reuses the Codex CLI sign-in; offer a separate sign-in when the user keeps using Codex

**Problem to solve**
When a Codex CLI / app sign-in exists, `openclaw models auth login --provider openai` (without `--force`, `--profile-id` or `--set-default`) imports that credential (`tryImportProviderCredential` in `src/commands/models/auth.ts`) and only prints:
```
Auth profile: openai:account-… (openai/oauth, imported)
```
The Codex migration (`extensions/codex/src/migration/auth.ts`) writes a plain OAuth credential, refresh token included, into OpenClaw's own store; it is not marked as externally managed. From then on OpenClaw refreshes with its copy of the refresh token while the Codex CLI keeps refreshing with the same one. `docs/concepts/oauth.md` ("The token sink") describes the expected consequence of two clients rotating one refresh token: "one of them randomly gets logged out later". Users who keep using the Codex app or CLI alongside OpenClaw are not told this at sign-in time, and the ways to skip the import are not suggested: `--profile-id openai:<name>` skips it, and `--force` skips it too but first removes the provider's existing profiles.

The docs also disagree with this behavior: `docs/providers/openai/setup.md` says "Onboarding no longer imports OAuth material from `~/.codex`", while `models auth login` still imports it by default (the same page only mentions in passing that `--profile-id` "bypasses importing an existing native credential").

**Proposed solution**
When an importable CLI sign-in is found in an interactive login, show a short choice before importing:
- *Reuse the existing Codex sign-in*: fastest; note that OpenClaw and Codex will share a refresh token, so one of them may need to sign in again later.
- *Sign in separately (recommended if you keep using Codex)*: runs the normal OpenAI flow and stores an independent profile (without `--force`, so existing profiles are kept).

If maintainers prefer to keep automatic reuse, print this note right after the import, together with the command for a separate sign-in.

**Alternatives considered**
- Document the trade-off in `cli/models.md` next to `models auth login` (smaller change; the information exists only in the OAuth concepts page today).
- Default to a separate sign-in and make import an explicit `--import` choice.

**Impact**
Prevents a confusing, delayed sign-out of the user's primary coding tool. Affects anyone who installs OpenClaw on a machine where Codex is already signed in.

**Evidence / honesty note**
Reproduced the silent import on 2026.12.10 and confirmed the same code path on `main` (2026-12-14). We switched to a separate device-code sign-in before the first refresh, so we did not observe the sign-out ourselves; the risk statement is based on the code path and the OAuth concepts doc.

**Related:** #54050 and #57107 (`refresh_token_reused` after Codex credentials were synced at runtime). That runtime sync was removed; this request is about the remaining login-time import, which copies the same refresh token once.

---

## 提交前清单

- [ ] 提交当天再看一眼 `main`，确认问题仍然存在，也没有新出现的重复 issue
- [ ] 你确认标题和正文，按需删改
- [ ] 用 GitHub 网页上的 issue 模板提交（或者你授权我用 `gh issue create` 代提）
- [ ] 如果要给 A 跟一个 PR：需要克隆上游仓库（约 1.1 GB）并按 CONTRIBUTING 用 pnpm 构建、跑测试，开 PR 时注明 `Related: #<issue>`
