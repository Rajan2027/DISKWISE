export const EXAMPLE_PATTERN = "^(planet\\d+)_";
export const EXAMPLE_FILE = "planet101_00972_1250.fits";

export type PatternCheck =
  | { state: "empty" }
  | { state: "ok"; groups: number; example: string | null; warning?: string }
  | { state: "bad"; message: string };

/** Quick browser-side check of a grouping regex. The server stays the authority (it uses Python's `regex`),
 *  so anything the browser cannot parse is reported as "unknown" rather than blocked. */
export function checkPattern(pattern: string, sampleName = EXAMPLE_FILE): PatternCheck | { state: "unknown"; message: string } {
  if (!pattern.trim()) return { state: "empty" };
  if (pattern.length > 200) return { state: "bad", message: "Use at most 200 characters." };
  let rx: RegExp;
  try { rx = new RegExp(pattern); }
  catch (e) { return { state: "unknown", message: `The browser could not parse this pattern (${(e as Error).message}). The server will check it when you submit.` }; }
  const groups = (new RegExp(`${pattern}|`).exec("") ?? []).length - 1;
  if (groups < 1) return { state: "bad", message: "Put brackets around the part of the file name that identifies the group, for example ^(planet\\d+)_" };
  const m = rx.exec(sampleName);
  return { state: "ok", groups, example: m && m.index === 0 ? m[1] ?? null : null,
    warning: groups > 1 ? "Only the first bracketed part is used to form groups." : undefined };
}
