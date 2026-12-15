import { useMemo, useState } from "react";
import { api } from "../services/api";
import type { CondensedTree, Measurements } from "../types/api";
import { colorOf } from "../lib/clusters";
import { clusterName } from "../lib/clusters";
import Plot from "./Plot";
import { Button, Callout, Card, ErrorNote, Spinner, useAsync } from "./ui";

export const MEASUREMENTS: [string, string][] = [
  ["total_flux", "Total flux"], ["peak_flux", "Peak flux"], ["central_flux", "Central flux (r < 20 %)"],
  ["ring_fraction", "Ring fraction (30–70 % r)"], ["outer_fraction", "Outer fraction (r > 70 %)"],
  ["radial_std", "Radial structure std"], ["asymmetry", "Left–right asymmetry"], ["n_bright_regions", "Bright region count"],
];
const sel = "rounded border border-line bg-ink px-2 py-1.5 text-sm";

/** PCA variance explained (cumulative), from the per-component ratios stored with the run. */
export function PcaVariance({ ratios }: { ratios: number[] }) {
  const cum = useMemo(() => ratios.reduce<number[]>((acc, v) => [...acc, (acc.length ? acc[acc.length - 1] : 0) + v * 100], []), [ratios]);
  if (!cum.length) return null;
  const x = cum.map((_, i) => i + 1);
  const line = (y: number, color: string) => ({ type: "line", xref: "paper", x0: 0, x1: 1, y0: y, y1: y, line: { color, dash: "dash", width: 1 } });
  return (
    <Card title="PCA variance explained (latent space, before UMAP)">
      <Plot height={280} data={[{ type: "scatter", mode: "lines+markers", x, y: cum, name: "Cumulative variance", marker: { size: 5 } }]}
        layout={{ xaxis: { title: "Number of PCA components" }, yaxis: { title: "Cumulative variance explained (%)", range: [Math.max(0, Math.min(...cum) - 5), 100.5] }, shapes: [line(90, "#E63946"), line(95, "#F4A261")], showlegend: false }} />
      <p className="mt-2 text-sm text-mute">{cum.length} components explain {cum[cum.length - 1].toFixed(1)} % of the variance; 90 % is reached at {cum.findIndex((v) => v >= 90) + 1 || "—"} component(s). Dashed lines mark 90 % and 95 %. A very small effective rank means the embedding has few degrees of freedom.</p>
    </Card>
  );
}

/** UMAP coloured by one measurement. */
function UmapByMeasurement({ m }: { m: Measurements }) {
  const [key, setKey] = useState("ring_fraction");
  const is3d = m.umap[0]?.length === 3;
  const keep = m.features[key].map((v, i) => (v === null ? -1 : i)).filter((i) => i >= 0);
  const skipped = m.n - keep.length;
  return (
    <Card title="UMAP coloured by a measurement" action={
      <label className="flex items-center gap-2 text-sm text-slate-300">Measurement
        <select className={sel} value={key} onChange={(e) => setKey(e.target.value)}>{MEASUREMENTS.map(([k, l]) => <option key={k} value={k}>{l}</option>)}</select></label>}>
      <Plot height={420} data={[{
        type: is3d ? "scatter3d" : "scattergl", mode: "markers", x: keep.map((i) => m.umap[i][0]), y: keep.map((i) => m.umap[i][1]), ...(is3d ? { z: keep.map((i) => m.umap[i][2]) } : {}),
        text: keep.map((i) => `${m.filenames[i]}<br>${key.replaceAll("_", " ")} = ${(m.features[key][i] as number).toPrecision(4)}`), hoverinfo: "text",
        marker: { color: keep.map((i) => m.features[key][i]), colorscale: "Viridis", showscale: true, size: is3d ? 4 : 8, colorbar: { title: { text: key.replaceAll("_", " ") } } },
      }]} layout={{ xaxis: { title: "UMAP-1" }, yaxis: { title: "UMAP-2" }, scene: { xaxis: { title: "UMAP-1" }, yaxis: { title: "UMAP-2" }, zaxis: { title: "UMAP-3" } } }} />
      <p className="mt-2 text-sm text-mute">{m.units_note}. Shows which measurable property varies across the embedding; it does not explain why points are close.{skipped > 0 ? ` ${skipped} image(s) have no value for this measurement and are not drawn.` : ""}</p>
    </Card>
  );
}

