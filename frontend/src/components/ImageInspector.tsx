import { Fragment, useEffect, useState } from "react";
import { api } from "../services/api";
import type { Box, ImageRec } from "../types/api";
import { Button, Callout, ErrorNote, LinkButton, Spinner, Stat, TableWrap, Tabs, TabPanel, Warn, fmtBytes, useAsync } from "./ui";

export const INSPECTOR_TABS = [
  { id: "overview", label: "Overview" }, { id: "pixel", label: "Pixel" }, { id: "statistics", label: "Statistics" }, { id: "region", label: "Region" },
  { id: "quality", label: "Quality" }, { id: "header", label: "FITS header" },
];
export type Pixel = { x: number; y: number };

const inp = "mt-1 block w-full rounded border border-line bg-ink px-2 py-1.5 text-sm font-mono";
const lab = "block text-sm text-slate-300";
/** Pixel values span many orders of magnitude (Jy/beam), so show significant figures. */
export const sig = (v: number | null | undefined, digits = 5) => (typeof v === "number" && Number.isFinite(v) ? v.toPrecision(digits) : "—");

function Overview({ img }: { img: ImageRec }) {
  return (
    <div className="space-y-4">
      <dl className="grid grid-cols-[auto_1fr] gap-x-4 gap-y-1 text-sm">
        <dt className="text-mute">Size</dt><dd>{img.width}×{img.height} px · {fmtBytes(img.size_bytes)}</dd>
        <dt className="text-mute">File shape</dt><dd className="font-mono text-xs">{img.original_shape.join("×")}</dd>
        <dt className="text-mute">Plane used</dt><dd>{img.layer_used ?? "n/a"}</dd>
        {Object.entries(img.meta).map(([k, v]) => (<Fragment key={k}><dt className="text-mute">{k}</dt><dd>{v ?? <span className="text-mute">not in header</span>}</dd></Fragment>))}
      </dl>
      <Warn items={img.warnings} />
      <div className="flex flex-wrap gap-2">
        <LinkButton href={api.downloadUrl(img.id)}>Download original FITS</LinkButton>
        <LinkButton to={`/images/${img.id}/profile`}>Radial profile</LinkButton>
        <LinkButton to={`/images/${img.id}/preprocessing`}>Preprocessing &amp; augmentation</LinkButton>
      </div>
    </div>
  );
}

function Neighbourhood({ n, cx, cy }: { n: NonNullable<import("../types/api").PixelReadout["neighbourhood"]>; cx: number; cy: number }) {
  const xs = Array.from({ length: n.x_range[1] - n.x_range[0] + 1 }, (_, i) => n.x_range[0] + i);
  const st = n.statistics;
  return (
    <div className="space-y-2">
      <h3 className="text-sm font-semibold">3×3 neighbourhood</h3>
      <TableWrap label="3 by 3 neighbourhood of the selected pixel">
        <table className="w-full text-xs" aria-label="3 by 3 neighbourhood">
          <thead><tr><th scope="col" className="text-left text-mute">row \ col</th>{xs.map((x) => <th key={x} scope="col" className="text-right font-mono text-mute">{x}</th>)}</tr></thead>
          <tbody>{n.values.map((row, r) => {
            const y = n.y_range[1] - r;
            return <tr key={y}><th scope="row" className="text-left font-mono text-mute">{y}</th>{row.map((v, c) => (
              <td key={c} className={`text-right font-mono ${xs[c] === cx && y === cy ? "font-semibold text-accent" : ""}`}>{v === null ? "—" : sig(v, 4)}</td>))}</tr>;
          })}</tbody>
        </table>
      </TableWrap>
      <p className="text-xs text-mute">{st ? `Mean ${sig(st.mean, 4)} · std ${sig(st.std, 3)} · min ${sig(st.min, 4)} · max ${sig(st.max, 4)} over ${n.n_finite} finite pixels.` : "No finite pixels in this window."} A dash means off the image or not a number.</p>
    </div>
  );
}

