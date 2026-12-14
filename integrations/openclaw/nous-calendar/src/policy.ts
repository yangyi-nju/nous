// Pure decision logic for the nous-calendar OpenClaw plugin.
// No OpenClaw imports here, so it can be unit-tested with `node --test`.

/** Read-only commands. "pull" reads the calendar and saves the day's plan file under dataDir (no calendar writes). */
export const READ_COMMANDS = ["time", "events", "free", "history", "calendars", "policy", "pull"] as const;
export type ReadCommand = (typeof READ_COMMANDS)[number];

/** Preview actions that change the calendar. Everything else is informational. */
export const WRITE_ACTIONS = new Set(["create", "update", "move", "delete", "delete_duplicate"]);

const PLAN_ID = /^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$/;
const DATE = /^(today|tomorrow|yesterday|\d{4}-\d{2}-\d{2})$/;
const HHMM = /^([01]\d|2[0-3]):[0-5]\d$/;
const TZ = /^[A-Za-z_]+(\/[A-Za-z0-9_+-]+){0,2}$/;

export class PolicyError extends Error {}

export function checkPlanId(id: unknown): string {
  if (typeof id !== "string" || !PLAN_ID.test(id)) {
    throw new PolicyError("plan_id must match ^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$");
  }
  return id;
}

function str(v: unknown, name: string, re?: RegExp, max = 120): string | undefined {
  if (v === undefined || v === null || v === "") return undefined;
  if (typeof v !== "string" || v.length > max || (re && !re.test(v))) {
    throw new PolicyError(`invalid ${name}`);
  }
  return v;
}

function int(v: unknown, name: string, min: number, max: number): number | undefined {
  if (v === undefined || v === null) return undefined;
  if (typeof v !== "number" || !Number.isInteger(v) || v < min || v > max) {
    throw new PolicyError(`invalid ${name}`);
  }
  return v;
}

/** Build argv (after the binary) for a read-only `bin/nous cal …` call from validated params. */
export function readArgs(params: Record<string, unknown>): string[] {
  const command = params.command;
  if (typeof command !== "string" || !(READ_COMMANDS as readonly string[]).includes(command)) {
    throw new PolicyError(`command must be one of ${READ_COMMANDS.join(", ")}`);
  }
  const argv = command === "time" ? ["time"] : command === "pull" ? ["plan", "pull"] : ["cal", command];
  const date = str(params.date, "date", DATE);
  const days = int(params.days, "days", 1, 366);
  const calendar = str(params.calendar, "calendar");
  const query = str(params.query, "query");
  const tz = str(params.tz, "tz", TZ, 64);
  if (command === "events" || command === "free" || command === "pull") {
    if (date) argv.push("--date", date);
    if (command === "events" && days) argv.push("--days", String(days));
    if (command === "events" && params.remaining === true) argv.push("--remaining");
    if (command === "events" && calendar) argv.push("--calendar", calendar);
  }
  if (command === "free") {
    const dayStart = str(params.day_start, "day_start", HHMM, 5);
    const dayEnd = str(params.day_end, "day_end", HHMM, 5);
    const min = int(params.min, "min", 5, 600);
    if (dayStart) argv.push("--day-start", dayStart);
    if (dayEnd) argv.push("--day-end", dayEnd);
    if (min) argv.push("--min", String(min));
    if (params.after_now === true) argv.push("--after-now");
  }
  if (command === "pull" && params.plan_id !== undefined) argv.push("--plan-id", checkPlanId(params.plan_id));
  if (command === "history") {
    if (query) argv.push("-q", query);
    if (calendar) argv.push("--calendar", calendar);
    if (days) argv.push("--days", String(days));
  }
  if (tz && command !== "calendars" && command !== "policy") argv.push("--tz", tz);
  return argv;
}

/** Calendars a set of preview ops would change (including a move's source calendar). */
export function touchedCalendars(preview: { ops?: Array<Record<string, any>> }): string[] {
  const out = new Set<string>();
  for (const op of preview.ops ?? []) {
    if (!WRITE_ACTIONS.has(op.action)) continue;
    if (op.calendar) out.add(String(op.calendar));
    if (op.action === "move" && op.before?.calendar) out.add(String(op.before.calendar));
  }
  return [...out].sort();
}

export function countWrites(preview: { counts?: Record<string, number> }): Record<string, number> {
  const out: Record<string, number> = {};
  for (const [k, v] of Object.entries(preview.counts ?? {})) if (WRITE_ACTIONS.has(k)) out[k] = v;
  return out;
}

