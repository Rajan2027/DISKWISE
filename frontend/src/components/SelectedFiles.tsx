import { Button, fmtBytes } from "./ui";

/** Files chosen but not yet sent: count, total size, and a per-file Remove. */
export function SelectedFiles({ files, onRemove, onClear, disabled = false }: { files: File[]; onRemove: (index: number) => void; onClear: () => void; disabled?: boolean }) {
  if (!files.length) return null;
  return (
    <div className="mt-3 text-sm">
      <div className="flex items-center justify-between gap-2">
        <span className="font-medium">{files.length} {files.length === 1 ? "file" : "files"} · <span className="font-mono">{fmtBytes(files.reduce((n, f) => n + f.size, 0))}</span></span>
        <Button type="button" variant="ghost" onClick={onClear} disabled={disabled}>Clear all</Button>
      </div>
      <ul className="mt-2 max-h-40 divide-y divide-line overflow-y-auto rounded border border-line">{files.map((f, i) => (
        <li key={`${f.name}-${f.lastModified}-${i}`} className="flex items-center justify-between gap-2 px-3 py-1">
          <span className="min-w-0 truncate">{f.name}</span>
          <span className="flex shrink-0 items-center gap-2 text-mute"><span className="font-mono text-xs">{fmtBytes(f.size)}</span>
            <Button type="button" variant="ghost" aria-label={`Remove ${f.name}`} onClick={() => onRemove(i)} disabled={disabled}>Remove</Button></span>
        </li>))}</ul>
    </div>
  );
}
