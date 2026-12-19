import PatternField from "../components/PatternField";
import { checkPattern } from "../lib/pattern";
import { RunStatistics, ModelDiagnostics } from "../components/PipelineDiagnostics";
import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../services/api";
import type { FeatureSummary, Job } from "../types/api";
import { Badge, Button, Callout, Card, Empty, ErrorNote, PageHeader, ProgressBar, Spinner, TableWrap, fmtDate, useAsync } from "../components/ui";
import { StageRail } from "../components/StageRail";
import { usePreferences } from "../preferences";
import { useConfirm } from "../components/confirm";

const inp = "mt-1 block w-full rounded border border-line bg-ink px-2 py-1.5 text-sm";
const num = `${inp} font-mono`;
const lab = "block text-sm text-slate-300";
const TERMINAL = ["completed", "failed", "cancelled"];
const MIN_CLUSTER_IMAGES = 10;                       // the backend refuses to cluster fewer images than this

/** Starts nothing by itself; shows live status for a job the user launched. */
/** Queued jobs can always be cancelled; running ones only for kinds that check for a cancel request. */
export const canCancel = (j: { status: string; kind: string }) =>
  j.status === "queued" || (j.status === "running" && ["preprocessing", "training", "validation"].includes(j.kind));

export function JobStatus({ id, onDone }: { id: number; onDone: () => void }) {
  const [job, setJob] = useState<Job>();
  const [err, setErr] = useState<string>();
  useEffect(() => {
    let live = true, t: ReturnType<typeof setTimeout>;
    const tick = async () => {
      try {
        const j = await api.job(id);
        if (!live) return;
        setJob(j);
        if (TERMINAL.includes(j.status)) { onDone(); return; }
      } catch (e) { if (live) setErr((e as Error).message); return; }
      t = setTimeout(tick, 1500);
    };
    tick();
    return () => { live = false; clearTimeout(t); };
  }, [id]); // eslint-disable-line react-hooks/exhaustive-deps
  if (err) return <ErrorNote message={err} />;
  if (!job) return <Spinner />;
  const pct = Math.round(job.progress * 100);
  return (
    <div className="mt-4 space-y-2 border-t border-line pt-3 text-sm">
      <div className="flex flex-wrap items-center gap-2">
        <span className="font-mono text-xs text-mute">Job #{job.id}</span><Badge value={job.status} />
        <span className="font-mono text-xs text-slate-300">{pct}%</span>
        {canCancel(job) && <Button variant="danger" onClick={() => api.cancelJob(id).then(setJob).catch((e) => setErr(e.message))}>Cancel</Button>}
      </div>
      <ProgressBar value={job.progress} label="Job progress" />
      {job.error && <ErrorNote message={job.error} />}
      {job.status === "completed" && job.result && <pre className="overflow-x-auto rounded border border-line bg-ink p-2 text-xs text-mute">{JSON.stringify(job.result, null, 1)}</pre>}
    </div>
  );
}

function Select<T extends { id: number }>({ label, items, value, onChange, render }: { label: string; items: T[]; value: string; onChange: (v: string) => void; render: (t: T) => string }) {
  return (
    <label className={lab}>{label}
      <select className={inp} value={value} onChange={(e) => onChange(e.target.value)}>
        <option value="">Select…</option>{items.map((i) => <option key={i.id} value={i.id}>{render(i)}</option>)}</select></label>
  );
}

