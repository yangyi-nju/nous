// nous-calendar: guarded Apple Calendar tools for OpenClaw, backed by the Nous CLI.
//   nous_calendar_read  read-only (events / free / history / calendars / policy)
//   nous_plan_preview   save a plan and show what would change (no writes)
//   nous_plan_apply     write the previewed plan; ALWAYS asks a person first
// Also blocks shell commands that would bypass the approval (bin/nous plan apply, cal allow/setup, the helper).
import { definePluginEntry } from "openclaw/plugin-sdk/plugin-entry";
import { jsonResult } from "openclaw/plugin-sdk/tool-results";
import { decideApply, isGuardedShell, PolicyError, readArgs, checkPlanId } from "./src/policy.ts";
import { preview, planPath, readConfig, runNous, savePlan } from "./src/nous.ts";

const READ_SCHEMA = {
  type: "object",
  additionalProperties: false,
  required: ["command"],
  properties: {
    command: { type: "string", enum: ["time", "events", "free", "history", "calendars", "policy", "pull"],
      description: "time: current date/weekday/timezone (always first). pull: rebuild the day's existing Nous plan from the calendar (adopts edits made in Calendar.app) and save it; then edit that plan and preview it." },
    date: { type: "string", description: "today | tomorrow | yesterday | YYYY-MM-DD (events, free, pull)" },
    days: { type: "integer", minimum: 1, maximum: 366, description: "events: number of days; history: look-back days" },
    remaining: { type: "boolean", description: "events: only what is still ahead today" },
    calendar: { type: "string", description: "events/history: limit to one calendar title" },
    query: { type: "string", description: "history: phrase to find similar past events (reuse their titles)" },
    day_start: { type: "string", description: "free: HH:MM, default 08:00" },
    day_end: { type: "string", description: "free: HH:MM, default 23:00" },
    min: { type: "integer", minimum: 5, maximum: 600, description: "free: minimum slot minutes, default 15" },
    after_now: { type: "boolean", description: "free: only slots after now" },
    plan_id: { type: "string", description: "pull: plan_id to use (default: the date)" },
    tz: { type: "string", description: "IANA time zone, e.g. Asia/Shanghai, when the user names one" },
  },
};

const PREVIEW_SCHEMA = {
  type: "object",
  additionalProperties: false,
  required: ["plan"],
  properties: {
    // Spell out every field: OpenClaw treats an object schema without `properties` as "no keys allowed".
    plan: {
      type: "object",
      description: "Nous day plan; see the daily-planning skill. plan_id = the date unless editing a pulled plan.",
      additionalProperties: false,
      required: ["plan_id", "date", "timezone", "blocks"],
      properties: {
        plan_id: { type: "string", description: "[A-Za-z0-9._-], usually the date" },
        date: { type: "string", description: "YYYY-MM-DD" },
        timezone: { type: "string", description: "IANA time zone, e.g. Asia/Shanghai" },
        calendar: { type: "string", description: "default calendar title for blocks without one" },
        allow_past: { type: "boolean", description: "only if the user wants ended blocks changed" },
        blocks: {
          type: "array",
          items: {
            type: "object",
            additionalProperties: false,
            required: ["key", "title", "start", "end"],
            properties: {
              key: { type: "string", description: "stable id within the plan, e.g. ielts" },
              title: { type: "string" },
              start: { type: "string", description: "HH:MM" },
              end: { type: "string", description: "HH:MM" },
              calendar: { type: "string" },
              notes: { type: "string" },
              location: { type: "string" },
              tag: { type: "string", description: "research, english, fitness, meal, rest, free, …" },
            },
          },
        },
      },
    },
  },
};

const APPLY_SCHEMA = {
  type: "object",
  additionalProperties: false,
  required: ["plan_id", "confirm"],
  properties: {
    plan_id: { type: "string", description: "plan_id of a plan saved by nous_plan_preview" },
    confirm: { type: "string", description: "preview_hash from the preview the user saw" },
    allow_conflicts: { type: "boolean", description: "only if the user explicitly accepted overlaps" },
  },
};