function PixelPanel({ img, pixel, setPixel }: { img: ImageRec; pixel?: Pixel; setPixel: (p: Pixel) => void }) {
  const [draft, setDraft] = useState({ x: String(pixel?.x ?? ""), y: String(pixel?.y ?? "") });
  const [formErr, setFormErr] = useState<string>();
  useEffect(() => { if (pixel) { setDraft({ x: String(pixel.x), y: String(pixel.y) }); setFormErr(undefined); } }, [pixel?.x, pixel?.y]); // eslint-disable-line react-hooks/exhaustive-deps
  const read = useAsync(() => (pixel ? api.imagePixel(img.id, pixel.x, pixel.y) : Promise.resolve(undefined)), [img.id, pixel?.x, pixel?.y]);
  const submit = () => {
    const x = Number(draft.x), y = Number(draft.y);
    if (!Number.isInteger(x) || !Number.isInteger(y) || x < 0 || y < 0 || x >= img.width || y >= img.height) {
      setFormErr(`Enter whole numbers: column 0–${img.width - 1}, row 0–${img.height - 1}.`); return;
    }
    setFormErr(undefined); setPixel({ x, y });
  };
  const d = read.data;
  return (
    <div className="space-y-4">
      <p className="text-sm text-mute">Click the image, or enter a position. Columns and rows count from 0, with the origin at the lower left, as in the viewer.</p>
      <div className="flex flex-wrap items-end gap-3">
        <label className={lab}>Column (x)<input className={`${inp} w-28`} inputMode="numeric" value={draft.x} onChange={(e) => setDraft({ ...draft, x: e.target.value })} /></label>
        <label className={lab}>Row (y)<input className={`${inp} w-28`} inputMode="numeric" value={draft.y} onChange={(e) => setDraft({ ...draft, y: e.target.value })} /></label>
        <Button variant="secondary" onClick={submit}>Read pixel</Button>
      </div>
      {formErr && <ErrorNote message={formErr} />}
      {read.loading ? <Spinner /> : read.error ? <ErrorNote message={read.error} /> : d && (
        <dl className="grid grid-cols-[auto_1fr] gap-x-4 gap-y-1 text-sm" aria-label="Pixel readout">
          <dt className="text-mute">Pixel</dt><dd className="font-mono">({d.x}, {d.y})</dd>
          <dt className="text-mute">Value</dt><dd className="font-mono">{d.value === null ? "not a number (masked)" : `${sig(d.value, 6)} ${d.unit ?? ""}`.trim()}</dd>
          {!d.unit && d.value !== null && <><dt className="text-mute">Unit</dt><dd className="text-mute">not in header</dd></>}
          <dt className="text-mute">Right ascension</dt><dd className="font-mono">{d.world ? `${d.world.ra_deg.toFixed(6)}°` : "—"}</dd>
          <dt className="text-mute">Declination</dt><dd className="font-mono">{d.world ? `${d.world.dec_deg.toFixed(6)}°` : "—"}</dd>
        </dl>)}
      {d && !d.world && <Callout tone="info">This header has no celestial coordinate system, so sky positions are unavailable.</Callout>}
      {d?.neighbourhood && <Neighbourhood n={d.neighbourhood} cx={d.x} cy={d.y} />}
    </div>
  );
}

function StatisticsPanel({ img }: { img: ImageRec }) {
  const q = useAsync(() => api.imageStatistics(img.id), [img.id]);
  if (q.loading) return <Spinner />;
  if (q.error || !q.data) return <ErrorNote message={q.error ?? "Statistics unavailable"} onRetry={q.reload} />;
  const s = q.data.statistics, unit = q.data.metadata.bunit;
  const rows: [string, string][] = [["Minimum", sig(s.min)], ["Maximum", sig(s.max)], ["Mean", sig(s.mean)], ["Median", sig(s.median)],
    ["Std deviation", sig(s.std)], ["MAD", sig(s.mad)], ["1st percentile", sig(s.p01)], ["99th percentile", sig(s.p99)], ["Finite pixels", `${(s.finite_fraction * 100).toFixed(2)}%`]];
  const sc = s.sigma_clipped;
  if (sc) rows.push(["Clipped mean", sig(sc.mean)], ["Clipped median", sig(sc.median)], ["Clipped std", sig(sc.std)]);
  return (
    <div className="space-y-3">
      <p className="text-sm text-mute">Computed from the finite pixels of the plane in use ({s.shape.join("×")}). {unit ? <>Values are in <span className="font-mono">{String(unit)}</span>.</> : "Units are not in the header."}</p>
      <dl className="grid grid-cols-2 gap-x-6 gap-y-4 sm:grid-cols-3">{rows.map(([label, value]) => <Stat key={label} label={label} value={value} compact />)}</dl>
      {sc && <p className="text-sm text-mute">Clipped values ignore pixels more than {sc.sigma}σ from the mean, repeated up to {sc.maxiters} times ({sc.n_clipped.toLocaleString()} pixels rejected). They describe the background better when bright sources dominate the plain mean.</p>}
      <Warn items={q.data.warnings} />
    </div>
  );
}

