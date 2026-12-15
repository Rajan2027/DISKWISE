import { useState } from "react";
import { Link, useParams } from "react-router-dom";
import { api } from "../services/api";
import { Card, ErrorNote, Spinner, Warn, useAsync } from "../components/ui";

const AUG = [["original", "Original"], ["rotate", "Rotated"], ["hflip", "Horizontal flip"], ["vflip", "Vertical flip"], ["noise", "Gaussian noise"], ["brightness", "Brightness"]] as const;
const sel = "rounded border border-line bg-ink px-2 py-1.5 text-sm";

export default function Preprocessing() {
  const id = Number(useParams().id);
  const [preset, setPreset] = useState("legacy");
  const [size, setSize] = useState(128);
  const [angle, setAngle] = useState(45);
  const [sigma, setSigma] = useState(0.02);
  const [factor, setFactor] = useState(1.1);
  const [seed, setSeed] = useState(0);
  const info = useAsync(() => api.preprocessInfo(id, preset, size), [id, preset, size]);
  const n = (v: number) => (Math.abs(v) >= 1e4 || (v !== 0 && Math.abs(v) < 1e-3) ? v.toExponential(3) : v.toPrecision(4));
  return (
    <div className="space-y-4">
      <div><Link to={`/images/${id}`} className="text-xs text-accent">← Image viewer</Link><h1 className="text-xl font-semibold">Preprocessing &amp; augmentation · image {id}</h1></div>
      <p className="text-sm text-mute">Computed on the fly for inspection. The stored FITS is never modified and nothing is saved here; saved runs are created from the dataset page.</p>
      <Card title="Settings">
        <div className="flex flex-wrap items-center gap-4 text-sm">
          <label>Preset <select className={sel} value={preset} onChange={(e) => setPreset(e.target.value)}><option value="legacy">Legacy (ZScale + background subtraction)</option><option value="notebook">Notebook (PDF order: background on full image, then resize)</option><option value="flux_preserving">Flux-preserving</option></select></label>
          <label>Size <select className={sel} value={size} onChange={(e) => setSize(Number(e.target.value))}>{[64, 96, 128, 192, 256].map((s) => <option key={s}>{s}</option>)}</select></label>
        </div>
      </Card>
      <div className="grid gap-4 md:grid-cols-2">
        <Card title="Before (original, display scaling)"><img className="w-full rounded bg-black" alt="Original" src={api.previewUrl(id, "percentile", "inferno", 512)} /></Card>
        <Card title={`After (${preset}, ${size}px, what the model sees)`}><img className="w-full rounded bg-black" style={{ imageRendering: "pixelated" }} alt="Processed" src={api.processedUrl(id, preset, size)} /></Card>
      </div>
      {info.loading ? <Spinner /> : info.error || !info.data ? <ErrorNote message={info.error ?? "Failed"} /> : (<>
        <div className="grid gap-4 md:grid-cols-2">
          <Card title="Processing steps"><ol className="list-decimal space-y-1 pl-5 text-sm">{info.data.steps.map((s, i) => <li key={i}>{s}</li>)}</ol>
            {info.data.scale_factor !== null && <p className="mt-2 text-xs text-mute">Divided by raw peak {n(info.data.scale_factor)} {info.data.raw.unit ?? ""}; per-image scaling removes absolute brightness.</p>}</Card>
          <Card title="Quality checks"><dl className="grid grid-cols-[auto_1fr] gap-x-3 gap-y-1 text-sm">
            <dt className="text-mute">Raw range</dt><dd>{n(info.data.raw.min)} … {n(info.data.raw.max)} {info.data.raw.unit ?? "(unit unknown)"}</dd>
            <dt className="text-mute">Raw mean</dt><dd>{n(info.data.raw.mean)}</dd>
            <dt className="text-mute">NaN/Inf pixels</dt><dd>{(info.data.raw.nonfinite_fraction * 100).toFixed(2)}%</dd>
            <dt className="text-mute">Processed range</dt><dd>{n(info.data.processed.min)} … {n(info.data.processed.max)}</dd>
            <dt className="text-mute">Non-zero pixels</dt><dd>{(info.data.processed.nonzero_fraction * 100).toFixed(1)}%</dd></dl></Card>
        </div>
        <Warn items={info.data.warnings} />
      </>)}
      <Card title="Data augmentation (applied to the preprocessed image)">
        <div className="mb-3 flex flex-wrap items-center gap-4 text-sm">
          <label>Rotation {angle}°<input type="range" min={0} max={360} value={angle} onChange={(e) => setAngle(Number(e.target.value))} className="ml-2 align-middle" /></label>
          <label>Noise σ {sigma.toFixed(3)}<input type="range" min={0} max={0.1} step={0.005} value={sigma} onChange={(e) => setSigma(Number(e.target.value))} className="ml-2 align-middle" /></label>
          <label>Brightness ×{factor.toFixed(2)}<input type="range" min={0.5} max={1.5} step={0.05} value={factor} onChange={(e) => setFactor(Number(e.target.value))} className="ml-2 align-middle" /></label>
          <label>Noise seed <input type="number" min={0} value={seed} onChange={(e) => setSeed(Math.max(0, Number(e.target.value)))} className={`${sel} w-20`} /></label>
        </div>
        <div className="grid grid-cols-2 gap-3 md:grid-cols-3">{AUG.map(([kind, label]) => (
          <figure key={kind}><img loading="lazy" className="w-full rounded bg-black" alt={label} src={api.augmentUrl(id, { kind, angle, sigma, factor, seed, preset, target_size: size })} /><figcaption className="mt-1 text-center text-xs text-mute">{label}</figcaption></figure>))}</div>
        <p className="mt-3 text-xs text-mute">Training draws random parameters (rotation 0–360°, flips, σ ≤ 0.02, brightness ±10%). Rotation augmentation does not make features inclination-invariant, and robustness is measured on the Validation page rather than assumed.
          Augmented copies of one image must never be split across training and test sets; the platform splits by simulation group. Previews use a numpy implementation, so edge interpolation differs slightly from the training (torch) one.</p>
      </Card>
    </div>
  );
}
