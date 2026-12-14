// Guarded edits of the user's profile (Nous `context/`), which OpenClaw loads as USER.md via sharedUserDir.
// The agent can read and propose; only nous_profile_apply writes, and only after a person approves.
// No OpenClaw imports here, so it can be unit-tested with `node --test`.
import { createHash, randomBytes } from "node:crypto";
import { mkdir, readFile, rename, writeFile } from "node:fs/promises";
import { join } from "node:path";
import { PolicyError } from "./policy.ts";

export const PROFILE_FILES = [
  "USER.md", "profile.md", "goals.md", "preferences.md", "routines.md", "constraints.md", "finance.md",
] as const;

/** OpenClaw's fixed bootstrap cap for USER.md. Other files get a generous sanity limit. */
export const USER_MD_MAX_CHARS = 4000;
const OTHER_MAX_CHARS = 20_000;
const PROPOSAL_ID = /^[0-9a-f]{12}$/;

export const sha = (s: string) => createHash("sha256").update(s, "utf8").digest("hex");

export function checkFile(name: unknown): string {
  if (typeof name !== "string" || !(PROFILE_FILES as readonly string[]).includes(name)) {
    throw new PolicyError(`file must be one of ${PROFILE_FILES.join(", ")}`);
  }
  return name;
}

export function checkProposalId(id: unknown): string {
  if (typeof id !== "string" || !PROPOSAL_ID.test(id)) throw new PolicyError("proposal_id must be 12 hex characters");
  return id;
}

export function validateContent(file: string, content: unknown): string {
  if (typeof content !== "string" || !content.trim()) throw new PolicyError("new content must be non-empty text");
  if (content.includes("\u0000")) throw new PolicyError("content must not contain NUL characters");
  const max = file === "USER.md" ? USER_MD_MAX_CHARS : OTHER_MAX_CHARS;
  if (content.length > max) {
    throw new PolicyError(`${file} would be ${content.length} characters; the limit is ${max}${file === "USER.md" ? " (OpenClaw truncates USER.md beyond this)" : ""}`);
  }
  return content.endsWith("\n") ? content : content + "\n";
}

export type Edit = { old: string; new: string };

/** Apply exact-text replacements; each `old` must occur exactly once in the current text. */
export function applyEdits(base: string, edits: unknown): string {
  if (!Array.isArray(edits) || edits.length === 0 || edits.length > 30) throw new PolicyError("edits must be a list of 1–30 {old, new}");
  let text = base;
  for (const e of edits as Edit[]) {
    if (!e || typeof e.old !== "string" || typeof e.new !== "string" || !e.old) throw new PolicyError("each edit needs a non-empty old and a new string");
    const n = text.split(e.old).length - 1;
    if (n !== 1) throw new PolicyError(`edit target must occur exactly once (found ${n}): ${e.old.slice(0, 60)}`);
    text = text.replace(e.old, () => e.new);
  }
  return text;
}

/** Minimal line diff (LCS) for small Markdown files: lines prefixed "  ", "- " or "+ ". */
export function lineDiff(a: string, b: string): string[] {
  const x = a.replace(/\n$/, "").split("\n");
  const y = b.replace(/\n$/, "").split("\n");
  const m = x.length, n = y.length;
  const L = Array.from({ length: m + 1 }, () => new Array<number>(n + 1).fill(0));
  for (let i = m - 1; i >= 0; i--) for (let j = n - 1; j >= 0; j--) {
    L[i][j] = x[i] === y[j] ? L[i + 1][j + 1] + 1 : Math.max(L[i + 1][j], L[i][j + 1]);
  }
  const out: string[] = [];
  let i = 0, j = 0;
  while (i < m && j < n) {
    if (x[i] === y[j]) { out.push(`  ${x[i]}`); i++; j++; }
    else if (L[i + 1][j] >= L[i][j + 1]) out.push(`- ${x[i++]}`);
    else out.push(`+ ${y[j++]}`);
  }
  while (i < m) out.push(`- ${x[i++]}`);
  while (j < n) out.push(`+ ${y[j++]}`);
  return out;
}

/** Only the changed lines, for the approval prompt and the chat preview. */
export function changedLines(a: string, b: string): string[] {
  return lineDiff(a, b).filter((l) => l.startsWith("- ") || l.startsWith("+ "));
}

export interface Proposal {
  proposal_id: string;
  file: string;
  reason: string;
  base_hash: string;
  new_hash: string;
  new_content: string;
  created_at: string;
}

export type ProfileDecision =
  | { kind: "block"; reason: string }
  | { kind: "approve"; title: string; description: string };

