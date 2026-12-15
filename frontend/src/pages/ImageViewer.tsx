import { useEffect, useRef, useState } from "react";
import { useParams } from "react-router-dom";
import { Maximize2, ZoomIn, ZoomOut } from "lucide-react";
import { api } from "../services/api";
import type { Box, Cmap, PixelReadout, Scaling, Stretch } from "../types/api";
import { Button, Card, ErrorNote, LinkButton, PageHeader, Spinner, useAsync } from "../components/ui";
import { ImageInspector, sig, type Pixel } from "../components/ImageInspector";
import HistogramCuts, { type Cuts } from "../components/HistogramCuts";
import { CMAPS, SCALINGS, STRETCHES } from "../lib/display";
import { usePreferences } from "../preferences";

const sel = "rounded border border-line bg-ink px-2 py-1.5 text-sm";
type Mode = "pixel" | "region";

export default function ImageViewer() {
  const id = Number(useParams().id);
  const { data: img, error, loading, reload } = useAsync(() => api.image(id), [id]);
  const [scaling, setScaling] = useState<Scaling>("percentile");
  const [cuts, setCuts] = useState<Cuts | null>(null);
  const [stretch, setStretch] = useState<Stretch | "">("");
  const [cmap, setCmap] = useState<Cmap>("inferno");
  const [zoom, setZoom] = useState(1);
  const [imgErr, setImgErr] = useState(false);
  const [tab, setTab] = useState("overview");
  const [pixel, setPixel] = useState<Pixel>();
  const [mode, setMode] = useState<Mode>("pixel");
  const [region, setRegion] = useState<Box>();
  const [drag, setDrag] = useState<{ from: Pixel; to: Pixel }>();
  const [hover, setHover] = useState<Pixel>();
  const [hoverInfo, setHoverInfo] = useState<PixelReadout>();
  const latest = useRef(0);
  const { prefs, loaded } = usePreferences();
  useEffect(() => { if (loaded) { setScaling(prefs.viewer.scaling); setCmap(prefs.viewer.colormap); } }, [loaded]); // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {                          // live readout under the cursor; debounced and stale answers are dropped
    if (!hover) { setHoverInfo(undefined); return; }
    const ticket = ++latest.current;
    const t = setTimeout(() => {
      api.imagePixel(id, hover.x, hover.y).then((r) => { if (ticket === latest.current) setHoverInfo(r); }).catch(() => { if (ticket === latest.current) setHoverInfo(undefined); });
    }, 120);
    return () => clearTimeout(t);
  }, [hover?.x, hover?.y, id]); // eslint-disable-line react-hooks/exhaustive-deps

  const finishDrag = useRef<() => void>();
  finishDrag.current = () => {
    if (!drag) return;
    const box = { x0: Math.min(drag.from.x, drag.to.x), y0: Math.min(drag.from.y, drag.to.y), x1: Math.max(drag.from.x, drag.to.x) + 1, y1: Math.max(drag.from.y, drag.to.y) + 1 };
    setDrag(undefined); setRegion(box); setTab("region");
  };
  useEffect(() => {                          // finish the drag even if the button is released outside the picture
    if (!drag) return;
    const up = () => finishDrag.current?.();
    window.addEventListener("mouseup", up);
    return () => window.removeEventListener("mouseup", up);
  }, [drag !== undefined]); // eslint-disable-line react-hooks/exhaustive-deps

  if (loading) return <Spinner />;
  if (error || !img) return <ErrorNote message={error ?? "Image not found"} onRetry={reload} />;

  const toPixel = (e: React.MouseEvent<HTMLImageElement>): Pixel => {            // map the pointer to a 0-based pixel, origin lower-left
    const r = e.currentTarget.getBoundingClientRect();
    return {
      x: Math.min(img.width - 1, Math.max(0, Math.floor(((e.clientX - r.left) / r.width) * img.width))),
      y: Math.min(img.height - 1, Math.max(0, Math.floor((1 - (e.clientY - r.top) / r.height) * img.height))),
    };
  };
  const pick = (e: React.MouseEvent<HTMLImageElement>) => { if (mode !== "pixel") return; setPixel(toPixel(e)); setTab("pixel"); };
  const down = (e: React.MouseEvent<HTMLImageElement>) => { if (mode !== "region" || e.button !== 0) return; const p = toPixel(e); setDrag({ from: p, to: p }); };
  const move = (e: React.MouseEvent<HTMLImageElement>) => { const p = toPixel(e); setHover((h) => (h && h.x === p.x && h.y === p.y ? h : p)); if (drag) setDrag({ ...drag, to: p }); };
  const rect = (b: Box) => ({ left: `${(b.x0 / img.width) * 100}%`, top: `${(1 - b.y1 / img.height) * 100}%`, width: `${((b.x1 - b.x0) / img.width) * 100}%`, height: `${((b.y1 - b.y0) / img.height) * 100}%` });
  const dragBox: Box | undefined = drag && { x0: Math.min(drag.from.x, drag.to.x), y0: Math.min(drag.from.y, drag.to.y), x1: Math.max(drag.from.x, drag.to.x) + 1, y1: Math.max(drag.from.y, drag.to.y) + 1 };
  const shownScaling = cuts ? "custom" : scaling;
  const src = api.previewUrl(img.id, shownScaling, cmap, 1024, { stretch: stretch || undefined, vmin: cuts?.lo, vmax: cuts?.hi });
  const resetDisplay = () => { setCuts(null); setStretch(""); setScaling(prefs.viewer.scaling); setImgErr(false); };
  const d = hoverInfo;

  return (
    <div className="space-y-6">
      <PageHeader title={img.original_filename} description="Inspect the stored FITS image. Everything here is read-only." actions={<LinkButton to={`/datasets/${img.dataset_id}`}>Back to dataset</LinkButton>} />
      <div className="grid items-start gap-4 lg:grid-cols-[minmax(0,1fr)_26rem]">
        <div className="space-y-4">
          <Card title="Viewer" action={
            <div className="flex items-center gap-1">
              <Button variant="ghost" aria-label="Zoom out" onClick={() => setZoom((z) => Math.max(0.25, z / 1.25))}><ZoomOut className="h-4 w-4" aria-hidden="true" /></Button>
              <Button variant="ghost" aria-label="Fit to screen" onClick={() => setZoom(1)}><Maximize2 className="h-4 w-4" aria-hidden="true" /></Button>
              <Button variant="ghost" aria-label="Zoom in" onClick={() => setZoom((z) => Math.min(8, z * 1.25))}><ZoomIn className="h-4 w-4" aria-hidden="true" /></Button>
            </div>}>
            <div className="mb-3 flex flex-wrap items-center gap-3 text-sm">
              <label className="text-slate-300">Scaling <select className={sel} value={shownScaling} onChange={(e) => { setCuts(null); setScaling(e.target.value as Scaling); setImgErr(false); }}>
                {cuts && <option value="custom">custom (histogram cuts)</option>}{SCALINGS.map((s) => <option key={s}>{s}</option>)}</select></label>
              <label className="text-slate-300">Stretch <select className={sel} value={stretch} onChange={(e) => { setStretch(e.target.value as Stretch | ""); setImgErr(false); }}>
                {STRETCHES.map((s) => <option key={s.value} value={s.value}>{s.label}</option>)}</select></label>
              <label className="text-slate-300">Colormap <select className={sel} value={cmap} onChange={(e) => { setCmap(e.target.value as Cmap); setImgErr(false); }}>{CMAPS.map((c) => <option key={c}>{c}</option>)}</select></label>
              <fieldset className="flex items-center gap-3 text-slate-300"><legend className="sr-only">Click action</legend>
                <label className="flex items-center gap-1"><input type="radio" name="mode" checked={mode === "pixel"} onChange={() => setMode("pixel")} /> Read pixel</label>
                <label className="flex items-center gap-1"><input type="radio" name="mode" checked={mode === "region"} onChange={() => setMode("region")} /> Select region</label>
              </fieldset>
            </div>
            <div className="max-h-[70vh] overflow-auto rounded bg-black">
              {imgErr ? <ErrorNote message="Preview could not be rendered." /> : (
                <div className="relative" style={{ width: `${zoom * 100}%` }}>
                  <img src={src} alt={`${img.original_filename} (${shownScaling}${stretch ? `, ${stretch}` : ""}, ${cmap}). ${mode === "pixel" ? "Click to read a pixel." : "Drag to select a region."}`}
                    onError={() => setImgErr(true)} onClick={pick} onMouseDown={down} onMouseMove={move} onMouseLeave={() => setHover(undefined)} onDragStart={(e) => e.preventDefault()}
                    className="block w-full cursor-crosshair select-none" style={{ maxWidth: "none", imageRendering: "pixelated" }} draggable={false} />
                  {pixel && <span aria-hidden="true" className="pointer-events-none absolute h-3 w-3 -translate-x-1/2 -translate-y-1/2 rounded-full border-2 border-accent bg-transparent shadow-[0_0_0_1px_rgb(0_0_0/0.8)]"
                    style={{ left: `${((pixel.x + 0.5) / img.width) * 100}%`, top: `${(1 - (pixel.y + 0.5) / img.height) * 100}%` }} />}
                  {(dragBox ?? region) && <span aria-hidden="true" data-testid="region-box" className="pointer-events-none absolute border-2 border-dashed border-accent bg-accent/10" style={rect((dragBox ?? region)!)} />}
                </div>)}
            </div>
            <p className="mt-2 min-h-5 font-mono text-sm text-slate-200" aria-label="Cursor readout">
              {hover ? <>({hover.x}, {hover.y}){d ? <> · {d.value === null ? "masked" : `${sig(d.value, 5)} ${d.unit ?? ""}`.trim()}{d.world ? ` · RA ${d.world.ra_deg.toFixed(5)}° Dec ${d.world.dec_deg.toFixed(5)}°` : ""}</> : " …"}</> : <span className="font-sans text-mute">Move the pointer over the image to read values.</span>}
            </p>
            <p className="mt-1 text-sm text-mute">Display only. Zoom {Math.round(zoom * 100)}% · scaling <b className="font-medium text-slate-200">{shownScaling}</b> · stretch <b className="font-medium text-slate-200">{stretch || "scaling default"}</b> · colormap <b className="font-medium text-slate-200">{cmap}</b> · origin lower-left</p>
          </Card>
          <Card title="Histogram and display limits">
            <HistogramCuts imageId={img.id} scaling={scaling} cuts={cuts}
              onPreset={(key) => { setCuts(null); setScaling(key as Scaling); setImgErr(false); }}
              onCuts={(c) => { setCuts(c); setImgErr(false); }} onReset={resetDisplay} />
          </Card>
        </div>
        <Card><ImageInspector img={img} tab={tab} setTab={setTab} pixel={pixel} setPixel={setPixel} region={region} setRegion={setRegion} /></Card>
      </div>
    </div>
  );
}