export default function Pipeline() {
  const pre = useAsync(() => api.preRuns(), []);
  const models = useAsync(() => api.models(), []);
  const feats = useAsync(() => api.featRuns(), []);
  const [t, setT] = useState({ run: "", name: "", epochs: "80", batch: "32", lr: "0.0003", wd: "0.0001", latent: "128", val: "0.2", device: "auto", pattern: "" });
  const [x, setX] = useState({ run: "", model: "" });
  const [c, setC] = useState({ fe: "", comps: "2", space: "umap", seed: "42", stab: false, mcs: "", ms: "", nn: "", sel: "eom" });
  const { prefs, loaded } = usePreferences();
  useEffect(() => {                                   // start the forms from the researcher's saved defaults (Settings → Defaults)
    if (!loaded) return;
    const tr = prefs.training, cl = prefs.clustering;
    setT((v) => ({ ...v, epochs: String(tr.epochs), batch: String(tr.batch_size), lr: String(tr.learning_rate), wd: String(tr.weight_decay), latent: String(tr.latent_dim), val: String(tr.validation_fraction), device: tr.device }));
    setC((v) => ({ ...v, comps: String(cl.umap_components), space: cl.space, seed: String(cl.seed), stab: cl.stability_check, sel: cl.selection }));
  }, [loaded]); // eslint-disable-line react-hooks/exhaustive-deps
  const [open, setOpen] = useState<number | null>(null);
  const [summary, setSummary] = useState<FeatureSummary>();
  const [renaming, setRenaming] = useState<{ id: number; name: string } | null>(null);
  const [jobs, setJobs] = useState<{ train?: number; extract?: number; cluster?: number }>({});
  const [err, setErr] = useState<string>();
  const confirm = useConfirm();
  const guard = async (fn: () => Promise<void>) => { setErr(undefined); try { await fn(); } catch (e) { setErr((e as Error).message); } };

  const train = () => guard(async () => {
    if (!t.run || !t.name.trim()) throw new Error("Choose a preprocessing run and enter a model name.");
    const chk = checkPattern(t.pattern);
    if (chk.state === "bad") throw new Error(chk.message);
    const j = await api.startTraining({ preprocessing_run_id: Number(t.run), model_name: t.name.trim(), epochs: Number(t.epochs), batch_size: Number(t.batch),
      lr: Number(t.lr), weight_decay: Number(t.wd), latent_dim: Number(t.latent), val_fraction: Number(t.val), device: t.device, ...(t.pattern.trim() ? { group_pattern: t.pattern.trim() } : {}) });
    setJobs((s) => ({ ...s, train: j.id }));
  });
  const extract = () => guard(async () => {
    if (!x.run || !x.model) throw new Error("Choose a preprocessing run and a model.");
    const j = await api.startExtraction(Number(x.run), Number(x.model)); setJobs((s) => ({ ...s, extract: j.id }));
  });
  const selectedFeats = feats.data?.find((f) => String(f.id) === c.fe);
  const tooFewImages = !!selectedFeats && selectedFeats.n_images < MIN_CLUSTER_IMAGES;
  const cluster = () => guard(async () => {
    if (!c.fe) throw new Error("Choose a feature extraction.");
    if (tooFewImages) throw new Error(`Clustering needs at least ${MIN_CLUSTER_IMAGES} images; this extraction has ${selectedFeats!.n_images}.`);
    const j = await api.startClustering({ feature_extraction_id: Number(c.fe), umap_n_components: Number(c.comps), cluster_space: c.space, seed: Number(c.seed), run_stability: c.stab, selection_method: c.sel,
      ...(c.mcs.trim() ? { min_cluster_size: Number(c.mcs) } : {}), ...(c.ms.trim() ? { min_samples: Number(c.ms) } : {}), ...(c.nn.trim() ? { umap_n_neighbors: Number(c.nn) } : {}) });
    setJobs((s) => ({ ...s, cluster: j.id }));
  });

  const loadErr = pre.error ?? feats.error;
  const nPre = pre.data?.length ?? 0, nModels = models.data?.items.length ?? 0, nFeats = feats.data?.length ?? 0;
  const nAnalyses = feats.data?.reduce((n, f) => n + (f.n_clustering_runs ?? 0), 0) ?? 0;
  const busy = pre.loading || models.loading || feats.loading;

  return (
    <div className="space-y-6">
      <PageHeader title="Models & pipeline" description="Train an autoencoder on a preprocessing run, extract embeddings, then cluster them. Each stage saves a new, versioned result." />
      {loadErr && <ErrorNote message={loadErr} onRetry={() => { pre.reload(); feats.reload(); }} />}
      {err && <ErrorNote message={err} />}

      <StageRail label="Pipeline stages" stages={[
        { label: "Preprocess", value: busy ? "…" : nPre, note: nPre ? `${nPre === 1 ? "run" : "runs"} · set up per dataset` : "Start from a dataset", to: "/datasets" },
        { label: "Train", value: busy ? "…" : nModels, note: !nPre ? "Needs a preprocessing run" : nModels === 1 ? "model" : "models", blocked: !busy && !nPre, href: "#stage-train" },
        { label: "Extract", value: busy ? "…" : nFeats, note: !nPre || !nModels ? "Needs a model" : nFeats === 1 ? "extraction" : "extractions", blocked: !busy && (!nPre || !nModels), href: "#stage-extract" },
        { label: "Cluster", value: busy ? "…" : nAnalyses, note: !nFeats ? "Needs an extraction" : nAnalyses === 1 ? "analysis" : "analyses", blocked: !busy && !nFeats, href: "#stage-cluster" },
      ]} />

      <div id="stage-train" className="scroll-mt-20 space-y-4">
        <Card title="1  Train a model">
          {!pre.data?.length ? <p className="text-sm text-mute">Run preprocessing on a dataset first (Datasets → dataset → Run preprocessing).</p> : (<>
            <div className="space-y-4">
              <div className="grid gap-3 md:grid-cols-3">
                <Select label="Preprocessing run" items={pre.data} value={t.run} onChange={(v) => setT({ ...t, run: v })} render={(r) => `#${r.id} · ${r.n_images} imgs · ${String(r.config.preset)} ${String(r.config.target_size)}px`} />
                <label className={lab}>Model name<input className={inp} value={t.name} maxLength={200} onChange={(e) => setT({ ...t, name: e.target.value })} /></label>
                <label className={lab}>Device<select className={inp} value={t.device} onChange={(e) => setT({ ...t, device: e.target.value })}><option>auto</option><option>cpu</option><option>cuda</option></select></label>
              </div>
              <fieldset>
                <legend className="mb-2 text-xs font-medium text-mute">Hyperparameters</legend>
                <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-6">
                  {([["epochs", "Epochs"], ["batch", "Batch size"], ["lr", "Learning rate"], ["wd", "Weight decay"], ["latent", "Latent dimension"], ["val", "Validation fraction (0–0.5)"]] as const).map(([k, l]) => (
                    <label key={k} className={lab}>{l}<input className={num} value={t[k]} onChange={(e) => setT({ ...t, [k]: e.target.value })} /></label>))}
                </div>
              </fieldset>
              <div className="md:max-w-xl"><PatternField label="Validation group pattern (regular expression)" value={t.pattern} onChange={(v) => setT({ ...t, pattern: v })} optionalDefault="^(planet\\d+)_" /></div>
            </div>
            <div className="mt-4 flex flex-wrap items-center gap-3"><Button onClick={train}>Start training</Button>
              <span className="text-sm text-mute">Saves a new model each time; existing models are never overwritten. {Number(t.val) === 0 ? "No validation split: loss is training loss only." : "Validation split is grouped by simulation prefix."}</span></div>
            {jobs.train && <JobStatus key={jobs.train} id={jobs.train} onDone={models.reload} />}
          </>)}
        </Card>

        <Card title="Model library">
          {models.loading ? <Spinner /> : models.error ? <ErrorNote message={models.error} onRetry={models.reload} /> : !models.data?.items.length ? <Empty title="No trained models" hint="Train one above. Nothing is trained automatically." /> : (
            <TableWrap label="Trained models">
              <table>
                <thead><tr><th>ID</th><th>Name</th><th className="num">Latent</th><th className="num">Input</th><th className="num">Parameters</th><th className="num">Loss</th><th>Device</th><th className="num">Train/val</th><th>Created</th><th><span className="sr-only">Actions</span></th></tr></thead>
                <tbody>{models.data.items.map((m) => (
                  <tr key={m.id}><td className="font-mono">#{m.id}</td><td>{m.name}</td><td className="num">{m.latent_dim}</td><td className="num">{m.img_size}px</td><td className="num">{m.n_parameters.toLocaleString()}</td>
                    <td className="num" title="Best monitored loss (validation if a split was used, otherwise training)">{m.training_summary.best_monitored_loss?.toExponential(2) ?? "—"}</td>
                    <td>{m.training_summary.device ?? "—"}</td><td className="num">{m.training_summary.n_train ?? "—"}/{m.training_summary.n_val ?? 0}</td><td className="whitespace-nowrap text-mute">{fmtDate(m.created_at)}</td>
                    <td className="whitespace-nowrap text-right">
                      <Button variant="ghost" onClick={() => setRenaming({ id: m.id, name: m.name })}>Rename</Button>{" "}
                      <Button variant="danger" onClick={() => guard(async () => { if (!(await confirm({ title: "Delete model", message: `Delete model "${m.name}" and its checkpoint file? This cannot be undone.`, confirmLabel: "Delete model", tone: "danger" }))) return; await api.deleteModel(m.id); models.reload(); })}>Delete</Button></td></tr>))}</tbody>
              </table>
            </TableWrap>)}
        </Card>

        {renaming && (
          <Card title={`Rename model #${renaming.id}`}>
            <div className="flex flex-wrap items-end gap-3"><label className={`${lab} grow`}>Name<input aria-label="New model name" className={inp} maxLength={200} value={renaming.name} onChange={(e) => setRenaming({ ...renaming, name: e.target.value })} /></label>
              <Button onClick={() => guard(async () => { await api.renameModel(renaming.id, renaming.name); setRenaming(null); models.reload(); })} disabled={!renaming.name.trim()}>Save</Button>
              <Button variant="ghost" onClick={() => setRenaming(null)}>Cancel</Button></div>
          </Card>)}
      </div>

      {!!pre.data?.length && <RunStatistics runs={pre.data} />}
      {!!models.data?.items.length && <ModelDiagnostics models={models.data.items} runs={pre.data ?? []} />}

      <div id="stage-extract" className="scroll-mt-20 space-y-4">
        <Card title="2  Extract intent features">
          {!pre.data?.length || !models.data?.items.length ? <p className="text-sm text-mute">Needs a preprocessing run and a trained model.</p> : (<>
            <div className="grid gap-3 md:grid-cols-2">
              <Select label="Preprocessing run" items={pre.data} value={x.run} onChange={(v) => setX({ ...x, run: v })} render={(r) => `#${r.id} · ${r.n_images} imgs · ${String(r.config.target_size)}px`} />
              <Select label="Model" items={models.data.items} value={x.model} onChange={(v) => setX({ ...x, model: v })} render={(m) => `#${m.id} ${m.name} (latent ${m.latent_dim}, ${m.img_size}px)`} />
            </div>
            <div className="mt-4"><Button onClick={extract}>Extract features</Button></div>
            {jobs.extract && <JobStatus key={jobs.extract} id={jobs.extract} onDone={feats.reload} />}
          </>)}
        </Card>

        {!!feats.data?.length && (
          <Card title="3  Extracted features">
            <TableWrap label="Feature extractions">
              <table>
                <thead><tr><th>ID</th><th>Model</th><th className="num">Images</th><th className="num">Latent</th><th className="num">Analyses</th><th>Created</th><th><span className="sr-only">Actions</span></th></tr></thead>
                <tbody>{feats.data.map((f) => (
                  <tr key={f.id}><td className="font-mono">#{f.id}</td><td>{f.model_name ?? `#${f.model_version_id}`}</td><td className="num">{f.n_images}</td><td className="num">{f.latent_dim}</td><td className="num">{f.n_clustering_runs ?? 0}</td><td className="whitespace-nowrap text-mute">{fmtDate(f.created_at)}</td>
                    <td className="whitespace-nowrap text-right">
                      <Button variant="ghost" onClick={() => guard(async () => { if (open === f.id) { setOpen(null); return; } setSummary(await api.featureSummary(f.job_id)); setOpen(f.id); })}>{open === f.id ? "Hide summary" : "Summary"}</Button>
                      <a className="mx-2 text-accent underline underline-offset-2" href={api.featureCsvHref(f.job_id)} download>CSV</a>
                      <Button variant="danger" disabled={!!f.n_clustering_runs} title={f.n_clustering_runs ? "Delete the analyses that use these features first" : undefined}
                        onClick={() => guard(async () => { if (!(await confirm({ title: "Delete feature extraction", message: `Delete feature extraction #${f.id} and its saved embeddings?`, confirmLabel: "Delete extraction", tone: "danger" }))) return; await api.deleteFeature(f.id); if (open === f.id) setOpen(null); feats.reload(); })}>Delete</Button></td></tr>))}</tbody>
              </table>
            </TableWrap>
            {open !== null && summary?.stats && (
              <div className="mt-3 space-y-2 border-t border-line pt-3 text-sm" aria-label="Feature summary">
                <p className="font-mono text-xs text-slate-300">{summary.n_images} images × {summary.latent_dim} latent dimensions · mean {summary.stats.mean.toFixed(3)}, std {summary.stats.std.toFixed(3)}, range [{summary.stats.min.toFixed(2)}, {summary.stats.max.toFixed(2)}] · {summary.stats.n_constant_dims} constant dimension(s)</p>
                {summary.warnings?.map((w) => <Callout key={w} tone="warn" role="alert">{w}</Callout>)}
              </div>)}
          </Card>)}
      </div>

      <div id="stage-cluster" className="scroll-mt-20">
        <Card title="4  Cluster features">
          {!feats.data?.length ? <p className="text-sm text-mute">Needs a completed feature extraction.</p> : (<>
            <div className="space-y-4">
              <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-4">
                <Select label="Feature extraction" items={feats.data} value={c.fe} onChange={(v) => setC({ ...c, fe: v })} render={(f) => `#${f.id} · ${f.n_images} imgs · latent ${f.latent_dim}`} />
                <label className={lab}>UMAP dimensions<select className={inp} value={c.comps} onChange={(e) => setC({ ...c, comps: e.target.value })}><option>2</option><option>3</option></select></label>
                <label className={lab}>Cluster in<select className={inp} value={c.space} onChange={(e) => setC({ ...c, space: e.target.value })}><option value="umap">UMAP space (notebook default)</option><option value="latent">PCA latent space</option></select></label>
                <label className={lab}>Seed<input className={num} value={c.seed} onChange={(e) => setC({ ...c, seed: e.target.value })} /></label>
              </div>
              <fieldset>
                <legend className="mb-2 text-xs font-medium text-mute">HDBSCAN and UMAP parameters (blank = automatic)</legend>
                <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-4">
                  <label className={lab}>Min cluster size<input aria-label="Min cluster size" className={num} placeholder="auto" value={c.mcs} onChange={(e) => setC({ ...c, mcs: e.target.value })} /></label>
                  <label className={lab}>Min samples<input aria-label="Min samples" className={num} placeholder="auto" value={c.ms} onChange={(e) => setC({ ...c, ms: e.target.value })} /></label>
                  <label className={lab}>UMAP neighbours<input aria-label="UMAP neighbours" className={num} placeholder="auto" value={c.nn} onChange={(e) => setC({ ...c, nn: e.target.value })} /></label>
                  <label className={lab}>Selection<select aria-label="Cluster selection" className={inp} value={c.sel} onChange={(e) => setC({ ...c, sel: e.target.value })}><option value="eom">eom (default)</option><option value="leaf">leaf (finer clusters)</option></select></label>
                </div>
              </fieldset>
              <label className="flex items-center gap-2 text-sm text-slate-300"><input type="checkbox" checked={c.stab} onChange={(e) => setC({ ...c, stab: e.target.checked })} /> Also run seed-stability check (slower)</label>
            </div>
            <div className="mt-4 flex flex-wrap items-center gap-3"><Button onClick={cluster} disabled={tooFewImages}>Run clustering</Button>
              <span className="text-sm text-mute">The number of clusters is determined by HDBSCAN, not set by you.</span></div>
            {tooFewImages && <p role="alert" className="mt-2 text-sm text-warm">This extraction has {selectedFeats!.n_images} images, and clustering needs at least {MIN_CLUSTER_IMAGES}.
              Add more images to the dataset, then preprocess, train and extract features again.</p>}
            {jobs.cluster && <JobStatus key={jobs.cluster} id={jobs.cluster} onDone={() => undefined} />}
            {jobs.cluster && <p className="mt-2 text-sm">When completed, open the <Link className="text-accent underline underline-offset-2" to="/clusters">Cluster explorer</Link>.</p>}
          </>)}
        </Card>
      </div>

      <Callout tone="info">Clusters group images by morphology in the model&rsquo;s latent space. Candidate structures are not planet detections.</Callout>
    </div>
  );
}
