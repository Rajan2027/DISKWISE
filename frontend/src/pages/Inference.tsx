import { useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../services/api";
import type { InferenceResponse } from "../types/api";
import { clusterName, colorOf } from "../lib/clusters";
import Plot from "../components/Plot";
import { Button, Callout, Card, Empty, ErrorNote, PageHeader, Spinner, TableWrap, Warn, fmtDate, useAsync } from "../components/ui";
import { FileDropzone } from "../components/FileDropzone";
import { SelectedFiles } from "../components/SelectedFiles";
import { StageRail } from "../components/StageRail";

/** Morphology fractions are null by design when total flux is ~0. */
const fmt = (v: number | null | undefined, digits = 4) =>
  typeof v === "number" && Number.isFinite(v) ? v.toFixed(digits) : "—";

const isFits = (file: File) => /\.(fits|fit|fts)$/i.test(file.name);
const inp = "mt-1 block w-full rounded border border-line bg-ink px-2 py-1.5 text-sm";

function Assignment({ cluster, label }: { cluster: number; label: string }) {
  return <span className="inline-flex items-center gap-2"><span className="inline-block h-3 w-3 shrink-0 rounded-sm" style={{ background: colorOf(cluster) }} aria-hidden="true" />{label}</span>;
}

/** New observations (stars) drawn on the training UMAP (dots), first two UMAP axes. */
export function Landscape({ runId, result }: { runId: number; result: InferenceResponse }) {
  const train = useAsync(() => api.clusteringResults(runId), [runId]);
  if (train.loading) return <Card title="New observations on the training UMAP"><Spinner /></Card>;
  if (train.error || !train.data) return <Card title="New observations on the training UMAP"><ErrorNote message={train.error ?? "Training embedding unavailable"} onRetry={train.reload} /></Card>;
  const items = train.data.assignments.items;
  const labels = Array.from(new Set(items.map((a) => a.label))).sort((a, b) => a - b);
  const traces: Record<string, unknown>[] = labels.map((l) => {
    const pts = items.filter((a) => a.label === l);
    return { type: "scattergl", mode: "markers", name: `${clusterName(l)} (training, ${pts.length})`, x: pts.map((a) => a.umap[0]), y: pts.map((a) => a.umap[1]),
      text: pts.map((a) => a.filename), hoverinfo: "text", marker: { color: colorOf(l), size: 6, opacity: 0.35 } };
  });
  traces.push({ type: "scatter", mode: "markers+text", name: "New observations", x: result.results.map((r) => r.umap[0]), y: result.results.map((r) => r.umap[1]),
    text: result.results.map((r) => r.filename), textposition: "top center", textfont: { size: 10 },
    hovertext: result.results.map((r) => `${r.filename}<br>${r.cluster_label} · membership ${r.membership_strength.toFixed(2)}`), hoverinfo: "text",
    marker: { symbol: "star", size: 18, color: result.results.map((r) => colorOf(r.cluster)), line: { width: 1.5, color: "#ffffff" } } });
  return (
    <Card title="New observations on the training UMAP">
      <Plot height={460} data={traces} layout={{ xaxis: { title: "UMAP-1" }, yaxis: { title: "UMAP-2" } }} />
      <p className="mt-2 text-sm text-mute">Stars are the new files, placed by the run&rsquo;s saved UMAP transform; dots are the training images. A star far from every dot is out of distribution for this model, whatever cluster it was assigned to.
        {train.data.assignments.total > items.length ? ` Only the first ${items.length} of ${train.data.assignments.total} training points are drawn.` : ""} Only the first two UMAP axes are shown.</p>
    </Card>
  );
}

export default function Inference() {
  const runs = useAsync(() => api.clusteringRuns(), []);
  const [runId, setRunId] = useState("");
  const [files, setFiles] = useState<File[]>([]);
  const [result, setResult] = useState<InferenceResponse>();
  const [resultRun, setResultRun] = useState<number>();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string>();

  const selected = useMemo(() => runs.data?.items.find((job) => job.id === Number(runId)), [runs.data, runId]);
  const nClusters = (job?: { result: Record<string, unknown> | null }) => String(job?.result?.n_clusters ?? "?");

  const addFiles = (incoming: File[]) => {
    const accepted = incoming.filter(isFits);
    setFiles((current) => {
      const merged = [...current, ...accepted];
      return merged.filter((file, index) => merged.findIndex((c) => c.name === file.name && c.size === file.size && c.lastModified === file.lastModified) === index);
    });
    setError(incoming.length !== accepted.length ? "Only FITS, FIT and FTS files are accepted. Unsupported files were skipped." : undefined);
    setResult(undefined);
  };

  const submit = async () => {
    setError(undefined); setResult(undefined);
    if (!runId) { setError("Select a completed clustering run before starting inference."); return; }
    if (!files.length) { setError("Add one or more FITS files to continue."); return; }
    setBusy(true);
    try { const r = await api.predictFiles(Number(runId), files); setResult(r); setResultRun(Number(runId)); }
    catch (e) { setError((e as Error).message); }
    finally { setBusy(false); }
  };

  return (
    <div className="space-y-6">
      <PageHeader title="New-data inference" description="Project new FITS observations into an existing trained model and clustering run." />

      <StageRail label="Inference steps" stages={[
        { label: "Select run", value: selected ? `#${selected.id}` : "—", note: selected ? `${nClusters(selected)} learned groups` : "Choose a completed run", href: "#inference-run" },
        { label: "Add files", value: files.length, note: files.length === 1 ? "FITS file ready" : "FITS files ready", href: "#inference-files" },
        { label: "Review", value: result ? result.n_files : "—", note: result ? "files assigned" : "Run inference", href: "#inference-results" },
      ]} />

      {runs.loading ? <Spinner /> : runs.error ? <ErrorNote message={runs.error} onRetry={runs.reload} /> : !runs.data?.items.length ? (
        <Card title="Project new observations">
          <Empty title="No completed clustering runs yet" hint="Inference needs a finished clustering run: preprocess a dataset, train a model, extract features, then cluster."
            action={<Link className="text-accent underline underline-offset-2" to="/pipeline">Open Models &amp; pipeline</Link>} />
        </Card>
      ) : (
        <Card title="Project new observations">
          <div className="max-w-2xl space-y-5">
            <div id="inference-run" className="scroll-mt-20">
              <label className="block text-sm text-slate-300" htmlFor="inference-run-select">Completed clustering run</label>
              <select id="inference-run-select" className={inp} value={runId} onChange={(e) => setRunId(e.target.value)}>
                <option value="">Select a saved clustering run…</option>
                {runs.data.items.map((job) => <option key={job.id} value={job.id}>Job #{job.id} · {fmtDate(job.finished_at)} · {nClusters(job)} clusters</option>)}
              </select>
              <p className="mt-2 text-sm text-mute">New images pass through the run&rsquo;s model and its saved PCA and UMAP transforms, then receive an approximate assignment to an existing cluster.</p>
            </div>

            <div id="inference-files" className="scroll-mt-20">
              <span className="block text-sm text-slate-300">New FITS observations</span>
              <div className="mt-1"><FileDropzone onFiles={addFiles} disabled={busy} hint=".fits, .fit, .fts · uploaded files are removed after prediction" /></div>
              <SelectedFiles files={files} onClear={() => setFiles([])} onRemove={(i) => setFiles((c) => c.filter((_, j) => j !== i))} disabled={busy} />
            </div>

            {error && <ErrorNote message={error} />}
            <div className="flex flex-wrap items-center gap-3">
              <Button onClick={submit} loading={busy} disabled={!selected || !files.length}>{busy ? "Projecting observations…" : `Run inference · ${files.length} ${files.length === 1 ? "file" : "files"}`}</Button>
              <span className="text-sm text-mute">Existing clusters only. New groups are not discovered here.</span>
            </div>
            {busy && <p role="status" className="text-sm text-mute">Inference is running…</p>}
          </div>
        </Card>
      )}

      <div id="inference-results" className="scroll-mt-20 space-y-4">
        {result && (<>
          <Card title={`Inference results · ${result.n_files} ${result.n_files === 1 ? "file" : "files"}`}>
            <p className="mb-3 text-sm text-mute">{result.prediction_method}</p>
            <TableWrap label="New observation cluster assignments and morphology measurements">
              <table>
                <thead><tr><th>Observation</th><th>Assignment</th><th className="num">Membership</th><th className="num">Central intensity</th><th className="num">Ring fraction</th><th className="num">Bright regions</th></tr></thead>
                <tbody>{result.results.map((row, index) => (
                  <tr key={`${row.filename}-${index}`}><td className="font-medium">{row.filename}</td><td><Assignment cluster={row.cluster} label={row.cluster_label} /></td>
                    <td className="num">{row.membership_strength.toFixed(3)}</td><td className="num">{fmt(row.morphology.central_flux)}</td><td className="num">{fmt(row.morphology.ring_fraction)}</td><td className="num">{row.morphology.n_bright_regions}</td></tr>))}</tbody>
              </table>
            </TableWrap>
          </Card>

          {resultRun !== undefined && <Landscape key={resultRun} runId={resultRun} result={result} />}

          <div className="grid gap-4 lg:grid-cols-2">
            {result.results.map((row, index) => (
              <Card key={`${row.filename}-${index}`} title={row.filename} action={<Assignment cluster={row.cluster} label={row.cluster_label} />}>
                <dl className="grid grid-cols-[auto_1fr] gap-x-4 gap-y-1 text-sm">
                  <dt className="text-mute">membership strength</dt><dd className="m-0 text-right font-mono">{row.membership_strength.toFixed(3)}</dd>
                  <dt className="text-mute">UMAP coordinates</dt><dd className="m-0 text-right font-mono">{row.umap.map((v) => v.toFixed(3)).join(", ")}</dd>
                  {Object.entries(row.morphology).map(([key, value]) => <div key={key} className="contents"><dt className="text-mute">{key.replaceAll("_", " ")}</dt><dd className="m-0 text-right font-mono">{fmt(value)}</dd></div>)}
                </dl>
                <p className="mt-3 text-sm text-mute">{row.morphology_units_note}</p>
                {row.ring_gap_candidates && <p className="mt-2 text-sm text-mute">Ring candidates: {row.ring_gap_candidates.ring_candidates_r.length}; gap candidates: {row.ring_gap_candidates.gap_candidates.length}. Profile-based candidates, not planet detections.</p>}
                {row.warnings.length > 0 && <div className="mt-3"><Warn items={row.warnings} /></div>}
              </Card>))}
          </div>
        </>)}
      </div>

      <Callout tone="info">
        <strong className="font-medium">Scientific interpretation boundary.</strong>{" "}
        {result ? `${result.scientific_caution} ` : ""}Inference is a projection into a previously learned feature space, not a fresh clustering or planet-detection process. Membership strength is not a calibrated probability of physical planet class, and approximate prediction cannot discover a new cluster.
      </Callout>
    </div>
  );
}