function Histograms({ m }: { m: Measurements }) {
  const labels = useMemo(() => Array.from(new Set(m.labels)).sort((a, b) => a - b), [m]);
  return (
    <div className="grid gap-4 md:grid-cols-2">
      {MEASUREMENTS.map(([key, title]) => (
        <div key={key}>
          <h3 className="mb-1 text-sm font-semibold">{title}</h3>
          <Plot height={230} data={labels.map((l) => ({
            type: "histogram", name: `${clusterName(l)} (${m.labels.filter((v) => v === l).length})`, opacity: 0.65, nbinsx: 15, marker: { color: colorOf(l), line: { color: "rgba(255,255,255,.4)", width: 0.5 } },
            x: m.features[key].filter((_, i) => m.labels[i] === l && m.features[key][i] !== null),
          }))} layout={{ barmode: "overlay", xaxis: { title: "Value" }, yaxis: { title: "Count" }, margin: { t: 10, l: 45, r: 10, b: 40 }, showlegend: key === "total_flux" }} />
        </div>))}
    </div>
  );
}

const sizeOf = (n: number) => Math.max(1, 3 * Math.sqrt(n));
function TreePlot({ t }: { t: CondensedTree }) {
  const byId = useMemo(() => new Map(t.nodes.map((n) => [n.id, n])), [t]);
  const traces = useMemo(() => {
    const out: Record<string, unknown>[] = [];
    for (const n of t.nodes) {
      const p = n.parent === null ? undefined : byId.get(n.parent);
      if (p) out.push({ type: "scatter", mode: "lines", x: [p.x, n.x], y: [n.lambda_birth, n.lambda_birth], line: { color: "#8b95a1", width: 1 }, hoverinfo: "skip", showlegend: false });
      out.push({ type: "scatter", mode: "lines", x: [n.x, n.x], y: [n.lambda_birth, n.lambda_death], showlegend: false,
        line: { color: n.selected ? "#2A9D8F" : "#8b95a1", width: Math.min(24, sizeOf(n.size)) },
        text: `${n.size} points · λ ${n.lambda_birth.toFixed(2)} → ${n.lambda_death.toFixed(2)}${n.selected ? " · selected cluster" : ""}`, hoverinfo: "text" });
    }
    return out;
  }, [t, byId]);
  return <Plot height={380} data={traces} layout={{ xaxis: { title: "Cluster branches", showticklabels: false, zeroline: false }, yaxis: { title: "λ = 1 / distance", autorange: "reversed" } }} />;
}

function Tree({ job }: { job: number }) {
  const { data, loading, error, reload } = useAsync(() => api.condensedTree(job), [job]);
  if (loading) return <Spinner />;
  if (error || !data) return <ErrorNote message={error ?? "Failed"} onRetry={reload} />;
  return (<>
    <TreePlot t={data} />
    <p className="mt-2 text-sm text-mute">Bar thickness shows how many points a branch holds; green branches are the clusters HDBSCAN kept (excess of mass). {data.lambda_note}</p>
  </>);
}

function Disclosure({ title, hint, children }: { title: string; hint: string; children: React.ReactNode }) {
  const [open, setOpen] = useState(false);
  return (
    <Card title={title} action={<Button variant="secondary" onClick={() => setOpen(!open)} aria-expanded={open} aria-label={`${open ? "Hide" : "Show"} ${title}`}>{open ? "Hide" : "Show"}</Button>}>
      {open ? children : <p className="text-sm text-mute">{hint}</p>}
    </Card>
  );
}

export function ClusterDiagnostics({ job, pcaVariance }: { job: number; pcaVariance?: number[] }) {
  const meas = useAsync(() => api.measurements(job), [job]);
  return (
    <div className="space-y-4">
      {pcaVariance && <PcaVariance ratios={pcaVariance} />}
      {meas.loading ? <Card title="Measurements"><Spinner /></Card> : meas.error || !meas.data
        ? <Card title="Measurements"><ErrorNote message={meas.error ?? "Measurements unavailable"} onRetry={meas.reload} /></Card>
        : (<>
          <UmapByMeasurement m={meas.data} />
          <Disclosure title="Per-cluster histograms of each measurement" hint="Eight small histograms, one per measurement, overlaying every cluster (noise included). Opened on demand.">
            <Histograms m={meas.data} />
            <p className="mt-2 text-sm text-mute">{meas.data.note}</p>
          </Disclosure>
        </>)}
      <Disclosure title="HDBSCAN condensed tree" hint="How clusters split as the density threshold rises. Opened on demand because it loads the saved clustering state.">
        <Tree job={job} />
      </Disclosure>
      <Card title="Saved clustering state">
        <p className="text-sm text-mute">The fitted PCA, UMAP and HDBSCAN objects used for inference on this run.</p>
        <p className="mt-2"><a className="text-accent underline underline-offset-2" href={api.clusteringStateUrl(job)} download>Download clustering state (.pkl)</a></p>
        <div className="mt-2"><Callout tone="warn">This is a Python pickle. Only load a copy that you downloaded from your own server; loading an untrusted pickle can run arbitrary code. The response header X-Content-SHA256 lets you verify the file.</Callout></div>
      </Card>
    </div>
  );
}
