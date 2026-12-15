import { useMemo } from "react";
import { Link } from "react-router-dom";
import { api } from "../services/api";
import type { Assignment, Dataset } from "../types/api";
import Plot from "../components/Plot";
import { clusterName, colorOf } from "../lib/clusters";
import { Badge, Callout, Card, Empty, ErrorNote, LinkButton, PageHeader, Spinner, Stat, TableWrap, fmtDate, useAsync } from "../components/ui";

const countBy = <T,>(rows: T[], key: (r: T) => number | null | undefined, weight: (r: T) => number = () => 1) => {
  const m = new Map<number, number>();
  for (const r of rows) { const k = key(r); if (k != null) m.set(k, (m.get(k) ?? 0) + weight(r)); }
  return m;
};

/** Next action for a dataset, derived only from what already exists for it. */
function nextStep(d: Dataset, pre: number, feats: number, analyses: number): { label: string; to: string } {
  if (!d.n_images) return { label: "Upload FITS files", to: `/datasets/${d.id}` };
  if (!pre) return { label: "Run preprocessing", to: `/datasets/${d.id}` };
  if (!feats) return { label: "Extract features", to: "/pipeline" };
  if (!analyses) return { label: "Run clustering", to: "/pipeline" };
  return { label: "Explore clusters", to: "/clusters" };
}

