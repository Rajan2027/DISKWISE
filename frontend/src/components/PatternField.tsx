import { useId } from "react";
import { checkPattern, EXAMPLE_FILE, EXAMPLE_PATTERN } from "../lib/pattern";

const input = "mt-1 block w-full rounded border bg-ink px-2 py-1.5 font-mono text-sm";

/** Text field for a file-name grouping regex, with an example, the rule that every file must match, and a live check. */
export default function PatternField({ label, value, onChange, optionalDefault, sampleName }: {
  label: string; value: string; onChange: (v: string) => void; optionalDefault?: string; sampleName?: string;
}) {
  const id = useId();
  const check = checkPattern(value, sampleName);
  const bad = check.state === "bad";
  const describedBy = `${id}-help ${id}-status`;
  return (
    <div className="text-sm text-slate-300">
      <label htmlFor={id} className="block">{label}</label>
      <input id={id} className={`${input} ${bad ? "border-red-400" : "border-line"}`} value={value} maxLength={200} spellCheck={false} autoComplete="off" autoCapitalize="off"
        placeholder={optionalDefault ? `Leave empty to use ${optionalDefault}` : `e.g. ${EXAMPLE_PATTERN}`} aria-invalid={bad} aria-describedby={describedBy} onChange={(e) => onChange(e.target.value)} />
      <p id={`${id}-help`} className="mt-1 text-xs text-mute">
        Put brackets around the part of the file name that names the group. <code>{EXAMPLE_PATTERN}</code> turns <code>{EXAMPLE_FILE}</code> into the group <code>planet101</code>.
        Every file name in the data must match, otherwise the run stops with an error naming the files that did not.
      </p>
      <p id={`${id}-status`} className={`mt-1 text-xs ${bad ? "text-red-300" : "text-mute"}`} role={bad ? "alert" : undefined} aria-live="polite">
        {check.state === "empty" ? (optionalDefault ? `Using the default ${optionalDefault}.` : "Enter a pattern.")
          : check.state === "bad" || check.state === "unknown" ? check.message
          : <>{check.example ? <>Your pattern puts <code>{sampleName ?? EXAMPLE_FILE}</code> in the group <code>{check.example}</code>.</> : <>Your pattern does not match <code>{sampleName ?? EXAMPLE_FILE}</code> (fine if your files are named differently).</>}{check.warning ? ` ${check.warning}` : ""}</>}
      </p>
    </div>
  );
}
