import { useMemo, useState } from "react";
import { api } from "../services/api";
import type { ModelRec, PreRun } from "../types/api";
import Plot from "./Plot";
import { Callout, Card, ErrorNote, Spinner, useAsync } from "./ui";

const sel = "mt-1 block w-full rounded border border-line bg-ink px-2 py-1.5 text-sm";
const hist = (title: string, x: number[], color: string) => (
  <div key={title}>
    <h3 className="mb-1 text-sm font-semibold">{title}</h3>
    <Plot height={220} data={[{ type: "histogram", x, nbinsx: 30, marker: { color, line: { color: "rgba(255,255,255,.4)", width: 0.5 } }, name: title }]}
      layout={{ xaxis: { title }, yaxis: { title: "Count" }, margin: { t: 10, l: 45, r: 10, b: 40 }, showlegend: false, shapes: [{ type: "line", yref: "paper", y0: 0, y1: 1, x0: x.reduce((a, b) => a + b, 0) / x.length, x1: x.reduce((a, b) => a + b, 0) / x.length, line: { dash: "dash", width: 1, color: "#8b95a1" } }] }} />
  </div>
);

/** Dataset-level pixel statistics and a reproducible random sample of what the model will see (notebook §1.3). */
export function RunStatistics({ runs }: { runs: PreRun[] }) {
  const [run, setRun] = useState("");
  const [seed, setSeed] = useState(0);
  const stats = useAsync(() => (run ? api.pixelStats(Number(run)) : Promise.resolve(undefined)), [run]);
  return (
    <Card title="Dataset pixel statistics and sample images" action={<button type="button" className="text-sm text-accent underline underline-offset-2" onClick={() => setSeed(seed + 1)} disabled={!run}>New random sample</button>}>
      <label className="block max-w-md text-sm text-slate-300">Preprocessing run
        <select className={sel} value={run} onChange={(e) => setRun(e.target.value)}>
          <option value="">Select…</option>{runs.map((r) => <option key={r.id} value={r.id}>#{r.id} · {r.n_images} images · {String(r.config.target_size)} px</option>)}</select></label>
      {!run ? <p className="mt-3 text-sm text-mute">Choose a preprocessing run to inspect.</p> : stats.loading ? <div className="mt-3"><Spinner /></div> : stats.error || !stats.data ? <ErrorNote message={stats.error ?? "Unavailable"} onRetry={stats.reload} /> : (<>
        <div className="mt-4 grid gap-4 md:grid-cols-3">
          {hist("Mean pixel intensity", stats.data.mean, "#457B9D")}{hist("Pixel std dev", stats.data.std, "#F4A261")}{hist("Peak intensity", stats.data.peak, "#2A9D8F")}
        </div>
        <p className="mt-2 text-sm text-mute">{stats.data.note} Dashed line = mean over {stats.data.n} images. Peak values piling up near 1 are expected from per-image peak or ZScale scaling.</p>
        <img className="mt-4 w-full max-w-3xl rounded bg-black" alt={`Random sample of preprocessed images from run ${run}, seed ${seed}`} src={api.sampleGridUrl(Number(run), 16, seed)} />
        <p className="mt-1 text-sm text-mute">Random sample of 16 preprocessed images (seed {seed}); the same seed always shows the same images.</p>
      </>)}
    </Card>
  );
}

const curve = (title: string, y: (number | null)[], name: string, log: boolean, extra?: { y: (number | null)[]; name: string }) => (
  <div><h3 className="mb-1 text-sm font-semibold">{title}</h3>
    <Plot height={260} data={[{ type: "scatter", mode: "lines", name, x: y.map((_, i) => i + 1), y }, ...(extra ? [{ type: "scatter", mode: "lines", name: extra.name, x: extra.y.map((_, i) => i + 1), y: extra.y, connectgaps: false }] : [])]}
      layout={{ xaxis: { title: "Epoch" }, yaxis: { title: title, type: log ? "log" : "linear" }, margin: { t: 10, l: 60, r: 10, b: 40 }, showlegend: Boolean(extra) }} /></div>
);

/** Training curves, learning-rate schedule, input/reconstruction/residual and checkpoint download for one model. */
export function ModelDiagnostics({ models, runs }: { models: ModelRec[]; runs: PreRun[] }) {
  const [id, setId] = useState(models.length ? String(models[0].id) : "");
  const [run, setRun] = useState("");
  const [seed, setSeed] = useState(0);
  const model = models.find((m) => m.id === Number(id));
  const compatible = useMemo(() => runs.filter((r) => model && Number(r.config.target_size) === model.img_size), [runs, model]);
  const h = model?.training_summary.history;
  const hasVal = Boolean(h?.val_loss.some((v) => v !== null));
  return (
    <Card title="Model diagnostics">
      <div className="grid gap-3 md:grid-cols-2">
        <label className="block text-sm text-slate-300">Model
          <select className={sel} value={id} onChange={(e) => { setId(e.target.value); setRun(""); }}>
            {models.map((m) => <option key={m.id} value={m.id}>#{m.id} · {m.name}</option>)}</select></label>
        <label className="block text-sm text-slate-300">Preprocessing run for reconstructions
          <select className={sel} value={run} onChange={(e) => setRun(e.target.value)} disabled={!compatible.length}>
            <option value="">{compatible.length ? "Select…" : `No run at ${model?.img_size ?? "?"} px`}</option>
            {compatible.map((r) => <option key={r.id} value={r.id}>#{r.id} · {r.n_images} images</option>)}</select></label>
      </div>
      {!model ? null : (<>
        {h?.train_loss?.length ? (
          <div className="mt-4 grid gap-4 md:grid-cols-2">
            {curve("Loss (MSE + gradient)", h.train_loss, "train", true, hasVal ? { y: h.val_loss, name: "validation" } : undefined)}
            {curve("Learning rate", h.lr, "lr", true)}
          </div>) : <div className="mt-4"><Callout tone="info">No training history was stored for this model.</Callout></div>}
        {h?.lr?.length ? <p className="mt-2 text-sm text-mute">The learning-rate curve shows the warm-up and cosine-annealing schedule that was actually applied; the loss is plotted on a log axis.</p> : null}
        <div className="mt-4 border-t border-line pt-4">
          <h3 className="mb-2 text-sm font-semibold">Input · reconstruction · residual</h3>
          {!run ? <p className="text-sm text-mute">Choose a preprocessing run of the same size to see how the autoencoder reconstructs random images.</p> : (<>
            <img className="w-full max-w-4xl rounded bg-black" alt={`Input, reconstruction and residual for six random images, model ${model.id}, seed ${seed}`} src={api.reconstructionUrl(model.id, Number(run), 6, seed)} />
            <p className="mt-1 text-sm text-mute">Residuals show what the encoder did not capture (rings, gaps and spirals show up here when reconstructions are smooth).
              <button type="button" className="ml-2 text-accent underline underline-offset-2" onClick={() => setSeed(seed + 1)}>Show other images</button></p></>)}
        </div>
        <div className="mt-4 border-t border-line pt-4 text-sm">
          <a className="text-accent underline underline-offset-2" href={api.checkpointUrl(model.id)} download>Download model checkpoint (.pt)</a>
          <span className="ml-2 text-mute">PyTorch state dict; the response header X-Content-SHA256 gives its checksum.</span>
        </div>
      </>)}
    </Card>
  );
}
