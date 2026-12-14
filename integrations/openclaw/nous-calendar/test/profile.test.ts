import { test } from "node:test";
import assert from "node:assert/strict";
import { mkdtemp, readFile, readdir, writeFile, mkdir } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { mentionsGuardedPath, PolicyError } from "../src/policy.ts";
import { guardedPaths } from "../src/nous.ts";
import {
  applyEdits, applyProposal, changedLines, checkFile, decideProfileApply, loadProposal, propose, sha, validateContent,
} from "../src/profile.ts";

const HOME = "/Users/u";
const GUARD = ["/Users/u/dev/nous", "/Users/u/dev/nous/context"];

test("guarded paths: the Nous checkout and the profile dir", () => {
  assert.deepEqual(guardedPaths({ nousBin: "/Users/u/dev/nous/bin/nous", dataDir: "/d", profileDir: "/Users/u/dev/nous/context" }), GUARD);
  assert.deepEqual(guardedPaths({ nousBin: "/Users/u/dev/nous/bin/nous", dataDir: "/d" }), ["/Users/u/dev/nous"]);
});

test("tool calls naming guarded dirs are caught in absolute, ~ and $HOME forms", () => {
  const hit = (p: unknown) => mentionsGuardedPath(p, GUARD, HOME);
  assert.ok(hit({ command: "echo hi >> /Users/u/dev/nous/context/USER.md" }));
  assert.ok(hit({ command: ["bash", "-lc", "cat ~/dev/nous/context/finance.md"] }));
  assert.ok(hit({ cmd: 'sed -i "" s/a/b/ "$HOME/dev/nous/context/USER.md"' }));
  assert.ok(hit({ cmd: "cd ${HOME}/dev/nous && git log" }));
  assert.ok(hit({ input: "*** Begin Patch\n*** Update File: /Users/u/dev/nous/context/goals.md" }));
  assert.ok(hit({ path: "/Users/u//dev/nous/context/USER.md" }));
  assert.ok(!hit({ command: "ls ~/nous-pilot/data" }));
  assert.ok(!hit({ command: "date" }));
  assert.ok(!mentionsGuardedPath({ command: "cat /Users/u/dev/nous/x" }, [], HOME));
});

test("only allow-listed profile files", () => {
  assert.equal(checkFile("USER.md"), "USER.md");
  for (const bad of ["../USER.md", "secrets.md", "USER.md/..", undefined]) assert.throws(() => checkFile(bad), PolicyError);
});

test("content limits: USER.md stays within OpenClaw's 4000-char cap", () => {
  assert.equal(validateContent("USER.md", "- 用中文"), "- 用中文\n");
  assert.throws(() => validateContent("USER.md", "x".repeat(4001)), /4000/);
  assert.ok(validateContent("profile.md", "x".repeat(4001)));
  assert.throws(() => validateContent("goals.md", "  "), PolicyError);
  assert.throws(() => validateContent("goals.md", "a\u0000b"), PolicyError);
});

test("edits must match exactly once", () => {
  const base = "- 起床：（待补充）\n- 睡觉：（待补充）\n";
  assert.equal(applyEdits(base, [{ old: "起床：（待补充）", new: "起床：07:30" }]), "- 起床：07:30\n- 睡觉：（待补充）\n");
  assert.throws(() => applyEdits(base, [{ old: "（待补充）", new: "x" }]), /exactly once \(found 2\)/);
  assert.throws(() => applyEdits(base, [{ old: "没有", new: "x" }]), /found 0/);
  assert.throws(() => applyEdits(base, []), PolicyError);
  assert.equal(applyEdits("a $& b", [{ old: "a", new: "$&$&" }]), "$&$& $& b"); // no regex replacement patterns
});

test("diff shows only changed lines", () => {
  assert.deepEqual(changedLines("a\nb\nc\n", "a\nB\nc\nd\n"), ["- b", "+ B", "+ d"]);
});

test("apply decision: person-only, stale base blocked, approval text from the plugin's own diff", () => {
  const base = "- 用中文\n";
  const proposal = { proposal_id: "abcdefabcdef", file: "USER.md", reason: "你说早上 7 点半起床",
    base_hash: sha(base), new_hash: sha("- 用中文\n- 07:30 起床\n"), new_content: "- 用中文\n- 07:30 起床\n", created_at: "" };
  const ok = decideProfileApply({ proposal, current: base, trigger: "user" });
  assert.equal(ok.kind, "approve");
  assert.match((ok as any).description, /\+ - 07:30 起床/);
  assert.match((ok as any).title, /USER\.md/);
  for (const trigger of ["cron", "heartbeat", "memory"]) {
    assert.equal(decideProfileApply({ proposal, current: base, trigger }).kind, "block");
  }
  assert.match((decideProfileApply({ proposal, current: base + "x\n" }) as any).reason, /changed since/);
  assert.equal(decideProfileApply({ proposal: undefined, current: base }).kind, "block");
});

test("propose → apply writes atomically, keeps a backup, verifies, and refuses stale proposals", async () => {
  const root = await mkdtemp(join(tmpdir(), "nous-profile-"));
  const profileDir = join(root, "context");
  const dataDir = join(root, "data");
  await mkdir(profileDir);
  await writeFile(join(profileDir, "USER.md"), "- 用中文\n");

  const { proposal, diff } = await propose({ profileDir, dataDir, file: "USER.md", reason: "test",
    edits: [{ old: "- 用中文\n", new: "- 用中文\n- 力量训练排 90 分钟\n" }] });
  assert.deepEqual(diff, ["+ - 力量训练排 90 分钟"]);
  assert.equal(await readFile(join(profileDir, "USER.md"), "utf8"), "- 用中文\n", "propose never writes");

  const r = await applyProposal({ profileDir, dataDir, proposalId: proposal.proposal_id });
  assert.equal(r.verification.ok, true);
  assert.equal(await readFile(join(profileDir, "USER.md"), "utf8"), "- 用中文\n- 力量训练排 90 分钟\n");
  assert.equal(await readFile(r.backup, "utf8"), "- 用中文\n");
  assert.equal(await loadProposal(dataDir, proposal.proposal_id), undefined, "a proposal applies once");
  assert.deepEqual((await readdir(profileDir)).sort(), ["USER.md"], "no temp files left");

  const second = await propose({ profileDir, dataDir, file: "USER.md", reason: "t", edits: [{ old: "90", new: "60" }] });
  await writeFile(join(profileDir, "USER.md"), "edited by hand\n");
  await assert.rejects(applyProposal({ profileDir, dataDir, proposalId: second.proposal.proposal_id }), /changed since/);
  assert.equal(await readFile(join(profileDir, "USER.md"), "utf8"), "edited by hand\n");

  await assert.rejects(propose({ profileDir, dataDir, file: "USER.md", reason: "t", content: "x", edits: [] }), /exactly one/);
  await assert.rejects(propose({ profileDir, dataDir, file: "USER.md", reason: "t", content: "edited by hand\n" }), /does not change/);

  const fresh = await propose({ profileDir, dataDir, file: "routines.md", reason: "new file", content: "# Routines\n" });
  await applyProposal({ profileDir, dataDir, proposalId: fresh.proposal.proposal_id });
  assert.equal(await readFile(join(profileDir, "routines.md"), "utf8"), "# Routines\n");
});