const ACTION_ZH: Record<string, string> = {
  create: "新建", update: "修改", move: "换日历", delete: "删除", delete_duplicate: "删重复",
};

export function approvalText(preview: any, opts: { allowConflicts?: boolean } = {}) {
  const counts = countWrites(preview);
  const parts = Object.entries(counts).map(([k, v]) => `${ACTION_ZH[k] ?? k} ${v}`);
  const cals = touchedCalendars(preview);
  const sample = (preview.ops ?? [])
    .filter((o: any) => WRITE_ACTIONS.has(o.action))
    .slice(0, 4)
    .map((o: any) => `${ACTION_ZH[o.action] ?? o.action}「${o.title}」${String(o.start ?? "").slice(11, 16)}`)
    .join("；");
  let description = `写入日历：${parts.join("、")}。涉及：${cals.join("、")}。${sample}`;
  if (opts.allowConflicts) description += "。⚠ 允许与已有事件时间重叠";
  if (description.length > 500) description = description.slice(0, 497) + "…";
  const title = `Nous：${preview.date ?? ""} 写入 ${Object.values(counts).reduce((a, b) => a + b, 0)} 项`.slice(0, 80);
  return { title, description };
}

export type ApplyDecision =
  | { kind: "block"; reason: string }
  | { kind: "approve"; title: string; description: string };

/**
 * Decide what to do before `nous_plan_apply` runs, given a fresh preview computed by the plugin.
 * Blocks: unattended runs, stale/wrong hash, nothing to write, calendars outside the pilot allow-list.
 */
export function decideApply(input: {
  preview: any;
  confirm: string;
  trigger?: string;
  allowedCalendars?: string[];
  allowConflicts?: boolean;
}): ApplyDecision {
  const { preview, confirm, trigger, allowedCalendars, allowConflicts } = input;
  if (trigger && trigger !== "user") {
    return { kind: "block", reason: `calendar writes need a person; this run was started by "${trigger}". Send a draft instead.` };
  }
  if (!preview || preview.ok === false) {
    return { kind: "block", reason: `preview failed: ${preview?.error?.message ?? preview?.message ?? "unknown error"}` };
  }
  if (preview.preview_hash !== confirm) {
    return { kind: "block", reason: "calendar or plan changed since the preview the user saw (hash mismatch). Run nous_plan_preview again and show it." };
  }
  if (Object.keys(countWrites(preview)).length === 0) {
    return { kind: "block", reason: "nothing to write; the calendar already matches the plan." };
  }
  if (allowedCalendars && allowedCalendars.length) {
    const outside = touchedCalendars(preview).filter((c) => !allowedCalendars.includes(c));
    if (outside.length) {
      return { kind: "block", reason: `pilot only allows writes to ${allowedCalendars.join(", ")}; this plan would change ${outside.join(", ")}.` };
    }
  }
  return { kind: "approve", ...approvalText(preview, { allowConflicts }) };
}

const GUARDED_SHELL = [
  /\bnous\b[^\n;&|]*\bplan\s+apply\b/,
  /\bnous\b[^\n;&|]*\bcal\s+(allow|setup)\b/,
  /NousCalendarHelper/,
  /calendar-policy\.json/,
];

/** True when a shell command would bypass the plugin's approval (direct writes or policy changes). */
export function isGuardedShell(command: unknown): boolean {
  const text = Array.isArray(command) ? command.join(" ") : typeof command === "string" ? command : "";
  const flat = text.replace(/["'\\]/g, "").replace(/\s+/g, " ");
  return GUARDED_SHELL.some((re) => re.test(flat));
}

/**
 * True when a tool call's parameters mention one of the guarded directories (the Nous checkout and the
 * profile dir), in absolute, `~/` or `$HOME/` form. Used to keep shell and file tools away from them, so
 * the profile changes only through nous_profile_apply. Best effort: it reads text, not shell semantics.
 */
export function mentionsGuardedPath(params: unknown, guarded: string[], home = ""): boolean {
  if (!guarded.length) return false;
  let text: string;
  try {
    text = typeof params === "string" ? params : JSON.stringify(params ?? "");
  } catch {
    return false;
  }
  const flat = text.replace(/["'\\]/g, "").replace(/\/{2,}/g, "/");
  for (const raw of guarded) {
    const p = raw.replace(/\/+$/, "");
    if (!p) continue;
    const forms = [p];
    if (home && p.startsWith(home + "/")) {
      const rest = p.slice(home.length);
      forms.push("~" + rest, "$HOME" + rest, "${HOME}" + rest);
    }
    if (forms.some((f) => flat.includes(f))) return true;
  }
  return false;
}
