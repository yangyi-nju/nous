// End-to-end against the real Nous CLI and the fake calendar backend (no Apple Calendar access).
import { test, before, after } from "node:test";
import assert from "node:assert/strict";
import { mkdtempSync, rmSync, writeFileSync, readFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { preview, readConfig, runNous, savePlan } from "../src/nous.ts";
import { decideApply, readArgs } from "../src/policy.ts";

const repo = resolve(fileURLToPath(new URL(".", import.meta.url)), "../../../..");
let tmp: string;
let calPath: string;
let cfg: ReturnType<typeof readConfig>;

before(() => {
  tmp = mkdtempSync(join(tmpdir(), "nous-oc-"));
  calPath = join(tmp, "cal.json");
  writeFileSync(calPath, JSON.stringify({
    authorization: "fullAccess",
    write_ids: ["CAL-TEST", "CAL-SPORT"],
    calendars: [
      { id: "CAL-TEST", title: "Nous Test", type: "calDAV", allows_modifications: true },
      { id: "CAL-SPORT", title: "运动", type: "calDAV", allows_modifications: true },
    ],
    events: [], fail_titles: [], clock: 0,
  }));
  process.env.NOUS_CAL_BACKEND = `fake:${calPath}`;
  process.env.NOUS_NOW = "2026-12-14T08:00:00+08:00";
  process.env.NOUS_TZ = "Asia/Shanghai";
  cfg = readConfig({ nousBin: join(repo, "bin/nous"), dataDir: join(tmp, "data"), allowedCalendars: ["Nous Test"] });
});
after(() => rmSync(tmp, { recursive: true, force: true }));

const plan = (blocks: any[]) => ({ plan_id: "oc-2026-12-15", date: "2026-12-15", timezone: "Asia/Shanghai", calendar: "Nous Test", blocks });

test("read tool returns calendars", async () => {
  const r = await runNous(cfg, readArgs({ command: "calendars" }));
  assert.equal(r.exitCode, 0);
  assert.deepEqual(r.json.calendars.map((c: any) => c.title).sort(), ["Nous Test", "运动"]);
});

test("preview → approve decision → apply → verified, then idempotent", async () => {
  await savePlan(cfg, plan([{ key: "ielts", title: "雅思单词", start: "20:00", end: "21:00" }]));
  const pv = (await preview(cfg, "oc-2026-12-15")).json;
  assert.deepEqual(pv.counts, { create: 1 });
  const d = decideApply({ preview: pv, confirm: pv.preview_hash, trigger: "user", allowedCalendars: cfg.allowedCalendars });
  assert.equal(d.kind, "approve");

  const r = await runNous(cfg, ["plan", "apply", join(cfg.dataDir, "plans", "oc-2026-12-15.json"), "--confirm", pv.preview_hash]);
  assert.equal(r.exitCode, 0, JSON.stringify(r.json));
  assert.equal(r.json.verification.ok, true);
  const events = JSON.parse(readFileSync(calPath, "utf8")).events;
  assert.equal(events.length, 1);
  assert.equal(events[0].calendar_id, "CAL-TEST");

  const again = (await preview(cfg, "oc-2026-12-15")).json;
  assert.deepEqual(again.counts, { unchanged: 1 });
  assert.equal(decideApply({ preview: again, confirm: again.preview_hash }).kind, "block");
});

test("pull rebuilds the plan into dataDir without writing the calendar", async () => {
  const before = readFileSync(calPath, "utf8");
  const r = await runNous(cfg, readArgs({ command: "pull", date: "2026-12-15", plan_id: "oc-2026-12-15", tz: "Asia/Shanghai" }));
  assert.equal(r.exitCode, 0, JSON.stringify(r.json));
  assert.ok(r.json.path.startsWith(cfg.dataDir));
  assert.equal(r.json.plan.blocks.length, 1);
  assert.equal(readFileSync(calPath, "utf8"), before);
});

test("pilot allow-list blocks a plan that would write to 运动", async () => {
  await savePlan(cfg, plan([
    { key: "ielts", title: "雅思单词", start: "20:00", end: "21:00" },
    { key: "gym", title: "力量训练", calendar: "运动", start: "17:00", end: "18:30" },
  ]));
  const pv = (await preview(cfg, "oc-2026-12-15")).json;
  const d = decideApply({ preview: pv, confirm: pv.preview_hash, allowedCalendars: cfg.allowedCalendars });
  assert.equal(d.kind, "block");
});

test("a stale hash is refused by the plugin and by the CLI", async () => {
  await savePlan(cfg, plan([{ key: "ielts", title: "雅思单词", start: "20:30", end: "21:30" }]));
  const pv = (await preview(cfg, "oc-2026-12-15")).json;
  assert.equal(decideApply({ preview: pv, confirm: "000000000000" }).kind, "block");
  const r = await runNous(cfg, ["plan", "apply", join(cfg.dataDir, "plans", "oc-2026-12-15.json"), "--confirm", "000000000000"]);
  assert.notEqual(r.exitCode, 0);
  assert.equal(r.json.error, "stale_preview");
});
