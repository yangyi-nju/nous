// Runs the Nous CLI (`bin/nous`) as a child process: argv array, no shell.
import { execFile } from "node:child_process";
import { mkdir, writeFile } from "node:fs/promises";
import { dirname, join } from "node:path";
import { checkPlanId } from "./policy.ts";

export interface NousConfig {
  nousBin: string;
  dataDir: string;
  allowedCalendars?: string[];
  timeoutMs?: number;
  /** The user's profile directory (Nous `context/`), loaded by OpenClaw via agents.entries.*.sharedUserDir. */
  profileDir?: string;
}

export interface NousResult {
  exitCode: number;
  json: any;
  stderr: string;
}

export function readConfig(raw: Record<string, unknown> | undefined): NousConfig {
  const cfg = raw ?? {};
  if (typeof cfg.nousBin !== "string" || !cfg.nousBin.startsWith("/")) {
    throw new Error("nous-calendar: set plugins.entries.nous-calendar.config.nousBin to the absolute path of bin/nous");
  }
  if (typeof cfg.dataDir !== "string" || !cfg.dataDir.startsWith("/")) {
    throw new Error("nous-calendar: set plugins.entries.nous-calendar.config.dataDir to an absolute directory");
  }
  const allowed = Array.isArray(cfg.allowedCalendars) ? cfg.allowedCalendars.map(String) : undefined;
  const timeoutMs = typeof cfg.timeoutMs === "number" ? cfg.timeoutMs : 60_000;
  let profileDir: string | undefined;
  if (cfg.profileDir !== undefined) {
    if (typeof cfg.profileDir !== "string" || !cfg.profileDir.startsWith("/")) {
      throw new Error("nous-calendar: profileDir must be an absolute directory");
    }
    profileDir = cfg.profileDir.replace(/\/+$/, "");
  }
  return { nousBin: cfg.nousBin, dataDir: cfg.dataDir, allowedCalendars: allowed, timeoutMs, profileDir };
}

/** Directories only this plugin may touch: the Nous checkout (<root>/bin/nous) and the profile dir. */
export function guardedPaths(cfg: NousConfig): string[] {
  const root = dirname(dirname(cfg.nousBin));
  return [...new Set([root, ...(cfg.profileDir ? [cfg.profileDir] : [])])].filter((p) => p.length > 1);
}

export function runNous(cfg: NousConfig, args: string[]): Promise<NousResult> {
  const env = {
    ...process.env,
    // launchd gives a minimal PATH; bin/nous needs a Python >= 3.10 (Homebrew) first.
    PATH: `/opt/homebrew/bin:/usr/local/bin:${process.env.PATH ?? "/usr/bin:/bin"}`,
    NOUS_DATA_DIR: cfg.dataDir,
  };
  return new Promise((resolve) => {
    execFile(cfg.nousBin, args, { env, timeout: cfg.timeoutMs, maxBuffer: 8 * 1024 * 1024 }, (err, stdout, stderr) => {
      const exitCode = err ? (typeof (err as any).code === "number" ? (err as any).code : 99) : 0;
      let json: any;
      try {
        json = JSON.parse(stdout);
      } catch {
        json = { ok: false, error: { code: "bad_output", message: (stderr || stdout || String(err ?? "")).slice(0, 500) } };
      }
      resolve({ exitCode, json, stderr: stderr.slice(0, 2000) });
    });
  });
}

export function planPath(cfg: NousConfig, planId: string): string {
  return join(cfg.dataDir, "plans", `${checkPlanId(planId)}.json`);
}

export async function savePlan(cfg: NousConfig, plan: Record<string, unknown>): Promise<string> {
  const path = planPath(cfg, plan.plan_id as string);
  await mkdir(join(cfg.dataDir, "plans"), { recursive: true });
  await writeFile(path, JSON.stringify(plan, null, 2) + "\n", { mode: 0o600 });
  return path;
}

export function preview(cfg: NousConfig, planId: string) {
  return runNous(cfg, ["plan", "preview", planPath(cfg, planId)]);
}