/** Decide before nous_profile_apply runs, from the stored proposal and the file as it is now. */
export function decideProfileApply(input: { proposal: Proposal | undefined; current: string; trigger?: string }): ProfileDecision {
  const { proposal, current, trigger } = input;
  if (trigger && trigger !== "user") {
    return { kind: "block", reason: `profile changes need a person; this run was started by "${trigger}". Propose only.` };
  }
  if (!proposal) return { kind: "block", reason: "no such proposal; call nous_profile_propose first and show the diff." };
  if (sha(current) !== proposal.base_hash) {
    return { kind: "block", reason: `${proposal.file} changed since this proposal was made. Propose again from the current file.` };
  }
  if (proposal.new_hash === proposal.base_hash) return { kind: "block", reason: "nothing to change." };
  const lines = changedLines(current, proposal.new_content);
  let description = `${proposal.reason ? proposal.reason + "\n" : ""}${lines.join("\n")}`;
  if (description.length > 600) description = description.slice(0, 560) + `\n…（共 ${lines.length} 行改动）`;
  return { kind: "approve", title: `Nous：修改画像 ${proposal.file}`.slice(0, 80), description };
}

// ---- file operations (paths are fixed: profileDir/<allow-listed name>, dataDir/profile/…) ----

export async function readProfileFile(profileDir: string, file: string): Promise<string> {
  try {
    return await readFile(join(profileDir, checkFile(file)), "utf8");
  } catch (e: any) {
    if (e?.code === "ENOENT") return "";
    throw e;
  }
}

const proposalPath = (dataDir: string, id: string) => join(dataDir, "profile", "proposals", `${checkProposalId(id)}.json`);

export async function propose(opts: {
  profileDir: string; dataDir: string; file: unknown; reason?: unknown; content?: unknown; edits?: unknown;
}): Promise<{ proposal: Proposal; diff: string[] }> {
  const file = checkFile(opts.file);
  if ((opts.content === undefined) === (opts.edits === undefined)) throw new PolicyError("give exactly one of content or edits");
  const current = await readProfileFile(opts.profileDir, file);
  const next = validateContent(file, opts.content !== undefined ? opts.content : applyEdits(current, opts.edits));
  if (next === current) throw new PolicyError("the proposal does not change the file");
  const reason = typeof opts.reason === "string" ? opts.reason.slice(0, 200) : "";
  const proposal: Proposal = {
    proposal_id: randomBytes(6).toString("hex"),
    file, reason,
    base_hash: sha(current), new_hash: sha(next), new_content: next,
    created_at: new Date().toISOString(),
  };
  await mkdir(join(opts.dataDir, "profile", "proposals"), { recursive: true, mode: 0o700 });
  await writeFile(proposalPath(opts.dataDir, proposal.proposal_id), JSON.stringify(proposal, null, 2) + "\n", { mode: 0o600 });
  return { proposal, diff: changedLines(current, next) };
}

export async function loadProposal(dataDir: string, id: unknown): Promise<Proposal | undefined> {
  try {
    return JSON.parse(await readFile(proposalPath(dataDir, checkProposalId(id)), "utf8"));
  } catch (e: any) {
    if (e?.code === "ENOENT") return undefined;
    throw e;
  }
}

/** Write an approved proposal: re-check the base, back up, atomic replace, read back. */
export async function applyProposal(opts: { profileDir: string; dataDir: string; proposalId: unknown }) {
  const proposal = await loadProposal(opts.dataDir, opts.proposalId);
  if (!proposal) throw new PolicyError("no such proposal");
  const file = checkFile(proposal.file);
  const target = join(opts.profileDir, file);
  const current = await readProfileFile(opts.profileDir, file);
  if (sha(current) !== proposal.base_hash) throw new PolicyError(`${file} changed since the proposal; nothing written`);
  const stamp = new Date().toISOString().replace(/[:.]/g, "-");
  const historyDir = join(opts.dataDir, "profile", "history");
  await mkdir(historyDir, { recursive: true, mode: 0o700 });
  const backup = join(historyDir, `${file}.${stamp}.bak`);
  await writeFile(backup, current, { mode: 0o600 });
  const tmp = `${target}.nous-tmp-${proposal.proposal_id}`;
  await writeFile(tmp, proposal.new_content, { mode: 0o644 });
  await rename(tmp, target);
  const after = await readProfileFile(opts.profileDir, file);
  const ok = sha(after) === proposal.new_hash;
  await rename(proposalPath(opts.dataDir, proposal.proposal_id), join(historyDir, `${proposal.proposal_id}.applied.json`));
  return { ok, file, backup, verification: { ok, hash: sha(after).slice(0, 12) } };
}