export default function Dashboard() {
  const { data, error, loading, reload } = useAsync(async () => {
    const [ds, done, running, failed, recent, models, runs, preRuns, featRuns] = await Promise.all([
      api.datasets("", 200), api.jobs("completed", 1), api.jobs("running", 1), api.jobs("failed", 1),
      api.jobs(undefined, 6), api.models(), api.clusterRuns(), api.preRuns(), api.featRuns(),
    ]);
    const latestRun = runs[0];
    const clusterResults = latestRun ? await api.clusteringResults(latestRun.job_id) : undefined;
    const model = models.items[0];
    // A dashboard must remain usable before the first model has been trained.
    // Optional-chain the parsed summary itself: model?.training_summary alone
    // does not protect a subsequent `.history` access when model is undefined.
    const trainingSummary = model?.training_summary as
      | { history?: { train_loss?: number[]; val_loss?: (number | null)[]; lr?: number[] } }
      | null
      | undefined;
    const history = trainingSummary?.history;
    return { ds, done: done.total, running: running.total, failed: failed.total, recent: recent.items,
      images: ds.items.reduce((s, d) => s + d.n_images, 0), latestRun, clusterResults, model, history,
      preBy: countBy(preRuns, (r) => r.dataset_id), featBy: countBy(featRuns, (r) => r.dataset_id),
      anaBy: countBy(featRuns, (r) => r.dataset_id, (r) => r.n_clustering_runs ?? 0) };
  }, []);

  const traces = useMemo(() => {
    if (!data?.clusterResults) return [];
    const items = data.clusterResults.assignments.items as Assignment[];
    const labels = [...new Set(items.map((a) => a.label))].sort((a, b) => a - b);
    return labels.map((label) => {
      const pts = items.filter((a) => a.label === label);
      return { type: "scattergl", mode: "markers", name: clusterName(label),
        x: pts.map((a) => a.umap[0]), y: pts.map((a) => a.umap[1]), customdata: pts,
        marker: { color: colorOf(label), size: 8, opacity: 0.85 } };
    });
  }, [data]);
  const lossTrace = useMemo(() => {
    const values = data?.history?.train_loss ?? [];
    return values.length ? [{ type: "scatter", mode: "lines", name: "Training loss", x: values.map((_, i) => i + 1), y: values }] : [];
  }, [data]);

  if (loading) return <Spinner />;
  if (error || !data) return <ErrorNote message={error ?? "Could not load dashboard"} onRetry={reload} />;
  const clusters = data.clusterResults?.clusters ?? [];
  const totalPoints = Math.max(1, data.clusterResults?.assignments.total ?? 1);

  return (
    <div className="space-y-6">
      <PageHeader title="Overview" description="Dataset health, model training and the latest unsupervised analysis."
        actions={<LinkButton to="/pipeline" variant="primary">Open pipeline</LinkButton>} />

      <section aria-label="Totals" className="rounded-lg border border-line bg-panel p-4">
        <dl className="grid grid-cols-2 gap-x-6 gap-y-4 sm:grid-cols-3 xl:grid-cols-5">
          <Stat label="Datasets" value={data.ds.total} />
          <Stat label="FITS images" value={data.images} />
          <Stat label="Completed jobs" value={data.done} />
          <Stat label="Running jobs" value={data.running} />
          <Stat label="Failed jobs" value={data.failed} />
        </dl>
      </section>

      <Card title="Datasets by pipeline stage" action={<Link className="text-sm text-accent underline underline-offset-2" to="/datasets">All datasets</Link>}>
        {data.ds.items.length === 0 ? <Empty title="No datasets yet" hint="Create a dataset and upload FITS files to begin." action={<Link className="text-accent underline underline-offset-2" to="/datasets">Create a dataset</Link>} /> : (
          <TableWrap label="Datasets and how far each has progressed">
            <table>
              <thead><tr><th>Dataset</th><th>Source</th><th className="num">Images</th><th className="num">Preprocessed</th><th className="num">Extracted</th><th className="num">Analyses</th><th>Next step</th></tr></thead>
              <tbody>{data.ds.items.slice(0, 8).map((d) => {
                const pre = data.preBy.get(d.id) ?? 0, feats = data.featBy.get(d.id) ?? 0, ana = data.anaBy.get(d.id) ?? 0, next = nextStep(d, pre, feats, ana);
                return (
                  <tr key={d.id}>
                    <td><Link to={`/datasets/${d.id}`} className="font-medium hover:underline">{d.name}</Link></td>
                    <td><Badge value={d.source} /></td>
                    <td className="num">{d.n_images}</td><td className="num">{pre}</td><td className="num">{feats}</td><td className="num">{ana}</td>
                    <td><Link className="text-accent underline underline-offset-2" to={next.to}>{next.label}</Link></td>
                  </tr>);
              })}</tbody>
            </table>
          </TableWrap>)}
      </Card>

      <div className="grid gap-4 lg:grid-cols-[minmax(0,1fr)_22rem]">
        <div className="min-w-0 space-y-4">
          <Card title="Latest UMAP cluster map" action={<Link className="text-sm text-accent underline underline-offset-2" to="/clusters">Explore clusters</Link>}>
            {!data.latestRun || !data.clusterResults
              ? <Empty title="No clustering results yet" hint="Run the complete pipeline to populate this view." action={<Link className="text-accent underline underline-offset-2" to="/pipeline">Open Models &amp; pipeline</Link>} />
              : <><Plot data={traces} layout={{ xaxis: { title: "UMAP-1" }, yaxis: { title: "UMAP-2" } }} height={340} />
                <p className="mt-2 text-sm text-mute">Job #{data.latestRun.job_id} · {data.latestRun.n_clusters} clusters · {(data.latestRun.noise_fraction * 100).toFixed(1)}% noise. UMAP is a visualization, not physical proof.</p></>}
          </Card>

          <Card title="Recent activity" action={<Link className="text-sm text-accent underline underline-offset-2" to="/jobs">All jobs</Link>}>
            {data.recent.length === 0 ? <Empty title="No jobs yet" /> : (
              <TableWrap label="Most recent jobs">
                <table>
                  <thead><tr><th>Job</th><th>Kind</th><th>Status</th><th>Created</th></tr></thead>
                  <tbody>{data.recent.map((j) => (
                    <tr key={j.id}><td className="font-mono">#{j.id}</td><td>{j.kind}</td><td><Badge value={j.status} /></td><td className="whitespace-nowrap text-mute">{fmtDate(j.created_at)}</td></tr>))}</tbody>
                </table>
              </TableWrap>)}
          </Card>
        </div>

        <div className="min-w-0 space-y-4">
          <Card title="Latest cluster sizes">
            {!clusters.length ? <Empty title="No cluster groups yet" /> : (
              <ul className="space-y-3">{clusters.map((c) => (
                <li key={c.id}>
                  <div className="flex items-center justify-between gap-2 text-sm"><span className="inline-flex items-center gap-2"><span className="inline-block h-3 w-3 rounded-sm" style={{ background: colorOf(c.label) }} aria-hidden="true" />{clusterName(c.label)}</span><span className="font-mono">{c.size}</span></div>
                  <div className="mt-1 h-1.5 rounded bg-raised"><div className="h-1.5 rounded" style={{ width: `${Math.max(2, (c.size / totalPoints) * 100)}%`, background: colorOf(c.label) }} /></div>
                </li>))}</ul>)}
          </Card>

          <Card title="Latest model training">
            {!data.model ? <Empty title="No trained model yet" /> : <div className="space-y-2 text-sm">
              <div className="font-mono font-medium">#{data.model.id}: {data.model.name}</div>
              <div className="font-mono text-mute">Latent {data.model.latent_dim} · {data.model.img_size}px · {data.model.n_parameters.toLocaleString()} parameters</div>
              <div className="font-mono">Best monitored loss: <strong>{data.model.training_summary.best_monitored_loss?.toExponential(3) ?? "—"}</strong></div>
              {lossTrace.length > 0 && <Plot data={lossTrace} layout={{ xaxis: { title: "Epoch" }, yaxis: { title: "Loss", type: "log" } }} height={190} />}
              <p className="text-mute">Training loss is not a substitute for independent test performance.</p></div>}
          </Card>
        </div>
      </div>

      <Callout tone="info">Clusters describe learned image-feature groupings. Rings, gaps, spirals and morphology candidates are not planet detections.</Callout>
    </div>
  );
}