function RegionPanel({ img, region, setRegion }: { img: ImageRec; region?: Box; setRegion: (b?: Box) => void }) {
  const [draft, setDraft] = useState({ x0: "", y0: "", x1: "", y1: "" });
  const [formErr, setFormErr] = useState<string>();
  useEffect(() => { if (region) { setDraft({ x0: String(region.x0), y0: String(region.y0), x1: String(region.x1), y1: String(region.y1) }); setFormErr(undefined); } }, [region?.x0, region?.y0, region?.x1, region?.y1]); // eslint-disable-line react-hooks/exhaustive-deps
  const q = useAsync(() => (region ? api.imageRegion(img.id, region) : Promise.resolve(undefined)), [img.id, region?.x0, region?.y0, region?.x1, region?.y1]);
  const apply = () => {
    const [x0, y0, x1, y1] = [draft.x0, draft.y0, draft.x1, draft.y1].map(Number);
    if (![x0, y0, x1, y1].every(Number.isInteger) || [draft.x0, draft.y0, draft.x1, draft.y1].some((t) => t.trim() === "")) { setFormErr("Enter whole numbers in all four boxes."); return; }
    if (x0 < 0 || y0 < 0 || x1 > img.width || y1 > img.height || x1 <= x0 || y1 <= y0) {
      setFormErr(`Use 0 ≤ left < right ≤ ${img.width} and 0 ≤ bottom < top ≤ ${img.height}.`); return;
    }
    setFormErr(undefined); setRegion({ x0, y0, x1, y1 });
  };
  const f = (label: string, k: keyof typeof draft) => <label className={lab}>{label}<input className={`${inp} w-24`} inputMode="numeric" value={draft[k]} onChange={(e) => setDraft({ ...draft, [k]: e.target.value })} /></label>;
  const r = q.data, st = r?.statistics, unit = r?.unit ?? "";
  return (
    <div className="space-y-4">
      <p className="text-sm text-mute">Choose &ldquo;Select region&rdquo; above the image and drag a rectangle, or type the corners. Columns and rows count from 0 with the origin at the lower left; the right and top edges are not included.</p>
      <div className="flex flex-wrap items-end gap-3">
        {f("Left (x0)", "x0")}{f("Bottom (y0)", "y0")}{f("Right (x1)", "x1")}{f("Top (y1)", "y1")}
        <Button variant="secondary" onClick={apply}>Measure region</Button>
        {region && <Button variant="ghost" onClick={() => { setRegion(undefined); setDraft({ x0: "", y0: "", x1: "", y1: "" }); }}>Clear region</Button>}
      </div>
      {formErr && <ErrorNote message={formErr} />}
      {q.loading ? <Spinner /> : q.error ? <ErrorNote message={q.error} onRetry={q.reload} /> : st && r && (<>
        <p className="text-sm text-mute" aria-label="Region size">{r.box.x1 - r.box.x0} × {r.box.y1 - r.box.y0} pixels ({st.n_pixels.toLocaleString()}), {st.n_finite.toLocaleString()} finite{unit ? <> · values in <span className="font-mono">{unit}</span></> : ""}.</p>
        <dl className="grid grid-cols-2 gap-x-6 gap-y-4 sm:grid-cols-3" aria-label="Region statistics">
          {([["Mean", st.mean], ["Median", st.median], ["Std deviation", st.std], ["Minimum", st.min], ["Maximum", st.max], ["Sum", st.sum],
            ["Clipped mean", st.sigma_clipped.mean], ["Clipped median", st.sigma_clipped.median], ["Clipped std", st.sigma_clipped.std]] as [string, number][]).map(([label, v]) => <Stat key={label} label={label} value={sig(v)} compact />)}
        </dl>
        <p className="text-xs text-mute">Clipped values ignore pixels more than {st.sigma_clipped.sigma}σ from the mean ({st.sigma_clipped.n_clipped} rejected in this region).{r.pixel_scale_arcsec ? ` Pixel scale ${r.pixel_scale_arcsec.toPrecision(4)} arcsec.` : ""}</p>
      </>)}
    </div>
  );
}

