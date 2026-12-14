import { test } from "node:test";
import assert from "node:assert/strict";
import { decideApply, isGuardedShell, readArgs, touchedCalendars, PolicyError, checkPlanId } from "../src/policy.ts";

const pv = (ops: any[], extra: any = {}) => {
  const counts: Record<string, number> = {};
  for (const o of ops) counts[o.action] = (counts[o.action] ?? 0) + 1;
  return { ok: true, date: "2026-12-15", ops, counts, preview_hash: "abc123", ...extra };
};
const create = (title: string, calendar: string) => ({ action: "create", title, calendar, start: "2026-12-15T09:00:00+08:00" });

test("read args are built from validated fields only", () => {
  assert.deepEqual(readArgs({ command: "events", date: "today", remaining: true, tz: "Asia/Shanghai" }),
    ["cal", "events", "--date", "today", "--remaining", "--tz", "Asia/Shanghai"]);
  assert.deepEqual(readArgs({ command: "history", query: "力量训练", calendar: "运动", days: 90 }),
    ["cal", "history", "-q", "力量训练", "--calendar", "运动", "--days", "90"]);
  assert.deepEqual(readArgs({ command: "policy", tz: "Asia/Shanghai" }), ["cal", "policy"]);
  assert.deepEqual(readArgs({ command: "time", tz: "Asia/Shanghai" }), ["time", "--tz", "Asia/Shanghai"]);
  assert.deepEqual(readArgs({ command: "pull", date: "today" }), ["plan", "pull", "--date", "today"]);
  assert.deepEqual(readArgs({ command: "free", date: "today", day_start: "09:00", min: 30, after_now: true }),
    ["cal", "free", "--date", "today", "--day-start", "09:00", "--min", "30", "--after-now"]);
});

test("read args reject write commands and odd values", () => {
  for (const bad of [{ command: "allow" }, { command: "setup" }, { command: "events", date: "now; rm -rf ~" },
    { command: "events", days: 0 }, { command: "events", tz: "../../etc" },
    { command: "free", day_start: "8am" }, { command: "pull", plan_id: "../x" }]) {
    assert.throws(() => readArgs(bad as any), PolicyError);
  }
});

test("plan ids cannot escape the plans directory", () => {
  assert.equal(checkPlanId("oc-2026-12-15"), "oc-2026-12-15");
  for (const bad of ["../x", "a/b", "", ".hidden", "x".repeat(65)]) assert.throws(() => checkPlanId(bad), PolicyError);
});

test("touched calendars include deletes and a move's source", () => {
  const p = pv([
    create("A", "Nous Test"),
    { action: "delete", title: "B", calendar: "运动" },
    { action: "move", title: "C", calendar: "学习", before: { calendar: "工作" } },
    { action: "unchanged", title: "D", calendar: "阅读" },
  ]);
  assert.deepEqual(touchedCalendars(p), ["Nous Test", "学习", "工作", "运动"].sort());
});

test("apply needs a matching hash and asks a person", () => {
  const d = decideApply({ preview: pv([create("雅思单词", "Nous Test")]), confirm: "abc123", trigger: "user" });
  assert.equal(d.kind, "approve");
  if (d.kind === "approve") {
    assert.match(d.description, /新建 1/);
    assert.match(d.description, /Nous Test/);
    assert.ok(d.title.length <= 80 && d.description.length <= 512);
  }
  assert.equal(decideApply({ preview: pv([create("x", "Nous Test")]), confirm: "zzz" }).kind, "block");
});

test("unattended runs never write", () => {
  for (const trigger of ["cron", "memory", "heartbeat"]) {
    const d = decideApply({ preview: pv([create("x", "Nous Test")]), confirm: "abc123", trigger });
    assert.equal(d.kind, "block");
  }
});

test("pilot allow-list blocks any op outside it, including deletes", () => {
  const allowed = ["Nous Test"];
  const del = pv([create("x", "Nous Test"), { action: "delete", title: "力量训练", calendar: "运动" }]);
  const d = decideApply({ preview: del, confirm: "abc123", allowedCalendars: allowed });
  assert.equal(d.kind, "block");
  if (d.kind === "block") assert.match(d.reason, /运动/);
  assert.equal(decideApply({ preview: pv([create("x", "Nous Test")]), confirm: "abc123", allowedCalendars: allowed }).kind, "approve");
});

test("nothing to write or a failed preview blocks", () => {
  assert.equal(decideApply({ preview: pv([{ action: "unchanged", title: "x", calendar: "Nous Test" }]), confirm: "abc123" }).kind, "block");
  assert.equal(decideApply({ preview: { ok: false, error: { message: "boom" } }, confirm: "abc123" }).kind, "block");
});

test("shell bypasses are recognised", () => {
  for (const cmd of [
    "/Users/yy/dev/nous/bin/nous plan apply data/plans/x.json --confirm abc",
    "cd ~/dev/nous && bin/nous   plan  apply p.json --confirm 1",
    "bin/nous cal allow 运动",
    "./bin/nous cal setup",
    "python3 -m nous plan apply x.json --confirm a",
    "open -n build/NousCalendarHelper.app --args --request r.json",
    "cat > ~/Library/Application\\ Support/Nous/calendar-policy.json",
    ["bin/nous", "plan", "apply", "x.json"],
    "bin/nous 'plan' \"apply\" x.json",
  ]) assert.equal(isGuardedShell(cmd), true, String(cmd));
  for (const cmd of ["bin/nous plan preview x.json", "bin/nous cal events --date today", "ls -la", "git status"]) {
    assert.equal(isGuardedShell(cmd), false, cmd);
  }
});
