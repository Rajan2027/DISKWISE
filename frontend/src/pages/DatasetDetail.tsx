import { useEffect, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { AlertTriangle } from "lucide-react";
import { api } from "../services/api";
import type { UploadResult } from "../types/api";
import { Badge, Button, Callout, Card, Empty, ErrorNote, PageHeader, ProgressBar, Spinner, TableWrap, fmtBytes, fmtDate, useAsync } from "../components/ui";
import { FileDropzone } from "../components/FileDropzone";
import { useConfirm } from "../components/confirm";
import { usePreferences } from "../preferences";

const IMG_PAGE = 100;
const inp = "mt-1 block rounded border border-line bg-ink px-2 py-1.5 text-sm";
const lab = "block text-sm text-slate-300";

export default function DatasetDetail() {
  const id = Number(useParams().id);
  const nav = useNavigate();
  const [q, setQ] = useState("");
  const ds = useAsync(() => api.dataset(id), [id]);
  const [page, setPage] = useState(0);
  const imgs = useAsync(() => api.images(id, q, IMG_PAGE, page * IMG_PAGE), [id, q, page]);
  const [size, setSize] = useState(128);
  const [layer, setLayer] = useState(0);
  const [progress, setProgress] = useState<number | null>(null);
  const [results, setResults] = useState<UploadResult[]>([]);
  const [err, setErr] = useState<string>();
  const [preset, setPreset] = useState("legacy");
  const [startedJob, setStartedJob] = useState<number>();
  const { prefs, loaded } = usePreferences();
  useEffect(() => {                                   // saved defaults (Settings → Defaults)
    if (!loaded) return;
    setPreset(prefs.preprocessing.preset); setSize(prefs.preprocessing.target_size); setLayer(prefs.preprocessing.fits_plane);
  }, [loaded]); // eslint-disable-line react-hooks/exhaustive-deps

  const upload = async (files: File[]) => {
    if (!files.length) return;
    setErr(undefined); setResults([]); setProgress(0);
    const all: UploadResult[] = [];
    try {
      for (let i = 0; i < files.length; i += 50) {          // stay under the server's per-request file limit
        all.push(...(await api.upload(id, files.slice(i, i + 50), (f) => setProgress((i + f * Math.min(50, files.length - i)) / files.length))));
      }
    } catch (e) { setErr((e as Error).message); }
    setResults(all); setProgress(null); ds.reload(); imgs.reload();
  };
  const preprocess = async () => {
    setStartedJob(undefined);
    try { const j = await api.startPreprocessing(id, preset, size, layer); setStartedJob(j.id); }
    catch (e) { setErr((e as Error).message); }
  };
  const confirm = useConfirm();
  const remove = async () => {
    if (!(await confirm({ title: "Delete dataset", message: "Delete this dataset and all its stored FITS files? This cannot be undone.", confirmLabel: "Delete dataset", tone: "danger" }))) return;
    try { await api.deleteDataset(id); nav("/datasets"); } catch (e) { setErr((e as Error).message); }
  };

  if (ds.loading) return <Spinner />;
  if (ds.error || !ds.data) return <ErrorNote message={ds.error ?? "Dataset not found"} onRetry={ds.reload} />;
  const d = ds.data;
  return (
    <div className="space-y-6">
      <PageHeader title={d.name}
        description={<span className="inline-flex flex-wrap items-center gap-x-2">{d.n_images} {d.n_images === 1 ? "image" : "images"} · created {fmtDate(d.created_at)} · <Badge value={d.source} /></span>}
        actions={<Button variant="danger" onClick={remove}>Delete dataset</Button>} />
      {d.provenance && <p className="text-sm text-mute">Provenance: {d.provenance}</p>}
      {d.source === "synthetic" && <Callout tone="warn">Synthetic data: results do not describe real observations.</Callout>}

      <div className="grid items-start gap-4 lg:grid-cols-2">
        <Card title="Upload FITS files">
          <FileDropzone onFiles={upload} disabled={progress !== null} hint=".fits, .fit, .fts · 200 MB per file" />
          {progress !== null && <div className="mt-3 space-y-1 text-sm"><div className="flex justify-between"><span>Uploading FITS files…</span><span className="font-mono">{Math.round(progress * 100)}%</span></div><ProgressBar value={progress} label="Upload progress" /></div>}
          {err && <div className="mt-3"><ErrorNote message={err} /></div>}
          {results.length > 0 && <ul className="mt-3 max-h-48 space-y-1 overflow-y-auto text-sm" aria-label="Upload results">{results.map((r, i) => (
            <li key={i} className="flex flex-wrap items-center gap-2"><Badge value={r.status === "stored" ? "completed" : r.status === "duplicate" ? "queued" : "failed"} /><span className="break-all">{r.filename}</span>{r.detail && <span className="text-mute">— {r.detail}</span>}</li>))}</ul>}
        </Card>

        <Card title="Preprocess">
          <div className="space-y-4">
            <div className="flex flex-wrap items-end gap-3">
              <label className={lab}>Preset<select aria-label="Preprocessing preset" className={inp} value={preset} onChange={(e) => setPreset(e.target.value)}>
                <option value="legacy">Legacy (ZScale + background subtraction)</option><option value="notebook">Notebook (PDF order: background on full image, then resize)</option><option value="flux_preserving">Flux-preserving (no clipping)</option></select></label>
              <label className={lab}>Size<select aria-label="Target size" className={inp} value={size} onChange={(e) => setSize(Number(e.target.value))}>{[64, 96, 128, 192, 256].map((s) => <option key={s} value={s}>{s}px</option>)}</select></label>
              <label className={lab}>FITS plane<input aria-label="FITS plane" type="number" min={0} max={16} value={layer} onChange={(e) => setLayer(Math.min(16, Math.max(0, Number(e.target.value) || 0)))} className={`${inp} w-20 font-mono`} /></label>
            </div>
            <div className="flex flex-wrap items-center gap-3"><Button onClick={preprocess} disabled={d.n_images === 0}>Run preprocessing</Button>
              {d.n_images === 0 && <span className="text-sm text-mute">Upload at least one image first.</span>}</div>
            {startedJob !== undefined && <Callout tone="success" role="status">Preprocessing job #{startedJob} started. <Link className="text-accent underline underline-offset-2" to="/jobs">Track it in Analysis history</Link>.</Callout>}
            <p className="text-sm text-mute">The legacy preset clips bright pixels and normalizes each image, so absolute flux is not preserved.</p>
          </div>
        </Card>
      </div>

      <Card title="Images" action={<input aria-label="Search images" placeholder="Filter by filename…" className="w-44 rounded border border-line bg-ink px-2 py-1 text-sm sm:w-56" value={q} onChange={(e) => { setQ(e.target.value); setPage(0); }} />}>
        {imgs.loading ? <Spinner /> : imgs.error ? <ErrorNote message={imgs.error} onRetry={imgs.reload} /> : !imgs.data?.items.length ? <Empty title="No images" hint="Upload FITS files above." /> : (<>
          <TableWrap label="Images in this dataset">
            <table>
              <thead><tr><th>File</th><th className="num">Size</th><th className="num">Pixels</th><th className="num">Warnings</th></tr></thead>
              <tbody>{imgs.data.items.map((i) => (
                <tr key={i.id}><td><Link className="text-accent hover:underline" to={`/images/${i.id}`}>{i.original_filename}</Link></td><td className="num">{fmtBytes(i.size_bytes)}</td>
                  <td className="num">{i.width}×{i.height}</td>
                  <td className="num">{i.warnings.length ? <span className="inline-flex items-center gap-1 text-warm" title={i.warnings.join("\n")}><AlertTriangle className="h-3.5 w-3.5" aria-hidden="true" />{i.warnings.length}</span> : "—"}</td></tr>))}</tbody>
            </table>
          </TableWrap>
          <nav className="mt-3 flex items-center justify-between text-sm text-mute" aria-label="Image pages"><span>Showing {page * IMG_PAGE + 1}–{page * IMG_PAGE + imgs.data.items.length} of {imgs.data.total}</span>
            <span className="flex gap-2"><Button variant="ghost" disabled={page === 0} onClick={() => setPage(page - 1)}>Previous</Button><Button variant="ghost" disabled={(page + 1) * IMG_PAGE >= imgs.data.total} onClick={() => setPage(page + 1)}>Next</Button></span></nav>
        </>)}
      </Card>
    </div>
  );
}