function QualityPanel({ img }: { img: ImageRec }) {
  const [draft, setDraft] = useState("");
  const [applied, setApplied] = useState<number>();
  const [formErr, setFormErr] = useState<string>();
  const q = useAsync(() => api.imageQuality(img.id, applied), [img.id, applied]);
  const apply = () => {
    if (draft.trim() === "") { setFormErr(undefined); setApplied(undefined); return; }
    const v = Number(draft);
    if (!Number.isFinite(v)) { setFormErr("Enter a number, or leave the field empty for no saturation mask."); return; }
    setFormErr(undefined); setApplied(v);
  };
  const d = q.data?.diagnostics;
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-end gap-3">
        <label className={lab}>Saturation level (optional, image units)<input className={`${inp} w-56`} value={draft} placeholder="none" onChange={(e) => setDraft(e.target.value)} /></label>
        <Button variant="secondary" onClick={apply}>Apply</Button>
      </div>
      {formErr && <ErrorNote message={formErr} />}
      {q.loading ? <Spinner /> : q.error || !d ? <ErrorNote message={q.error ?? "Quality diagnostics unavailable"} onRetry={q.reload} /> : (<>
        <dl className="grid grid-cols-2 gap-x-6 gap-y-4 sm:grid-cols-3">
          <Stat label="Masked pixels" value={`${d.masked_pixels} (${(d.masked_fraction * 100).toFixed(2)}%)`} compact />
          <Stat label="Noise σ (robust)" value={sig(d.noise.noise_sigma)} compact />
          <Stat label={`Background (${d.background.method.replaceAll("_", " ")})`} value={sig(d.background.background)} compact />
        </dl>
        <p className="text-sm text-mute">Noise is 1.4826 × the median absolute deviation of the {d.noise.valid_pixels} valid pixels. It includes any real emission in the image, so it is an upper bound on the noise of an emission-free region. Masked pixels are NaN or infinite{d.saturation_threshold !== null ? `, or at or above ${d.saturation_threshold}` : ""}. Nothing here changes the stored file.</p>
      </>)}
    </div>
  );
}

function HeaderPanel({ img }: { img: ImageRec }) {
  const q = useAsync(() => api.imageHeader(img.id), [img.id]);
  const [filter, setFilter] = useState("");
  if (q.loading) return <Spinner />;
  if (q.error || !q.data) return <ErrorNote message={q.error ?? "Header unavailable"} onRetry={q.reload} />;
  const { header, wcs } = q.data;
  const f = filter.trim().toLowerCase();
  const shown = f ? header.filter((c) => `${c.key} ${c.value} ${c.comment}`.toLowerCase().includes(f)) : header;
  return (
    <div className="space-y-3">
      {wcs.available
        ? <Callout tone="success">Celestial coordinates: <span className="font-mono">{wcs.ctype?.join(", ")}</span> ({wcs.cunit?.join(", ")}).</Callout>
        : <Callout tone="info">No celestial coordinate system in this header, so sky positions are unavailable.</Callout>}
      <label className={lab}>Filter cards<input className={`${inp} font-sans`} placeholder="e.g. BUNIT, CDELT" value={filter} onChange={(e) => setFilter(e.target.value)} /></label>
      <TableWrap label="FITS header cards">
        <table>
          <thead><tr><th>Keyword</th><th>Value</th><th>Comment</th></tr></thead>
          <tbody>{shown.map((c, i) => <tr key={`${c.key}-${i}`}><td className="whitespace-nowrap font-mono">{c.key}</td><td className="break-all font-mono">{c.value}</td><td className="text-mute">{c.comment}</td></tr>)}</tbody>
        </table>
      </TableWrap>
      <p className="text-sm text-mute">{shown.length} of {header.length} cards. The original file is never modified.</p>
    </div>
  );
}

/** Tabbed read-only views of one stored FITS image. Each panel loads only when its tab is opened. */
export function ImageInspector({ img, tab, setTab, pixel, setPixel, region, setRegion }: { img: ImageRec; tab: string; setTab: (t: string) => void; pixel?: Pixel; setPixel: (p: Pixel) => void; region?: Box; setRegion: (b?: Box) => void }) {
  return (
    <div>
      <Tabs tabs={INSPECTOR_TABS} value={tab} onChange={setTab} label="Image inspector" />
      <TabPanel id={tab}>
        {tab === "overview" && <Overview img={img} />}
        {tab === "pixel" && <PixelPanel img={img} pixel={pixel} setPixel={setPixel} />}
        {tab === "statistics" && <StatisticsPanel img={img} />}
        {tab === "region" && <RegionPanel img={img} region={region} setRegion={setRegion} />}
        {tab === "quality" && <QualityPanel img={img} />}
        {tab === "header" && <HeaderPanel img={img} />}
      </TabPanel>
    </div>
  );
}
