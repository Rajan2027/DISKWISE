import { useMemo, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { api } from "../services/api";
import type { MorphParams } from "../types/api";
import Plot from "../components/Plot";
import { Button, Card, ErrorNote, Spinner, Warn, useAsync } from "../components/ui";

const num = (s: string) => (s.trim() === "" ? undefined : Number(s));
const COLORS = ["#6aa8ff", "#e8b04a", "#4fc3a1", "#f06a6a", "#b48cf2", "#f4a261"];

export default function Profile() {
  const id = Number(useParams().id);
  const [form, setForm] = useState({ n_bins: "60", inc: "", pa: "", cy: "", cx: "", prom: "0.05", others: "" });
  const [normalize, setNormalize] = useState(false);
  const [applied, setApplied] = useState<{ p: MorphParams; ids: number[] }>({ p: { n_bins: 60, prominence_frac: 0.05 }, ids: [id] });
  const [formErr, setFormErr] = useState<string>();

  const apply = () => {
    const p: MorphParams = { n_bins: Number(form.n_bins), prominence_frac: Number(form.prom), inclination_deg: num(form.inc), pa_deg: num(form.pa), center_y: num(form.cy), center_x: num(form.cx) };
    const others = form.others.split(",").map((s) => Number(s.trim())).filter((n) => Number.isInteger(n) && n > 0 && n !== id);
    if ((p.inclination_deg === undefined) !== (p.pa_deg === undefined)) return setFormErr("Enter inclination and position angle together, or neither.");
    if ((p.center_y === undefined) !== (p.center_x === undefined)) return setFormErr("Enter both centre coordinates, or neither.");
    setFormErr(undefined); setApplied({ p, ids: [id, ...others.slice(0, 5)] });
  };

  const res = useAsync(() => Promise.allSettled(applied.ids.map((i) => api.morphology(i, applied.p))), [applied]);
  const ok = res.data?.map((r, k) => ({ id: applied.ids[k], r })) ?? [];
  const main = ok[0]?.r.status === "fulfilled" ? ok[0].r.value : undefined;

  const traces = useMemo(() => {
    const t: unknown[] = [];
    ok.forEach(({ id: i, r }, k) => {
      if (r.status !== "fulfilled") return;
      const y = r.value.radial_profile.intensity.map((v) => v);
      const mx = Math.max(...y.filter((v): v is number => v !== null), 1e-12);
      t.push({ type: "scatter", mode: "lines", name: `image ${i}`, x: r.value.radial_profile.r, y: normalize ? y.map((v) => (v === null ? null : v / mx)) : y, line: { color: COLORS[k % COLORS.length], width: 2 }, connectgaps: false });
    });
    if (main) {
      const top = 1;
      main.candidates.ring_candidates_r.forEach((r, k) => t.push({ type: "scatter", mode: "lines", x: [r, r], y: [0, top], yaxis: "y2", line: { color: "#4fc3a1", dash: "dot", width: 1 }, name: "ring candidate", showlegend: k === 0, hoverinfo: "x" }));
      main.candidates.gap_candidates.forEach((g, k) => t.push({ type: "scatter", mode: "lines", x: [g.r, g.r], y: [0, top], yaxis: "y2", line: { color: "#f06a6a", dash: "dash", width: 1 }, name: "gap candidate", showlegend: k === 0, hovertemplate: `gap r=${g.r.toFixed(3)}, depth ${(g.depth * 100).toFixed(0)}%<extra></extra>` }));
    }
    return t;
  }, [res.data, normalize]); // eslint-disable-line react-hooks/exhaustive-deps

  const unit = main?.radius_unit ?? "pixel";
  const layout = useMemo(() => ({ xaxis: { title: `Radius (${unit})` }, yaxis: { title: normalize ? "Normalized intensity" : `Mean intensity (${main?.intensity_unit ?? "?"})` }, yaxis2: { overlaying: "y", range: [0, 1], visible: false } }), [unit, normalize, main?.intensity_unit]);
  const inp = "w-24 rounded border border-line bg-ink px-2 py-1 text-sm";
  return (
    <div className="space-y-4">
      <div><Link to={`/images/${id}`} className="text-xs text-accent">← Image viewer</Link><h1 className="text-xl font-semibold">Radial profile · image {id}</h1></div>
      <Card title="Parameters (stored with the result for reproducibility)">
        <div className="flex flex-wrap items-end gap-3 text-sm">
          <label>Bins<input className={inp} value={form.n_bins} onChange={(e) => setForm({ ...form, n_bins: e.target.value })} /></label>
          <label>Inclination °<input className={inp} placeholder="optional" value={form.inc} onChange={(e) => setForm({ ...form, inc: e.target.value })} /></label>
          <label>Position angle °<input className={inp} placeholder="optional" value={form.pa} onChange={(e) => setForm({ ...form, pa: e.target.value })} /></label>
          <label>Centre y (px)<input className={inp} placeholder="auto" value={form.cy} onChange={(e) => setForm({ ...form, cy: e.target.value })} /></label>
          <label>Centre x (px)<input className={inp} placeholder="auto" value={form.cx} onChange={(e) => setForm({ ...form, cx: e.target.value })} /></label>
          <label>Prominence<input className={inp} value={form.prom} onChange={(e) => setForm({ ...form, prom: e.target.value })} /></label>
          <label>Compare image IDs<input className="w-40 rounded border border-line bg-ink px-2 py-1 text-sm" placeholder="e.g. 12, 15" value={form.others} onChange={(e) => setForm({ ...form, others: e.target.value })} /></label>
          <Button onClick={apply}>Apply</Button>
        </div>
        {formErr && <div className="mt-2"><ErrorNote message={formErr} /></div>}
      </Card>
      {res.loading ? <Spinner /> : res.error ? <ErrorNote message={res.error} /> : (<>
        {ok.map(({ id: i, r }) => r.status === "rejected" && <ErrorNote key={i} message={`Image ${i}: ${(r.reason as Error).message}`} />)}
        {main && <>
          <Card title="Azimuthally averaged profile" action={<label className="text-xs"><input type="checkbox" checked={normalize} onChange={(e) => setNormalize(e.target.checked)} /> Normalize each profile</label>}>
            <Plot data={traces} layout={layout} />
            <p className="mt-2 text-xs text-mute">Dotted green = ring candidates (profile maxima); dashed red = gap candidates (minima between rings). {main.candidates.note}</p>
          </Card>
          <div className="grid gap-4 md:grid-cols-2">
            <Card title="Measurements">
              <dl className="grid grid-cols-[auto_1fr] gap-x-3 gap-y-1 text-sm">
                <dt className="text-mute">Centre (y, x)</dt><dd>{main.center_yx.map((v) => v.toFixed(1)).join(", ")} px</dd>
                <dt className="text-mute">Peak</dt><dd>{main.peak.toPrecision(4)} {main.intensity_unit}</dd>
                <dt className="text-mute">Pixel sum</dt><dd>{main.pixel_sum.toPrecision(4)} {main.intensity_unit}</dd>
                <dt className="text-mute">Bright regions</dt><dd>{main.bright_region_count}</dd>
                <dt className="text-mute">Ring candidates</dt><dd>{main.candidates.ring_candidates_r.map((r) => r.toFixed(3)).join(", ") || "none"} {unit}</dd>
                <dt className="text-mute">Gap candidates</dt><dd>{main.candidates.gap_candidates.map((g) => `${g.r.toFixed(3)} (${(g.depth * 100).toFixed(0)}% deep)`).join("; ") || "none"}</dd>
              </dl>
              <p className="mt-2 text-xs text-mute">{main.pixel_sum_note}</p>
            </Card>
            <Card title="Parameters used"><pre className="overflow-x-auto text-xs">{JSON.stringify(main.parameters, null, 2)}</pre></Card>
          </div>
          <Warn items={main.warnings} />
        </>}
      </>)}
    </div>
  );
}
