import { useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../services/api";
import type { Dataset, UploadResult } from "../types/api";
import { Badge, Button, Callout, Card, Empty, ErrorNote, LinkButton, PageHeader, ProgressBar, Spinner, TableWrap, fmtDate, useAsync } from "../components/ui";
import { FileDropzone, FITS_EXTENSIONS } from "../components/FileDropzone";
import { SelectedFiles } from "../components/SelectedFiles";

const MAX_FILE_BYTES = 200 * 1024 * 1024;
const MAX_FILES = 200;
const BATCH = 50;                 // stay under the server's per-request file limit
const PAGE_SIZE = 50;
const inp = "mt-1 block w-full rounded border border-line bg-ink px-2 py-1.5 text-sm";
const lab = "block text-sm text-slate-300";
const emptyForm = { name: "", source: "unknown", description: "", provenance: "" };
const outcome = (s: UploadResult["status"]) => (s === "stored" ? "completed" : s === "duplicate" ? "queued" : "failed");

export default function Datasets() {
  const [q, setQ] = useState("");
  const [page, setPage] = useState(0);
  const { data, error, loading, reload } = useAsync(() => api.datasets(q, PAGE_SIZE, page * PAGE_SIZE), [q, page]);
  const [form, setForm] = useState(emptyForm);
  const [selected, setSelected] = useState<File[]>([]);
  const [formErr, setFormErr] = useState<string>();
  const [progress, setProgress] = useState<number | null>(null);
  const [created, setCreated] = useState<Dataset | null>(null);
  const [summary, setSummary] = useState<string>();
  const [uploadResults, setUploadResults] = useState<UploadResult[]>([]);
  const [busy, setBusy] = useState(false);

  const addFiles = (incoming: File[]) => {
    const accepted: File[] = []; const rejected: string[] = [];
    for (const file of incoming) {
      const lower = file.name.toLowerCase();
      if (!FITS_EXTENSIONS.some((ext) => lower.endsWith(ext))) rejected.push(`${file.name}: unsupported extension`);
      else if (file.size === 0) rejected.push(`${file.name}: empty file`);
      else if (file.size > MAX_FILE_BYTES) rejected.push(`${file.name}: exceeds the 200 MB per-file limit`);
      else accepted.push(file);
    }
    setSelected((old) => { const known = new Set(old.map((f) => `${f.name}:${f.size}:${f.lastModified}`)); return [...old, ...accepted.filter((f) => !known.has(`${f.name}:${f.size}:${f.lastModified}`))]; });
    setFormErr(rejected.length ? rejected.join("\n") : undefined);
  };

  const create = async (e: React.FormEvent) => {
    e.preventDefault(); setFormErr(undefined); setUploadResults([]); setCreated(null); setSummary(undefined);
    if (selected.length > MAX_FILES) { setFormErr(`Select no more than ${MAX_FILES} files at a time.`); return; }
    setBusy(true);
    try {
      const dataset = await api.createDataset(form); setCreated(dataset);
      if (selected.length) {
        setProgress(0); const all: UploadResult[] = [];
        for (let i = 0; i < selected.length; i += BATCH) {
          const batch = selected.slice(i, i + BATCH);
          const results = await api.upload(dataset.id, batch, (fraction) => setProgress(Math.min(1, (i + fraction * batch.length) / selected.length)));
          all.push(...results); setUploadResults([...all]);
        }
        setProgress(null);
        const count = (s: UploadResult["status"]) => all.filter((r) => r.status === s).length;
        setSummary(`${count("stored")} stored, ${count("duplicate")} duplicate, ${count("rejected")} rejected.`);
        setSelected([]);
      }
      setForm(emptyForm); reload();
    } catch (err) { setProgress(null); setFormErr((err as Error).message); }
    finally { setBusy(false); }
  };

  const hasRejected = uploadResults.some((r) => r.status === "rejected");
  return (
    <div className="space-y-6">
      <PageHeader title="Datasets" description="Create a dataset, upload FITS files, then open it to preprocess."
        actions={<LinkButton href="#new-dataset">New dataset</LinkButton>} />

      <div className="grid items-start gap-4 xl:grid-cols-[minmax(0,1fr)_26rem]">
        <Card title="All datasets" action={<input aria-label="Search datasets" placeholder="Search by name…" className="w-44 rounded border border-line bg-ink px-2 py-1 text-sm sm:w-56" value={q} onChange={(e) => { setQ(e.target.value); setPage(0); }} />}>
          {loading ? <Spinner /> : error ? <ErrorNote message={error} onRetry={reload} /> : !data || data.items.length === 0
            ? <Empty title={q ? "No matching datasets" : "No datasets yet"} hint={q ? "Try a different name." : "Create one with the form to get started."} />
            : (<>
              <TableWrap label="Datasets">
                <table>
                  <thead><tr><th>Name</th><th>Source</th><th className="num">Images</th><th>Created</th></tr></thead>
                  <tbody>{data.items.map((d) => (
                    <tr key={d.id}><td><Link className="font-medium hover:underline" to={`/datasets/${d.id}`}>{d.name}</Link></td><td><Badge value={d.source} /></td><td className="num">{d.n_images}</td><td className="whitespace-nowrap text-mute">{fmtDate(d.created_at)}</td></tr>))}</tbody>
                </table>
              </TableWrap>
              <nav className="mt-3 flex flex-wrap items-center justify-between gap-2 text-sm text-mute" aria-label="Dataset pages">
                <span>Showing {data.total === 0 ? 0 : page * PAGE_SIZE + 1}–{page * PAGE_SIZE + data.items.length} of {data.total}</span>
                <span className="flex gap-2"><Button variant="ghost" disabled={page === 0} onClick={() => setPage(page - 1)}>Previous</Button><Button variant="ghost" disabled={(page + 1) * PAGE_SIZE >= data.total} onClick={() => setPage(page + 1)}>Next</Button></span>
              </nav></>)}
        </Card>

        <div id="new-dataset" className="scroll-mt-20">
          <Card title="New dataset">
            <form onSubmit={create} className="space-y-4">
              <label className={lab}>Name<input required maxLength={200} className={inp} value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} /></label>
              <label className={lab}>Source<select className={inp} value={form.source} onChange={(e) => setForm({ ...form, source: e.target.value })}><option value="synthetic">Synthetic</option><option value="observed">Observed (real ALMA)</option><option value="unknown">Unknown</option></select></label>
              <label className={lab}>Provenance (where did this data come from?)<input className={inp} placeholder="e.g. ALMA project code, archive URI, simulation details" value={form.provenance} onChange={(e) => setForm({ ...form, provenance: e.target.value })} /></label>

              <div>
                <FileDropzone onFiles={addFiles} disabled={busy} hint={`.fits, .fit, .fts · 200 MB per file · up to ${MAX_FILES} files`} />
                <SelectedFiles files={selected} onClear={() => setSelected([])} onRemove={(i) => setSelected((old) => old.filter((_, j) => j !== i))} disabled={busy} />
              </div>

              {progress !== null && <div className="space-y-1 text-sm"><div className="flex justify-between"><span>Uploading FITS files…</span><span className="font-mono">{Math.round(progress * 100)}%</span></div><ProgressBar value={progress} label="Upload progress" /></div>}
              <Button type="submit" loading={busy}>{busy ? "Creating dataset…" : selected.length ? `Create dataset & upload ${selected.length} ${selected.length === 1 ? "file" : "files"}` : "Create dataset"}</Button>
            </form>

            <div className="mt-4 space-y-3">
              {formErr && <ErrorNote message={formErr} />}
              {created && <Callout tone={hasRejected ? "warn" : "success"} role="status">
                <p>Dataset created: <Link className="text-accent underline underline-offset-2" to={`/datasets/${created.id}`}>{created.name}</Link>. {summary}</p>
                <p className="mt-1 text-mute">Open it to inspect images, upload more files, or start preprocessing.</p></Callout>}
              {uploadResults.length > 0 && (
                <ul className="max-h-48 space-y-1 overflow-y-auto text-sm" aria-label="Upload results">{uploadResults.map((r, i) => (
                  <li key={`${r.filename}-${i}`} className="flex flex-wrap items-center gap-2"><Badge value={outcome(r.status)} /><span className="break-all">{r.filename}</span>{r.detail && <span className="text-mute">— {r.detail}</span>}</li>))}</ul>)}
            </div>
          </Card>
        </div>
      </div>
    </div>
  );
}
