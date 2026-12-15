import PatternField from "../components/PatternField";
import { checkPattern } from "../lib/pattern";
import { useState } from "react";
import { AlertTriangle, CheckCircle2 } from "lucide-react";
import { api } from "../services/api";
import type { ExternalMetrics, HeldoutResults, Job, ValRun } from "../types/api";
import { Badge, Button, Callout, Card, Empty, ErrorNote, LinkButton, PageHeader, Spinner, Stat, TableWrap, fmtDate, useAsync } from "../components/ui";
import { JobStatus } from "./Pipeline";

const EXPERIMENTS = [["rotation", "Rotation"], ["noise", "Noise"], ["brightness", "Brightness"], ["resolution", "Resolution"]] as const;
const inp = "mt-1 block w-full rounded border border-line bg-ink px-2 py-1.5 text-sm";
const num = `${inp} font-mono`;
const lab = "block text-sm text-slate-300";
const n3 = (v: unknown) => (typeof v === "number" ? v.toFixed(3) : "—");
const e2 = (v: number) => v.toExponential(2);
/** Where each unfinished check can be done. Anchors point at the cards below; routes at other pages. */
const NEXT_STEP: Record<string, { label: string; to?: string; href?: string }> = {
  group_split: { label: "Train with a validation split", to: "/pipeline" },
  independent_test: { label: "Run held-out evaluation", href: "#validation-heldout" },
  rotation: { label: "Run experiments", href: "#validation-robustness" },
  noise: { label: "Run experiments", href: "#validation-robustness" },
  brightness: { label: "Run experiments", href: "#validation-robustness" },
  resolution: { label: "Run experiments", href: "#validation-robustness" },
  cluster_stability: { label: "Run clustering with the stability check", to: "/pipeline" },
  hdbscan_sensitivity: { label: "Run sweep", href: "#validation-sweep" },
  simulation_truth: { label: "Compare with a reference", href: "#validation-external" },
  real_data: { label: "Open datasets", to: "/datasets" },
};
const DEFAULT_REFERENCE_PATTERN = "^(planet\\d+)_";   // same default as training's validation grouping

/** Flatten a result into [setting, mean, min] rows. */
function rows(v: ValRun): [string, unknown, unknown][] {
  const c = v.results.consistency as Record<string, unknown>;
  if (v.kind === "rotation") return Object.entries((c.per_angle ?? {}) as Record<string, { mean: number; min: number }>).map(([a, r]) => [`${a}°`, r.mean, r.min]);
  if (v.kind === "resolution") return [["2× degradation", c.mean, c.min]];
  return Object.entries(c as Record<string, { mean: number; min: number }>).map(([k, r]) => [`${v.kind === "noise" ? "σ" : "×"}${k}`, r.mean, r.min]);
}

