import { useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { CheckCircle2, XCircle } from "lucide-react";
import { api, type ClusterComparison } from "../services/api";
import type { Assignment, ClusterInfo } from "../types/api";
import Plot from "../components/Plot";
import { ClusterDiagnostics } from "../components/ClusterDiagnostics";
import { clusterName as name, colorOf, withAlpha } from "../lib/clusters";
import { Button, Callout, Card, Empty, ErrorNote, PageHeader, Spinner, Stat, TableWrap, Warn, fmtDate, useAsync } from "../components/ui";

const f = (v: unknown, d = 3) => (typeof v === "number" ? v.toFixed(d) : "undefined (needs ≥2 clusters)");
const MORPH_KEYS = ["total_flux", "peak_flux", "central_flux", "ring_fraction", "outer_fraction", "radial_std", "asymmetry", "n_bright_regions"];
const lab = "text-sm text-slate-300";

function Swatch({ label }: { label: number }) {
  return <span className="inline-block h-3 w-3 shrink-0 rounded-sm" style={{ background: colorOf(label) }} aria-hidden="true" />;
}

function Members({ id }: { id: number }) {
  const { data, loading, error } = useAsync(() => api.cluster(id), [id]);
  if (loading) return <Spinner />;
  if (error || !data) return <ErrorNote message={error ?? "Failed"} />;
  return (
    <div className="grid grid-cols-4 gap-2">
      {data.members.slice(0, 12).map((m) => (
        <Link key={m.image_id} to={`/images/${m.image_id}`} title={`${m.filename} · p=${m.probability.toFixed(2)}`}>
          <img loading="lazy" className="aspect-square w-full rounded bg-black object-cover" alt={m.filename} src={api.previewUrl(m.image_id, "percentile", "inferno", 128)} />
        </Link>))}
    </div>
  );
}

/** Everything known about one cluster: representative images, morphology, members, researcher annotation. */
function ClusterDetail({ c, onClose }: { c: ClusterInfo; onClose: () => void }) {
  const morphology = useAsync(() => api.clusterMorphology(c.id), [c.id]);
  const [note, setNote] = useState(c.annotation ?? "");
  const [state, setState] = useState<"idle" | "saving" | "saved" | "error">("idle");
  const [show, setShow] = useState(false);
  const save = async () => { setState("saving"); try { await api.annotate(c.id, note.trim() || null); setState("saved"); } catch { setState("error"); } };
  return (
    <Card title={`${name(c.label)} · ${c.size} images`} action={<Button variant="ghost" onClick={onClose} aria-label={`Close ${name(c.label)} details`}>Close</Button>}>
      <div className="space-y-4">
        {c.label >= 0 && (
          <section aria-label="Representative images">
            <div className="grid grid-cols-3 gap-2">
              {([["Mean", `Mean image of ${name(c.label)}`, api.meanImageUrl(c.id)], ["Median", `Median image of ${name(c.label)}`, api.medianImageUrl(c.id)], ["Real medoid", `Latent-space medoid of ${name(c.label)}`, api.medoidImageUrl(c.id)]] as const).map(([cap, alt, src]) => (
                <figure key={cap} className="m-0"><img loading="lazy" className="aspect-square w-full rounded bg-black object-cover" alt={alt} src={src} /><figcaption className="mt-1 text-xs text-mute">{cap}</figcaption></figure>))}
            </div>
            <p className="mt-2 text-sm text-mute">Mean and median are aggregates; the medoid is an actual member nearest the latent centroid.</p>
          </section>)}

        {c.label >= 0 && (
          <section aria-label="Morphology summary">
            <h3 className="mb-2 text-sm font-semibold">Morphology summary · mean ± SD</h3>
            {morphology.loading ? <Spinner /> : morphology.error ? <Callout tone="warn">Morphology summary unavailable.</Callout> : morphology.data && (<>
              <dl className="grid grid-cols-[auto_1fr] gap-x-4 gap-y-1 text-sm">
                {MORPH_KEYS.map((key) => { const v = morphology.data!.features[key]; return (
                  <div key={key} className="contents"><dt className="text-mute">{key.replaceAll("_", " ")}</dt><dd className="m-0 text-right font-mono">{v ? `${v.mean.toFixed(3)} ± ${v.std.toFixed(3)}` : "not defined"}</dd></div>); })}
              </dl>
              <p className="mt-2 text-sm text-mute">{morphology.data.feature_units_note}. {morphology.data.interpretation_note}</p>
            </>)}
          </section>)}

        <section aria-label="Members">
          <Button variant="secondary" onClick={() => setShow(!show)} aria-expanded={show}>{show ? "Hide members" : "Show members"}</Button>
          {show && <div className="mt-2"><Members id={c.id} /></div>}
        </section>

        <section aria-label="Annotation">
          <label className={`block ${lab}`}>Researcher annotation (not auto-generated)
            <textarea maxLength={2000} rows={3} className="mt-1 block w-full rounded border border-line bg-ink p-2 text-sm" value={note} onChange={(e) => { setNote(e.target.value); setState("idle"); }} />
          </label>
          <div className="mt-2 flex flex-wrap items-center gap-3">
            <Button variant="secondary" onClick={save} loading={state === "saving"}>Save note</Button>
            {state === "saved" && <span className="inline-flex items-center gap-1 text-sm text-ok" role="status"><CheckCircle2 className="h-4 w-4" aria-hidden="true" />Saved</span>}
            {state === "error" && <span className="inline-flex items-center gap-1 text-sm text-bad" role="alert"><XCircle className="h-4 w-4" aria-hidden="true" />Save failed</span>}
          </div>
        </section>
      </div>
    </Card>
  );
}

export default function Clusters() {
  const runs = useAsync(() => api.clusteringRuns(), []);
  const [jobId, setJobId] = useState<number>();
  const active = jobId ?? runs.data?.items[0]?.id;
  const res = useAsync(() => (active ? api.clusteringResults(active) : Promise.resolve(undefined)), [active]);
  const [sel, setSel] = useState<Assignment>();
  const [focus, setFocus] = useState<number>();
  const [compareIds, setCompareIds] = useState<number[]>([]);
  const comparison = useAsync<ClusterComparison | undefined>(() => compareIds.length === 2 ? api.compareClusters(compareIds) : Promise.resolve(undefined), [compareIds.join(",")]);
  const profiles = useAsync(() => (active ? api.clusterProfiles(active) : Promise.resolve(undefined)), [active]);
  const [band, setBand] = useState(true);
  const [sizeByProb, setSizeByProb] = useState(true);
  const items = res.data?.assignments.items;
  const toggleCompare = (id: number) => setCompareIds((current) => current.includes(id) ? current.filter((v) => v !== id) : current.length < 2 ? [...current, id] : [current[1], id]);

  const traces = useMemo(() => {
    if (!res.data || !items) return [];
    const labels: number[] = Array.from(new Set<number>(items.map((a) => a.label))).sort((a, b) => a - b);
    const is3d = items[0]?.umap.length === 3;
    return labels.map((l) => {
      const pts = items.filter((a) => a.label === l);
      return {
        type: is3d ? "scatter3d" : "scattergl", mode: "markers", name: `${name(l)} (${pts.length})`,
        x: pts.map((a) => a.umap[0]), y: pts.map((a) => a.umap[1]), ...(is3d ? { z: pts.map((a) => a.umap[2]) } : {}),
        customdata: pts, text: pts.map((a) => `${a.filename}<br>p=${a.probability.toFixed(2)}`), hoverinfo: "text",
        marker: { color: colorOf(l), size: sizeByProb ? pts.map((a) => (is3d ? 3 : 5) + (is3d ? 4 : 9) * a.probability) : is3d ? 4 : 8, opacity: focus === undefined || focus === l ? 0.9 : 0.15, line: { width: 0.5, color: "rgba(255,255,255,.6)" } },
      };
    });
  }, [res.data, items, focus, sizeByProb]);
  const profileTraces = useMemo(() => {
    const p = profiles.data;
    if (!p) return [];
    const out: Record<string, unknown>[] = [];
    for (const c of p.clusters) {
      const color = colorOf(c.label), dim = focus !== undefined && focus !== c.label;
      const pts = p.radius.map((r, i) => ({ r, m: c.mean[i], s: c.std[i] })).filter((q): q is { r: number; m: number; s: number } => q.r !== null && q.m !== null && q.s !== null);
      if (band && pts.length) {
        out.push({ type: "scatter", mode: "lines", x: [...pts.map((q) => q.r), ...pts.map((q) => q.r).reverse()], y: [...pts.map((q) => q.m + q.s), ...pts.map((q) => q.m - q.s).reverse()],
          fill: "toself", fillcolor: withAlpha(color, dim ? 0.05 : 0.15), line: { width: 0 }, hoverinfo: "skip", showlegend: false });
      }
      out.push({ type: "scatter", mode: "lines", name: `${name(c.label)} (n=${c.n})`, x: p.radius, y: c.mean, connectgaps: false, line: { color, width: dim ? 1.5 : 3 }, opacity: dim ? 0.4 : 1 });
    }
    return out;
  }, [profiles.data, focus, band]);
  const profileLayout = useMemo(() => ({ xaxis: { title: "Normalised radius (r / image half-width)", range: [0, 1] }, yaxis: { title: "Mean intensity (preprocessed units)" } }), []);
  const layout = useMemo(() => ({ xaxis: { title: "UMAP-1" }, yaxis: { title: "UMAP-2" }, scene: { xaxis: { title: "UMAP-1" }, yaxis: { title: "UMAP-2" }, zaxis: { title: "UMAP-3" } } }), []);

  if (runs.loading) return <Spinner />;
  if (runs.error) return <ErrorNote message={runs.error} onRetry={runs.reload} />;
  if (!runs.data?.items.length) return <Empty title="No completed clustering runs yet" hint="Run preprocessing, training, feature extraction and clustering from Models & pipeline."
    action={<Link className="text-accent underline underline-offset-2" to="/pipeline">Open Models &amp; pipeline</Link>} />;
  const r = res.data;
  const clusterOf = (label: number) => r?.clusters.find((c) => c.label === label);
  const total = r ? r.clusters.reduce((n, c) => n + c.size, 0) : 0;
  const focused = focus === undefined ? undefined : clusterOf(focus);
  const metric = (label: string, value: string, wide = false) => <Stat key={label} label={label} value={value} compact={wide || value.length > 9} />;

  return (
    <div className="space-y-6">
      <PageHeader title="Cluster explorer" description="Inspect how a clustering run grouped your images. Interpretations remain researcher-authored."
        actions={<label className={`flex items-center gap-2 ${lab}`}>Run
          <select className="rounded border border-line bg-ink px-2 py-1.5 text-sm" value={active} onChange={(e) => { setJobId(Number(e.target.value)); setSel(undefined); setFocus(undefined); setCompareIds([]); }}>
            {runs.data.items.map((j) => <option key={j.id} value={j.id}>#{j.id} · {fmtDate(j.finished_at)}</option>)}</select></label>} />

      {res.loading || (active !== undefined && !res.data && !res.error) ? <Spinner /> : res.error || !r ? <ErrorNote message={res.error ?? "No results"} onRetry={res.reload} /> : (<>
        <section aria-label="Run metrics" className="rounded-lg border border-line bg-panel p-4">
          <dl className="grid grid-cols-2 gap-x-6 gap-y-4 sm:grid-cols-3 xl:grid-cols-5">
            {metric("Clusters", String(r.metrics.n_clusters))}
            {metric("Noise", `${String(r.metrics.n_noise)} (${f(Number(r.metrics.noise_fraction) * 100, 1)}%)`)}
            {metric("Silhouette", f(r.metrics.silhouette))}
            {metric("Davies–Bouldin", f(r.metrics.davies_bouldin))}
            {metric("Stability (ARI)", r.stability ? `${f(r.stability.pairwise_ari_mean)} mean, ${f(r.stability.pairwise_ari_min)} min` : "not run", true)}
          </dl>
          <p className="mt-3 border-t border-line pt-3 text-sm text-mute">{r.metrics_note}</p>
        </section>

        {r.assignments.total > r.assignments.items.length && <Warn items={[`Showing the first ${r.assignments.items.length} of ${r.assignments.total} points.`]} />}

        <div className="grid gap-4 lg:grid-cols-[minmax(0,1fr)_24rem]">
          <div className="min-w-0 space-y-4">
            <Card title="UMAP embedding (visualization only; not proof of physical similarity)" action={
              <label className="flex items-center gap-2 text-sm text-slate-300"><input type="checkbox" checked={sizeByProb} onChange={(e) => setSizeByProb(e.target.checked)} /> Point size = membership probability</label>}>
              <Plot data={traces} layout={layout} onPointClick={(d) => setSel(d as Assignment)} />
            </Card>

            <Card title="Clusters" action={<span className="text-sm text-mute">Select two to compare</span>}>
              <TableWrap label="Clusters in this run">
                <table>
                  <thead><tr><th>Cluster</th><th className="num">Images</th><th className="num">Share</th><th className="text-center">Compare</th></tr></thead>
                  <tbody>{r.clusters.map((c) => (
                    <tr key={c.id} className={focus === c.label ? "bg-raised" : ""}>
                      <td><button type="button" aria-pressed={focus === c.label} onClick={() => setFocus(focus === c.label ? undefined : c.label)} className="inline-flex min-h-9 items-center gap-2 text-left font-medium hover:underline"><Swatch label={c.label} />{name(c.label)}</button></td>
                      <td className="num">{c.size}</td><td className="num">{total ? ((c.size / total) * 100).toFixed(1) : "—"}%</td>
                      <td className="text-center"><label className="-m-2 inline-flex cursor-pointer p-2"><input type="checkbox" aria-label={`Compare ${name(c.label)}`} checked={compareIds.includes(c.id)} onChange={() => toggleCompare(c.id)} /></label></td>
                    </tr>))}</tbody>
                </table>
              </TableWrap>
            </Card>

            <Card title="Mean radial profile per cluster" action={
              <label className="flex items-center gap-2 text-sm text-slate-300"><input type="checkbox" checked={band} onChange={(e) => setBand(e.target.checked)} /> Show ±1 SD band</label>}>
              {profiles.loading ? <Spinner /> : profiles.error ? <ErrorNote message={profiles.error} onRetry={profiles.reload} /> : !profiles.data?.clusters.length
                ? <Empty title="No clusters to profile" hint="Noise points are left out, so a run with no clusters has nothing to show." /> : (<>
                  <Plot data={profileTraces} layout={profileLayout} height={320} />
                  <p className="mt-2 text-sm text-mute">{profiles.data.note}</p></>)}
            </Card>

            {active && <ClusterDiagnostics job={active} pcaVariance={r.pca_explained_variance} />}

            {compareIds.length === 2 && <Card title="Two-cluster comparison">
              {comparison.loading ? <Spinner /> : comparison.error ? <ErrorNote message={comparison.error} /> : comparison.data && <>
                <TableWrap label="Descriptive morphology comparison"><table>
                  <thead><tr><th>Feature</th><th className="num">{name(comparison.data.clusters[0].label)} mean</th><th className="num">{name(comparison.data.clusters[1].label)} mean</th><th className="num">Mean difference</th><th className="num">Standardized difference</th></tr></thead>
                  <tbody>{(Object.entries(comparison.data.differences) as [string, ClusterComparison["differences"][string]][]).map(([key, diff]) => { const a = comparison.data!.clusters[0].features[key]; const b = comparison.data!.clusters[1].features[key]; return (
                    <tr key={key}><td>{key.replaceAll("_", " ")}</td><td className="num">{a ? a.mean.toFixed(4) : "—"}</td><td className="num">{b ? b.mean.toFixed(4) : "—"}</td><td className="num">{diff ? diff.mean_difference.toFixed(4) : "—"}</td><td className="num">{diff?.standardized_mean_difference == null ? "—" : diff.standardized_mean_difference.toFixed(3)}</td></tr>); })}</tbody>
                </table></TableWrap>
                <p className="mt-2 text-sm text-mute">{comparison.data.note}</p>
              </>}
            </Card>}
          </div>

          <aside aria-label="Inspector" className="min-w-0 space-y-4 lg:sticky lg:top-[4.5rem] lg:max-h-[calc(100vh-5.5rem)] lg:self-start lg:overflow-y-auto">
            {!sel && !focused && <Card title="Inspector"><Empty title="Nothing selected" hint="Pick a cluster from the list, or click a point in the plot." /></Card>}
            {sel && (
              <Card title="Selected image" action={<Button variant="ghost" onClick={() => setSel(undefined)} aria-label="Clear selected image">Clear</Button>}>
                <div className="space-y-2 text-sm">
                  <img className="w-full rounded bg-black" alt={sel.filename} src={api.previewUrl(sel.image_id, "percentile", "inferno", 384)} />
                  <div className="break-all font-medium">{sel.filename}</div>
                  <div className="flex items-center gap-2 text-mute"><Swatch label={sel.label} />{name(sel.label)} · membership p = <span className="font-mono">{sel.probability.toFixed(2)}</span></div>
                  <div className="flex flex-wrap items-center gap-3">
                    <Link className="text-accent underline underline-offset-2" to={`/images/${sel.image_id}`}>Open in FITS viewer →</Link>
                    {clusterOf(sel.label) && focus !== sel.label && <Button variant="secondary" onClick={() => setFocus(sel.label)}>Inspect {name(sel.label)}</Button>}
                  </div>
                </div>
              </Card>)}
            {focused && <ClusterDetail key={focused.id} c={focused} onClose={() => setFocus(undefined)} />}
          </aside>
        </div>
      </>)}
    </div>
  );
}
