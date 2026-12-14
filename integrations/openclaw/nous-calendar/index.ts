// nous-calendar: guarded Apple Calendar tools for OpenClaw, backed by the Nous CLI.
//   nous_calendar_read  read-only (events / free / history / calendars / policy)
//   nous_plan_preview   save a plan and show what would change (no writes)
//   nous_plan_apply     write the previewed plan; ALWAYS asks a person first
//   nous_profile_read     read the user's profile files (Nous context/)
//   nous_profile_propose  stage a profile change and show the diff (no writes)
//   nous_profile_apply    write a staged profile change; ALWAYS asks a person first
// Also blocks shell commands that would bypass the approval (bin/nous plan apply, cal allow/setup, the helper),
// and any other tool call that names the Nous checkout or the profile dir.
import { homedir } from "node:os";
import { definePluginEntry } from "openclaw/plugin-sdk/plugin-entry";
import { jsonResult } from "openclaw/plugin-sdk/tool-results";
import { decideApply, isGuardedShell, mentionsGuardedPath, PolicyError, readArgs, checkPlanId } from "./src/policy.ts";
import { guardedPaths, preview, planPath, readConfig, runNous, savePlan, type NousConfig } from "./src/nous.ts";
import {
  applyProposal, checkFile, decideProfileApply, loadProposal, PROFILE_FILES, propose, readProfileFile, USER_MD_MAX_CHARS,
} from "./src/profile.ts";

const OWN_TOOLS = new Set([
  "nous_calendar_read", "nous_plan_preview", "nous_plan_apply",
  "nous_profile_read", "nous_profile_propose", "nous_profile_apply",
]);

const PROFILE_READ_SCHEMA = {
  type: "object",
  additionalProperties: false,
  required: ["file"],
  properties: {
    file: { type: "string", enum: [...PROFILE_FILES], description: "USER.md is already in your context; read the others only when the task needs them" },
  },
};

const PROFILE_PROPOSE_SCHEMA = {
  type: "object",
  additionalProperties: false,
  required: ["file", "reason"],
  properties: {
    file: { type: "string", enum: [...PROFILE_FILES] },
    reason: { type: "string", description: "one line: what the user said or confirmed that justifies this change" },
    edits: {
      type: "array",
      description: "exact-text replacements; each old must occur exactly once. Prefer this over content.",
      items: {
        type: "object",
        additionalProperties: false,
        required: ["old", "new"],
        properties: { old: { type: "string" }, new: { type: "string" } },
      },
    },
    content: { type: "string", description: `full new file text (only for new files or rewrites). USER.md max ${USER_MD_MAX_CHARS} chars, written as directives` },
  },
};

const PROFILE_APPLY_SCHEMA = {
  type: "object",
  additionalProperties: false,
  required: ["proposal_id"],
  properties: { proposal_id: { type: "string", description: "from nous_profile_propose, after the user said yes to that diff" } },
};

function needProfile(c: NousConfig): string {
  if (!c.profileDir) throw new Error("profile tools are off: set plugins.entries.nous-calendar.config.profileDir");
  return c.profileDir;
}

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

    api.registerTool(
      () => ({
        name: "nous_profile_read",
        label: "Profile (read)",
        description: "Read one of the user's profile files (Nous context/). Never changes anything.",
        parameters: PROFILE_READ_SCHEMA,
        execute: async (_id: string, params: Record<string, unknown>) => {
          try {
            const c = cfg();
            const file = checkFile(params.file);
            const text = await readProfileFile(needProfile(c), file);
            return jsonResult({ ok: true, file, exists: text.length > 0, content: text });
          } catch (e) {
            return fail(e);
          }
        },
      }),
      { name: "nous_profile_read" },
    );

    api.registerTool(
      () => ({
        name: "nous_profile_propose",
        label: "Profile change (propose)",
        description: "Stage a change to the user's profile and return the exact diff. Never writes. Show the diff, then apply only after the user says yes.",
        parameters: PROFILE_PROPOSE_SCHEMA,
        execute: async (_id: string, params: Record<string, unknown>) => {
          try {
            const c = cfg();
            const { proposal, diff } = await propose({
              profileDir: needProfile(c), dataDir: c.dataDir,
              file: params.file, reason: params.reason, content: params.content, edits: params.edits,
            });
            return jsonResult({ ok: true, proposal_id: proposal.proposal_id, file: proposal.file, diff, chars: proposal.new_content.length });
          } catch (e) {
            return fail(e);
          }
        },
      }),
      { name: "nous_profile_propose" },
    );

    api.registerTool(
      () => ({
        name: "nous_profile_apply",
        label: "Profile change (apply)",
        description: "Write a proposed profile change after the user agreed to its diff. A person must approve each call.",
        parameters: PROFILE_APPLY_SCHEMA,
        execute: async (_id: string, params: Record<string, unknown>) => {
          try {
            const c = cfg();
            return jsonResult(await applyProposal({ profileDir: needProfile(c), dataDir: c.dataDir, proposalId: params.proposal_id }));
          } catch (e) {
            return fail(e);
          }
        },
      }),
      { name: "nous_profile_apply" },
    );

    api.on("before_tool_call", async (event: any, ctx: any) => {
      const name = String(event.toolName ?? "");
      // 1) Any other tool (shell, file edit, patch…) that names the Nous checkout or the profile dir.
      if (!OWN_TOOLS.has(name)) {
        let c: NousConfig | undefined;
        try { c = cfg(); } catch { c = undefined; }
        if (c && mentionsGuardedPath(event.params, guardedPaths(c), homedir())) {
          return { block: true, blockReason: "The user's profile and the Nous checkout are changed only through the nous_profile_* / nous_plan_* tools (which ask the user). Read the profile with nous_profile_read; propose changes with nous_profile_propose." };
        }
      }
      // 2) Shell commands that would skip the calendar approval (Codex native Bash arrives as "exec").
      if (name === "exec" || name === "bash" || name === "process") {
        if (isGuardedShell(event.params?.command ?? event.params?.cmd ?? event.params?.input)) {
          return { block: true, blockReason: "Calendar writes and Nous policy changes must go through nous_plan_apply (which asks the user). Do not call bin/nous plan apply / cal allow / cal setup or the helper from the shell." };
        }
        return;
      }
      // 3) Profile writes: decide from the stored proposal and the file as it is now.
      if (name === "nous_profile_apply") {
        try {
          const c = cfg();
          const dir = needProfile(c);
          const proposal = await loadProposal(c.dataDir, event.params?.proposal_id);
          const current = proposal ? await readProfileFile(dir, proposal.file) : "";
          const d = decideProfileApply({ proposal, current, trigger: ctx?.trigger });
          if (d.kind === "block") return { block: true, blockReason: d.reason };
          return {
            requireApproval: {
              title: d.title, description: d.description, severity: "warning",
              allowedDecisions: ["allow-once", "deny"], timeoutMs: 10 * 60_000,
            },
          };
        } catch (e) {
          return { block: true, blockReason: `nous-calendar: ${e instanceof Error ? e.message : String(e)}` };
        }
      }
      if (name !== "nous_plan_apply") return;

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
