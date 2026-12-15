import { useRef, useState } from "react";
import { Upload } from "lucide-react";

export const FITS_EXTENSIONS = [".fits", ".fit", ".fts"];

/** Drop target and file picker for FITS files. Reports the chosen files; validation and upload are the caller's job. */
export function FileDropzone({ onFiles, disabled = false, hint }: { onFiles: (files: File[]) => void; disabled?: boolean; hint?: string }) {
  const input = useRef<HTMLInputElement>(null);
  const [dragging, setDragging] = useState(false);
  const open = () => { if (!disabled) input.current?.click(); };
  return (
    <div className="dw-dropzone" data-dragging={dragging || undefined} aria-disabled={disabled || undefined} role="button" tabIndex={disabled ? -1 : 0}
      onClick={open} onKeyDown={(e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); open(); } }}
      onDragOver={(e) => { e.preventDefault(); if (!disabled) setDragging(true); }} onDragLeave={() => setDragging(false)}
      onDrop={(e) => { e.preventDefault(); setDragging(false); if (!disabled) onFiles(Array.from(e.dataTransfer.files)); }}>
      <input ref={input} type="file" multiple accept={FITS_EXTENSIONS.join(",")} className="hidden" tabIndex={-1}
        onClick={(e) => e.stopPropagation()} onChange={(e) => { if (e.target.files) onFiles(Array.from(e.target.files)); e.currentTarget.value = ""; }} />
      <Upload className="h-5 w-5" aria-hidden="true" />
      <span className="dw-dropzone-title">Drop FITS files here, or click to choose</span>
      <span className="dw-dropzone-hint">{hint ?? "Files are validated by the server before they are stored."}</span>
    </div>
  );
}
