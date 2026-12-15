import { useEffect, useMemo, useState } from "react";
import { api } from "../services/api";
import { LIMIT_PRESETS } from "../lib/display";
import Plot from "./Plot";
import { Button, ErrorNote, Spinner, useAsync } from "./ui";

export type Cuts = { lo: number; hi: number };
const inp = "mt-1 block w-32 rounded border border-line bg-ink px-2 py-1.5 text-sm font-mono";
const fmt = (v: number) => String(Number(v.toPrecision(6)));
const num = (t: string) => (t.trim() === "" ? NaN : Number(t));

/** Pixel-value histogram with the black and white points of the current display, and controls to change them. */
export default function HistogramCuts({ imageId, scaling, cuts, onPreset, onCuts, onReset }: {
  imageId: number; scaling: string; cuts: Cuts | null; onPreset: (key: string) => void; onCuts: (c: Cuts) => void; onReset: () => void;
}) {
  const h = useAsync(() => api.imageHistogram(imageId), [imageId]);
  const [logY, setLogY] = useState(true);
  const preset = h.data?.limits?.[scaling];
  const lo = cuts?.lo ?? preset?.[0], hi = cuts?.hi ?? preset?.[1];
  const [loText, setLoText] = useState(""), [hiText, setHiText] = useState("");
  const [draft, setDraft] = useState<Cuts | null>(null);

  useEffect(() => {                         // follow changes that came from outside (presets, reset) without fighting the user's typing
    if (lo === undefined || hi === undefined) return;
    if (num(loText) !== lo) setLoText(fmt(lo));
    if (num(hiText) !== hi) setHiText(fmt(hi));
  }, [lo, hi]); // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {                         // debounce so dragging a slider does not request an image per pixel of movement
    if (!draft) return;
    const t = setTimeout(() => { onCuts(draft); setDraft(null); }, 250);
    return () => clearTimeout(t);
  }, [draft]); // eslint-disable-line react-hooks/exhaustive-deps

  const parsedLo = num(loText), parsedHi = num(hiText);
  const invalid = loText !== "" && hiText !== "" && (!Number.isFinite(parsedLo) || !Number.isFinite(parsedHi))
    ? "Enter numbers for both points." : Number.isFinite(parsedLo) && Number.isFinite(parsedHi) && parsedHi <= parsedLo ? "The white point must be greater than the black point." : undefined;
  const edit = (nextLo: string, nextHi: string) => {
    setLoText(nextLo); setHiText(nextHi);
    const a = num(nextLo), b = num(nextHi);
    if (Number.isFinite(a) && Number.isFinite(b) && b > a) setDraft({ lo: a, hi: b });
  };

  const d = h.data && Array.isArray(h.data.counts) && Array.isArray(h.data.edges) && Array.isArray(h.data.range) ? h.data : undefined;
  const centres = useMemo(() => (d ? d.counts.map((_, i) => (d.edges[i] + d.edges[i + 1]) / 2) : []), [d]);
  const shown = draft ?? (lo !== undefined && hi !== undefined ? { lo, hi } : null);
  const lines = shown ? [shown.lo, shown.hi].map((x, i) => ({ type: "line", yref: "paper", y0: 0, y1: 1, x0: x, x1: x, line: { color: i ? "#F4A261" : "#8b95a1", width: 2 } })) : [];
  const traces = useMemo(() => (d ? [{ type: "bar", x: centres, y: d.counts, marker: { color: "#457B9D" }, hovertemplate: "%{x:.4g}: %{y} pixels<extra></extra>" }] : []), [d, centres]);
  const layout = useMemo(() => ({
    xaxis: { title: d?.unit ? `Pixel value (${d.unit})` : "Pixel value", range: d && shown ? [Math.min(d.range[0], shown.lo), Math.max(d.range[1], shown.hi)] : undefined },
    yaxis: { title: "Pixels", type: logY ? "log" : "linear" }, shapes: lines, showlegend: false, margin: { t: 8, l: 56, r: 12, b: 44 }, bargap: 0,
  }), [d, shown?.lo, shown?.hi, logY]); // eslint-disable-line react-hooks/exhaustive-deps

  if (h.loading) return <Spinner />;
  if (h.error || !d) return <ErrorNote message={h.error ?? "Histogram unavailable"} onRetry={h.reload} />;
  const [rMin, rMax] = d.range, step = (rMax - rMin) / 1000;
  const slide = (t: string, which: "lo" | "hi") => {
    const v = rMin + (Number(t) / 1000) * (rMax - rMin);
    which === "lo" ? edit(fmt(v), hiText) : edit(loText, fmt(v));
  };
  const pos = (v: number | undefined) => (v === undefined || !Number.isFinite(v) ? 0 : Math.round(Math.min(1000, Math.max(0, ((v - rMin) / (rMax - rMin)) * 1000))));

  return (
    <div className="space-y-3">
      <Plot height={220} data={traces} layout={layout} />
      <p className="text-sm text-mute">
        Shaded bars show how many pixels have each value ({d.n_finite.toLocaleString()} finite pixels; {d.n_below_range.toLocaleString()} below and {d.n_above_range.toLocaleString()} above the drawn range are not shown).
        Pixels below the black point display as black, above the white point as white. Display only: the stored FITS never changes.
      </p>
      <div className="flex flex-wrap items-center gap-2" role="group" aria-label="Limit presets">
        {LIMIT_PRESETS.map((p) => (
          <Button key={p.key} variant="secondary" aria-pressed={!cuts && scaling === p.key} onClick={() => onPreset(p.key)}>{p.label}</Button>))}
        <Button variant="ghost" onClick={onReset}>Reset</Button>
        <label className="ml-auto flex items-center gap-2 text-sm text-slate-300"><input type="checkbox" checked={logY} onChange={(e) => setLogY(e.target.checked)} /> Log counts</label>
      </div>
      <div className="flex flex-wrap items-end gap-4">
        <label className="block text-sm text-slate-300">Black point<input className={inp} inputMode="decimal" value={loText} onChange={(e) => edit(e.target.value, hiText)} aria-invalid={Boolean(invalid)} /></label>
        <label className="block text-sm text-slate-300">White point<input className={inp} inputMode="decimal" value={hiText} onChange={(e) => edit(loText, e.target.value)} aria-invalid={Boolean(invalid)} /></label>
      </div>
      <div className="grid gap-2 sm:grid-cols-2">
        <label className="block text-sm text-slate-300">Black point slider<input className="block w-full" type="range" min={0} max={1000} step={1} value={pos(shown?.lo)} onChange={(e) => slide(e.target.value, "lo")} aria-valuetext={shown ? fmt(shown.lo) : undefined} /></label>
        <label className="block text-sm text-slate-300">White point slider<input className="block w-full" type="range" min={0} max={1000} step={1} value={pos(shown?.hi)} onChange={(e) => slide(e.target.value, "hi")} aria-valuetext={shown ? fmt(shown.hi) : undefined} /></label>
      </div>
      <p className="text-xs text-mute">Sliders span the 0.1st to 99.9th percentile ({fmt(rMin)} to {fmt(rMax)}); type a value to go beyond. Step {fmt(step)}.</p>
      {invalid && <p role="alert" className="text-sm text-red-300">{invalid}</p>}
    </div>
  );
}