function fail(error: unknown) {
  const message = error instanceof Error ? error.message : String(error);
  return jsonResult({ ok: false, error: { code: error instanceof PolicyError ? "invalid_input" : "plugin_error", message } });
}

export default definePluginEntry({
  id: "nous-calendar",
  name: "Nous Calendar",
  description: "Guarded Apple Calendar planning (preview, approval, verified writes) via the Nous CLI",
  register(api) {
    const cfg = () => readConfig(api.pluginConfig);

    api.registerTool(
      () => ({
        name: "nous_calendar_read",
        label: "Calendar (read)",
        description: "Read Apple Calendar through Nous: current time, events, free slots, naming history, calendars, write policy, and pull (rebuild a day's plan file). Never changes the calendar.",
        parameters: READ_SCHEMA,
        execute: async (_id: string, params: Record<string, unknown>) => {
          try {
            const r = await runNous(cfg(), readArgs(params));
            return jsonResult(r.json);
          } catch (e) {
            return fail(e);
          }
        },
      }),
      { name: "nous_calendar_read" },
    );

    api.registerTool(
      () => ({
        name: "nous_plan_preview",
        label: "Plan preview",
        description: "Save a day plan and preview exactly what would change in the calendar. Never writes. Show the result and preview_hash to the user.",
        parameters: PREVIEW_SCHEMA,
        execute: async (_id: string, params: Record<string, unknown>) => {
          try {
            const plan = params.plan as Record<string, unknown>;
            checkPlanId(plan?.plan_id);
            const c = cfg();
            await savePlan(c, plan);
            const r = await preview(c, plan.plan_id as string);
            return jsonResult(r.json);
          } catch (e) {
            return fail(e);
          }
        },
      }),
      { name: "nous_plan_preview" },
    );

    api.registerTool(
      () => ({
        name: "nous_plan_apply",
        label: "Plan apply",
        description: "Write a previewed plan to the calendar after the user confirmed it. A person must approve each call.",
        parameters: APPLY_SCHEMA,
        execute: async (_id: string, params: Record<string, unknown>) => {
          try {
            const c = cfg();
            const args = ["plan", "apply", planPath(c, checkPlanId(params.plan_id)), "--confirm", String(params.confirm)];
            if (params.allow_conflicts === true) args.push("--allow-conflicts");
            const r = await runNous(c, args);
            return jsonResult(r.json);
          } catch (e) {
            return fail(e);
          }
        },
      }),
      { name: "nous_plan_apply" },
    );

    api.on("before_tool_call", async (event: any, ctx: any) => {
      // 1) Shell commands that would skip this approval (Codex native Bash arrives as "exec").
      if (event.toolName === "exec" || event.toolName === "bash" || event.toolName === "process") {
        if (isGuardedShell(event.params?.command ?? event.params?.cmd ?? event.params?.input)) {
          return { block: true, blockReason: "Calendar writes and Nous policy changes must go through nous_plan_apply (which asks the user). Do not call bin/nous plan apply / cal allow / cal setup or the helper from the shell." };
        }
        return;
      }
      if (event.toolName !== "nous_plan_apply") return;

      // 2) Recompute the preview ourselves; never trust the model's description of the change.
      try {
        const c = cfg();
        const planId = checkPlanId(event.params?.plan_id);
        const pv = await preview(c, planId);
        const decision = decideApply({
          preview: pv.json,
          confirm: String(event.params?.confirm ?? ""),
          trigger: ctx?.trigger,
          allowedCalendars: c.allowedCalendars,
          allowConflicts: event.params?.allow_conflicts === true,
        });
        if (decision.kind === "block") return { block: true, blockReason: decision.reason };
        return {
          requireApproval: {
            title: decision.title,
            description: decision.description,
            severity: "warning",
            allowedDecisions: ["allow-once", "deny"],
            timeoutMs: 10 * 60_000,
          },
        };
      } catch (e) {
        return { block: true, blockReason: `nous-calendar: ${e instanceof Error ? e.message : String(e)}` };
      }
    });
  },
});