export default function Validation() {
  const check = useAsync(() => api.checklist(), []);
  const results = useAsync(() => api.validationResults(), []);
  const models = useAsync(() => api.models(), []);
  const pre = useAsync(() => api.preRuns(), []);
  const runs = useAsync(() => api.clusterRuns(), []);
  const feats = useAsync(() => api.featRuns(), []);
  const [f, setF] = useState({ model: "", run: "", exp: EXPERIMENTS.map(([k]) => k) as string[], max: "100" });
  const [sw, setSw] = useState({ fe: "", sizes: "3, 5, 8, 12" });
  const [swJob, setSwJob] = useState<number>();
  const [swRes, setSwRes] = useState<Job["result"]>(null);
  const [swErr, setSwErr] = useState<string>();
  const [job, setJob] = useState<number>();
  const [err, setErr] = useState<string>();
  const refresh = () => { check.reload(); results.reload(); };

  const [h, setH] = useState({ model: "", run: "", max: "100" });
  const [hJob, setHJob] = useState<number>();
  const [hErr, setHErr] = useState<string>();
  const heldModel = models.data?.items.find((m) => m.id === Number(h.model));
  const heldRuns = (pre.data ?? []).filter((r) => !heldModel || r.dataset_id !== heldModel.dataset_id);   // the server enforces this too
  const startHeldout = async () => {
    setHErr(undefined);
    try {
      if (!h.model || !h.run) throw new Error("Choose a model and a preprocessing run from a different dataset.");
      setHJob((await api.startHeldout({ model_version_id: Number(h.model), preprocessing_run_id: Number(h.run), max_images: Number(h.max) })).id);
    } catch (e) { setHErr((e as Error).message); }
  };

  const [ex, setEx] = useState({ run: "", pattern: DEFAULT_REFERENCE_PATTERN });
  const [exRes, setExRes] = useState<ExternalMetrics>();
  const [exErr, setExErr] = useState<string>();
  const [exBusy, setExBusy] = useState(false);
  const compare = async () => {
    setExErr(undefined); setExRes(undefined);
    if (!ex.run) { setExErr("Choose a clustering run."); return; }
    const chk = checkPattern(ex.pattern);
    if (chk.state === "empty") { setExErr("Enter a reference pattern."); return; }
    if (chk.state === "bad") { setExErr(chk.message); return; }
    setExBusy(true);
    try { setExRes(await api.recordExternal(Number(ex.run), ex.pattern)); refresh(); }
    catch (e) { setExErr((e as Error).message); }
    finally { setExBusy(false); }
  };

  const startSweep = async () => {
    setSwErr(undefined); setSwRes(null);
    try {
      const sizes = sw.sizes.split(",").map((s) => Number(s.trim())).filter((n) => Number.isInteger(n) && n >= 2);
      if (!sw.fe || !sizes.length) throw new Error("Choose a feature extraction and enter integer sizes ≥ 2, e.g. 3, 5, 8.");
      setSwJob((await api.startSensitivity(Number(sw.fe), sizes)).id);
    } catch (e) { setSwErr((e as Error).message); }
  };
  const start = async () => {
    setErr(undefined);
    try {
      if (!f.model || !f.run || !f.exp.length) throw new Error("Choose a model, a preprocessing run and at least one experiment.");
      setJob((await api.startValidation({ model_version_id: Number(f.model), preprocessing_run_id: Number(f.run), experiments: f.exp, max_images: Number(f.max) })).id);
    } catch (e) { setErr((e as Error).message); }
  };

  const items = check.data ?? [];
  const trackable = items.filter((i) => i.status === "completed" || i.status === "pending");   // checks that stored evidence can satisfy
  const evidenced = trackable.filter((i) => i.status === "completed").length;
  const robust = results.data?.filter((v) => v.kind !== "heldout" && v.kind !== "external") ?? [];
  const external = results.data?.filter((v) => v.kind === "external") ?? [];
  const heldout = results.data?.filter((v) => v.kind === "heldout") ?? [];
  const nDatasets = new Set((pre.data ?? []).map((r) => r.dataset_id)).size;
  return (
    <div className="space-y-6">
      <PageHeader title="Validation & evaluation" description="Status is derived from experiments actually stored in the database. Anything without evidence is shown as pending." />

      <Card title="Scientific validation checklist" action={!check.loading && !check.error && items.length > 0 ? <span className="font-mono text-sm text-mute">{evidenced} of {trackable.length} automatic checks with stored evidence</span> : undefined}>
        {check.loading ? <Spinner /> : check.error ? <ErrorNote message={check.error} onRetry={check.reload} /> : (
          <TableWrap label="Validation checklist">
            <table>
              <thead><tr><th>Check</th><th>Status</th><th>Next step</th></tr></thead>
              <tbody>{items.map((i) => { const step = i.status === "completed" ? undefined : NEXT_STEP[i.key]; return (
                <tr key={i.key}><td><div className="font-medium">{i.label}</div><div className="text-sm text-mute">{i.detail}</div></td><td className="align-top"><Badge value={i.status} /></td>
                  <td className="align-top">{step && <LinkButton variant="ghost" to={step.to} href={step.href} aria-label={`${step.label}: ${i.label}`}>{step.label}</LinkButton>}</td></tr>); })}</tbody>
            </table>
          </TableWrap>)}
      </Card>

      <div className="grid items-start gap-4 xl:grid-cols-2">
        <Card id="validation-robustness" title="Run robustness experiments">
          {!models.data?.items.length || !pre.data?.length ? <p className="text-sm text-mute">Needs a trained model and a preprocessing run.</p> : (<>
            <div className="grid gap-3 sm:grid-cols-2">
              <label className={lab}>Model<select className={inp} value={f.model} onChange={(e) => setF({ ...f, model: e.target.value })}><option value="">Select…</option>{models.data.items.map((m) => <option key={m.id} value={m.id}>#{m.id} {m.name} ({m.img_size}px)</option>)}</select></label>
              <label className={lab}>Preprocessing run<select className={inp} value={f.run} onChange={(e) => setF({ ...f, run: e.target.value })}><option value="">Select…</option>{pre.data.map((r) => <option key={r.id} value={r.id}>#{r.id} · {r.n_images} imgs · {String(r.config.target_size)}px</option>)}</select></label>
              <label className={lab}>Max images sampled<input className={num} value={f.max} onChange={(e) => setF({ ...f, max: e.target.value })} /></label>
            </div>
            <fieldset className="mt-4">
              <legend className="mb-1 text-xs font-medium text-mute">Experiments</legend>
              <div className="flex flex-wrap gap-x-5 gap-y-1">{EXPERIMENTS.map(([key, label]) => (
                <label key={key} className="flex min-h-9 items-center gap-2 text-sm text-slate-300"><input type="checkbox" checked={f.exp.includes(key)} onChange={(e) => setF({ ...f, exp: e.target.checked ? [...f.exp, key] : f.exp.filter((y) => y !== key) })} />{label}</label>))}</div>
            </fieldset>
            <div className="mt-4"><Button onClick={start}>Run experiments</Button></div>
            {err && <div className="mt-3"><ErrorNote message={err} /></div>}
            {job && <JobStatus key={job} id={job} onDone={refresh} />}
          </>)}
        </Card>

        <Card id="validation-sweep" title="HDBSCAN parameter sensitivity">
          {!feats.data?.length ? <p className="text-sm text-mute">Needs a feature extraction.</p> : (<>
            <div className="grid gap-3 sm:grid-cols-2">
              <label className={lab}>Feature extraction<select className={inp} value={sw.fe} onChange={(e) => setSw({ ...sw, fe: e.target.value })}><option value="">Select…</option>{feats.data.map((x) => <option key={x.id} value={x.id}>#{x.id} · {x.n_images} imgs</option>)}</select></label>
              <label className={lab}>min_cluster_size values<input className={num} value={sw.sizes} onChange={(e) => setSw({ ...sw, sizes: e.target.value })} /></label>
            </div>
            <div className="mt-4"><Button onClick={startSweep}>Run sweep</Button></div>
            {swErr && <div className="mt-3"><ErrorNote message={swErr} /></div>}
            {swJob && <JobStatus key={swJob} id={swJob} onDone={async () => { refresh(); setSwRes((await api.job(swJob)).result); }} />}
            {swRes && (<div className="mt-4">
              <TableWrap label="Parameter sweep results"><table>
                <thead><tr><th className="num">min_cluster_size</th><th className="num">min_samples</th><th className="num">Clusters</th><th className="num">Noise</th><th className="num">ARI vs baseline</th></tr></thead>
                <tbody>{(swRes.rows as { min_cluster_size: number; min_samples: number; n_clusters: number; noise_fraction: number; ari_vs_baseline: number }[]).map((r, i) => (
                  <tr key={i}><td className="num">{r.min_cluster_size}</td><td className="num">{r.min_samples}</td><td className="num">{r.n_clusters}</td><td className="num">{(r.noise_fraction * 100).toFixed(1)}%</td><td className="num">{r.ari_vs_baseline.toFixed(3)}</td></tr>))}</tbody></table></TableWrap>
              <p className="mt-2 text-sm text-mute">{String(swRes.note)} Baseline: <span className="font-mono">{JSON.stringify(swRes.baseline)}</span></p></div>)}
          </>)}
        </Card>
      </div>

      <div className="grid items-start gap-4 xl:grid-cols-2">
        <Card id="validation-heldout" title="Held-out dataset evaluation">
          {!models.data?.items.length || nDatasets < 2 ? <p className="text-sm text-mute">Needs a trained model and a preprocessing run from a second dataset that the model was not trained on.</p> : (<>
            <p className="mb-3 text-sm text-mute">Measures reconstruction error on a different dataset and compares it with the model&rsquo;s own training data. Images that also appear in the training dataset are counted.</p>
            <div className="grid gap-3 sm:grid-cols-2">
              <label className={lab}>Model to evaluate<select className={inp} value={h.model} onChange={(e) => setH({ ...h, model: e.target.value, run: "" })}><option value="">Select…</option>{models.data.items.map((m) => <option key={m.id} value={m.id}>#{m.id} {m.name} ({m.img_size}px)</option>)}</select></label>
              <label className={lab}>Held-out preprocessing run<select className={inp} value={h.run} onChange={(e) => setH({ ...h, run: e.target.value })}><option value="">Select…</option>{heldRuns.map((r) => <option key={r.id} value={r.id}>#{r.id} · dataset {r.dataset_id} · {r.n_images} imgs · {String(r.config.target_size)}px</option>)}</select></label>
              <label className={lab}>Images to sample<input className={num} value={h.max} onChange={(e) => setH({ ...h, max: e.target.value })} /></label>
            </div>
            <div className="mt-4"><Button onClick={startHeldout}>Run held-out evaluation</Button></div>
            {hErr && <div className="mt-3"><ErrorNote message={hErr} /></div>}
            {hJob && <JobStatus key={hJob} id={hJob} onDone={refresh} />}
          </>)}
        </Card>

        <Card id="validation-external" title="Comparison with known simulation properties">
          {!runs.data?.length ? <p className="text-sm text-mute">Needs a completed clustering run.</p> : (<>
            <p className="mb-3 text-sm text-mute">Compares a clustering run with a reference grouping you define from filenames, such as the simulation name. The score is only meaningful if the pattern encodes a real physical property. Each comparison is stored with the pattern it used.</p>
            <div className="grid items-start gap-3 sm:grid-cols-2">
              <label className={lab}>Clustering run<select className={inp} value={ex.run} onChange={(e) => setEx({ ...ex, run: e.target.value })}><option value="">Select…</option>{runs.data.map((r) => <option key={r.id} value={r.job_id}>Job #{r.job_id} · {r.n_clusters} clusters</option>)}</select></label>
              <PatternField label="Reference pattern (regular expression)" value={ex.pattern} onChange={(v) => setEx({ ...ex, pattern: v })} />
            </div>
            <div className="mt-4"><Button onClick={compare} loading={exBusy}>Compare with reference</Button></div>
            {exErr && <div className="mt-3"><ErrorNote message={exErr} /></div>}
            {exRes && (<div className="mt-4 space-y-3">
              <dl className="grid grid-cols-2 gap-x-6 gap-y-3 sm:grid-cols-4">
                <Stat label="ARI" value={exRes.ari.toFixed(3)} /><Stat label="NMI" value={exRes.nmi.toFixed(3)} /><Stat label="Purity" value={exRes.purity.toFixed(3)} /><Stat label="Reference groups" value={exRes.n_reference_groups} />
              </dl>
              <p className="text-sm text-mute">{exRes.note}</p>
            </div>)}
          </>)}
        </Card>
      </div>

      <Card title="Robustness results (embedding cosine similarity, original vs perturbed)">
        {results.loading ? <Spinner /> : results.error ? <ErrorNote message={results.error} onRetry={results.reload} /> : !robust.length ? <Empty title="No experiments run yet" hint="Run robustness experiments above; results appear here with their baseline." /> : (<>
          <TableWrap label="Robustness results">
            <table>
              <thead><tr><th>Model</th><th>Experiment</th><th>Setting</th><th className="num">Mean</th><th className="num">Min</th><th className="num">Between-image baseline</th><th>Reading</th><th>When</th></tr></thead>
              <tbody>{robust.flatMap((v) => rows(v).map(([s, m, mn], i) => {
                const base = v.results.baseline_between_images_mean_cosine;
                const gap = typeof m === "number" ? m - base : NaN;
                return (<tr key={`${v.id}-${i}`}><td className="font-mono">#{v.model_version_id}</td><td>{v.kind}</td><td className="font-mono">{s}</td><td className="num">{n3(m)}</td><td className="num">{n3(mn)}</td><td className="num">{n3(base)}</td>
                  <td>{Number.isNaN(gap) ? "—" : gap < 0.05
                    ? <span className="inline-flex items-center gap-1 text-warm"><AlertTriangle className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />uninformative: baseline ≈ consistency</span>
                    : <span className="inline-flex items-center gap-1 text-ok"><CheckCircle2 className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />above baseline</span>}</td>
                  <td className="whitespace-nowrap text-mute">{fmtDate(v.created_at)}</td></tr>);
              }))}</tbody>
            </table>
          </TableWrap>
          <div className="mt-3"><Callout tone="info">High consistency only means something if embeddings of different images are clearly less similar than a perturbed copy of the same image. These are robustness measurements, not detection performance.</Callout></div>
        </>)}
      </Card>

      {external.length > 0 && (
        <Card title="Reference comparison results (clustering run vs filename-derived reference)">
          <TableWrap label="Reference comparison results">
            <table>
              <thead><tr><th>Clustering run</th><th>Reference pattern</th><th className="num">Reference groups</th><th className="num">ARI</th><th className="num">NMI</th><th className="num">Purity</th><th>When</th></tr></thead>
              <tbody>{external.map((v) => { const r = v.results as unknown as ExternalMetrics; return (
                <tr key={v.id}><td className="font-mono">Job #{String(v.params.clustering_job_id)}</td><td className="font-mono">{String(v.params.pattern)}</td><td className="num">{r.n_reference_groups}</td>
                  <td className="num">{r.ari.toFixed(3)}</td><td className="num">{r.nmi.toFixed(3)}</td><td className="num">{r.purity.toFixed(3)}</td><td className="whitespace-nowrap text-mute">{fmtDate(v.created_at)}</td></tr>); })}</tbody>
            </table>
          </TableWrap>
          <p className="mt-2 text-sm text-mute">The reference comes from the filename pattern, so these scores are only as meaningful as that pattern. They are not planet-detection performance.</p>
        </Card>)}

      {heldout.length > 0 && (
        <Card title="Held-out evaluation results (mean squared reconstruction error)">
          <TableWrap label="Held-out evaluation results">
            <table>
              <thead><tr><th>Model</th><th>Held-out dataset</th><th className="num">Training error</th><th className="num">Held-out error</th><th className="num">Held-out ÷ training</th><th className="num">Held-out images</th><th>Shared with training</th><th>When</th></tr></thead>
              <tbody>{heldout.map((v) => { const r = v.results as unknown as HeldoutResults; return (
                <tr key={v.id}><td className="font-mono">#{v.model_version_id}</td><td className="font-mono">#{String(v.params.heldout_dataset_id)}</td>
                  <td className="num">{e2(r.train.mean)}</td><td className="num">{e2(r.heldout.mean)}</td><td className="num">{r.mean_ratio === null ? "—" : r.mean_ratio.toFixed(2)}</td><td className="num">{r.heldout.n}</td>
                  <td>{r.n_overlapping_with_training > 0
                    ? <span className="inline-flex items-center gap-1 text-warm"><AlertTriangle className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />{r.n_overlapping_with_training} also in training data</span>
                    : <span className="inline-flex items-center gap-1 text-ok"><CheckCircle2 className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />none</span>}</td>
                  <td className="whitespace-nowrap text-mute">{fmtDate(v.created_at)}</td></tr>); })}</tbody>
            </table>
          </TableWrap>
          <p className="mt-2 text-sm text-mute">A ratio well above 1 means the model reconstructs unseen data worse than its training data. It measures reconstruction fidelity, not scientific validity. The training baseline may include images held out for validation.</p>
        </Card>)}

      <Card title="Clustering runs compared">
        {runs.loading ? <Spinner /> : runs.error ? <ErrorNote message={runs.error} onRetry={runs.reload} /> : !runs.data?.length ? <Empty title="No clustering runs yet" hint="Run clustering from Models & pipeline." /> : (<>
          <TableWrap label="Clustering runs compared">
            <table>
              <thead><tr><th>Run</th><th>Space</th><th className="num">Min size</th><th className="num">Seed</th><th className="num">Clusters</th><th className="num">Noise</th><th className="num">Silhouette</th><th className="num">Davies–Bouldin</th><th className="num">Stability (ARI)</th></tr></thead>
              <tbody>{runs.data.map((r) => (
                <tr key={r.id}><td className="font-mono">#{r.job_id}</td><td>{r.space}</td><td className="num">{r.min_cluster_size}</td><td className="num">{r.seed}</td><td className="num">{r.n_clusters}</td><td className="num">{(r.noise_fraction * 100).toFixed(1)}%</td><td className="num">{n3(r.silhouette)}</td><td className="num">{n3(r.davies_bouldin)}</td><td className="num">{n3(r.stability_ari_mean)}</td></tr>))}</tbody>
            </table>
          </TableWrap>
          <p className="mt-2 text-sm text-mute">Silhouette and Davies–Bouldin are internal measures in the clustered space. They are not accuracy and do not measure physical correctness.</p>
        </>)}
      </Card>
    </div>
  );
}
