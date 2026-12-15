import { useCallback, useEffect, useRef, useState, type PointerEvent as ReactPointerEvent } from "react";
import { ArrowLeft, ArrowRight, CircleHelp, Eye, EyeOff, Orbit, RotateCcw, Sparkles } from "lucide-react";
import { Link } from "react-router-dom";

type Feature = { id: string; label: string; detail: string; angle: number; radius: number; color: string };
const features: Feature[] = [
  { id: "inner", label: "Inner emission", detail: "Bright central emission in this illustrative model.", angle: 0.35, radius: 0.18, color: "#ffe2b8" },
  { id: "ring", label: "Ring-like structure", detail: "A ring-shaped brightness pattern; not evidence of a planet by itself.", angle: 2.25, radius: 0.57, color: "#e8743b" },
  { id: "gap", label: "Gap-like region", detail: "A lower-intensity annulus in the conceptual disk model.", angle: 4.55, radius: 0.76, color: "#9db4ff" },
];

const clamp = (v: number, lo: number, hi: number) => Math.max(lo, Math.min(hi, v));
const canAnimate = () => typeof window.matchMedia === "function" && !window.matchMedia("(prefers-reduced-motion: reduce)").matches;

export default function ImmersiveExplorer() {
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const dragRef = useRef<{ x: number; y: number; rotation: number; inclination: number } | null>(null);
  const movedRef = useRef(false);
  const pinsRef = useRef<{ id: string; x: number; y: number }[]>([]);
  const [inclination, setInclination] = useState(35);
  const [rotation, setRotation] = useState(-18);
  const [zoom, setZoom] = useState(1);
  const [showDisk, setShowDisk] = useState(true);
  const [showOrbits, setShowOrbits] = useState(true);
  const [autoOrbit, setAutoOrbit] = useState(canAnimate);
  const [selected, setSelected] = useState("ring");

  const draw = useCallback(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const rect = canvas.getBoundingClientRect();
    const dpr = Math.min(window.devicePixelRatio || 1, 2);
    const width = Math.max(1, Math.floor(rect.width * dpr));
    const height = Math.max(1, Math.floor(rect.height * dpr));
    if (canvas.width !== width || canvas.height !== height) { canvas.width = width; canvas.height = height; }
    const ctx = canvas.getContext("2d");
    if (!ctx) return;
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    const w = rect.width, h = rect.height;
    const wide = w > 900;
    let cx = w * (wide ? 0.57 : 0.5), cy = h * (wide ? 0.52 : 0.4);
    let base = Math.min(w * (wide ? 0.28 : 0.4), h * (wide ? 0.3 : 0.34));
    if (!wide) {
      // narrow screens: centre the disk in the free space between the title and the feature cards
      const page = canvas.parentElement;
      const top = page?.querySelector(".xp-top")?.getBoundingClientRect().bottom;
      const rail = page?.querySelector(".xp-rail")?.getBoundingClientRect().top;
      if (top !== undefined && rail !== undefined && rail - top > 120) {
        cy = (top + rail) / 2 - rect.top; base = Math.min(w * 0.34, (rail - top - 24) / 2.4);
      }
    }
    const scale = base * zoom;
    const flatten = Math.max(0.22, Math.cos(inclination * Math.PI / 180));
    const rot = rotation * Math.PI / 180;
    const cos = Math.cos(rot), sin = Math.sin(rot);
    /** disk-plane point -> screen (same maths as the canvas transform below) */
    const project = (x: number, y: number) => { const sy = y * flatten; return [cx + x * cos - sy * sin, cy + x * sin + sy * cos] as const; };

    ctx.clearRect(0, 0, w, h);
    ctx.fillStyle = "#05070d"; ctx.fillRect(0, 0, w, h);
    const glow = ctx.createRadialGradient(cx, cy, 0, cx, cy, Math.max(w, h) * 0.62);
    glow.addColorStop(0, "rgba(232,116,59,.2)"); glow.addColorStop(.45, "rgba(120,50,20,.08)"); glow.addColorStop(1, "rgba(5,7,13,0)");
    ctx.fillStyle = glow; ctx.fillRect(0, 0, w, h);

    // stars drift slightly with rotation for a sense of depth
    let seed = 23;
    const random = () => { seed = (seed * 16807) % 2147483647; return (seed - 1) / 2147483646; };
    for (let i = 0; i < 240; i++) {
      const depth = random(), y = random() * h, base = random() * w, r = depth * 1.15 + 0.2;
      const x = (((base + rotation * (0.08 + depth * 0.3)) % w) + w) % w;
      ctx.beginPath(); ctx.arc(x, y, r, 0, Math.PI * 2); ctx.fillStyle = `rgba(225,232,245,${random() * 0.5 + 0.12})`; ctx.fill();
    }

    ctx.save(); ctx.translate(cx, cy); ctx.rotate(rot); ctx.scale(1, flatten);
    // polar measuring grid
    ctx.setLineDash([3, 7]); ctx.lineWidth = 1;
    [0.25, 0.5, 0.75, 1].forEach((f) => { ctx.beginPath(); ctx.arc(0, 0, scale * f, 0, Math.PI * 2); ctx.strokeStyle = "rgba(235,230,218,.12)"; ctx.stroke(); });
    ctx.setLineDash([]);
    for (let a = 0; a < 12; a++) { ctx.beginPath(); ctx.moveTo(0, 0); ctx.lineTo(Math.cos(a * Math.PI / 6) * scale, Math.sin(a * Math.PI / 6) * scale); ctx.strokeStyle = "rgba(235,230,218,.05)"; ctx.stroke(); }
    if (showOrbits) {
      [1.12, 1.3, 1.5].forEach((factor, i) => { ctx.beginPath(); ctx.ellipse(0, 0, scale * factor, scale * factor * 0.28, 0, 0, Math.PI * 2); ctx.strokeStyle = `rgba(232,116,59,${0.24 - i * 0.05})`; ctx.stroke(); });
    }
    if (showDisk) {
      const disk = ctx.createRadialGradient(0, 0, scale * 0.035, 0, 0, scale);
      disk.addColorStop(0, "#fff1e0"); disk.addColorStop(.07, "#ffc58a"); disk.addColorStop(.18, "#e8743b"); disk.addColorStop(.38, "#7a3414"); disk.addColorStop(.62, "#3a180c"); disk.addColorStop(.82, "#4a2010"); disk.addColorStop(1, "rgba(18,11,10,0)");
      ctx.beginPath(); ctx.arc(0, 0, scale, 0, Math.PI * 2); ctx.fillStyle = disk; ctx.fill();
      [0.31, 0.54, 0.73, 0.88].forEach((r, i) => { ctx.beginPath(); ctx.arc(0, 0, scale * r, 0, Math.PI * 2); ctx.strokeStyle = `rgba(${i % 2 ? "255,197,133" : "232,116,59"},${0.34 - i * 0.05})`; ctx.lineWidth = i === 1 ? 3 : 1.5; ctx.stroke(); });
      const core = ctx.createRadialGradient(0, 0, 0, 0, 0, scale * 0.23);
      core.addColorStop(0, "rgba(255,255,255,.95)"); core.addColorStop(.3, "rgba(255,170,100,.55)"); core.addColorStop(1, "rgba(232,116,59,0)");
      ctx.beginPath(); ctx.arc(0, 0, scale * 0.23, 0, Math.PI * 2); ctx.fillStyle = core; ctx.fill();
    }
    ctx.restore();

    // radius scale, in units of the disk's outer radius R (relative, not physical)
    ctx.font = "11px 'Instrument Sans', system-ui, sans-serif"; ctx.textBaseline = "middle"; ctx.fillStyle = "rgba(235,230,218,.42)";
    if (wide) [0.5, 1].forEach((f) => { const [x, y] = project(Math.cos(1.2) * scale * f, Math.sin(1.2) * scale * f); ctx.fillText(`${f.toFixed(1)} R`, x + 7, y); });

    // feature pins and labels live in screen space so they stay crisp and round
    const pins: { id: string; x: number; y: number }[] = [];
    features.forEach((feature) => {
      const [x, y] = project(Math.cos(feature.angle) * feature.radius * scale, Math.sin(feature.angle) * feature.radius * scale);
      pins.push({ id: feature.id, x, y });
      const on = selected === feature.id;
      ctx.beginPath(); ctx.arc(x, y, on ? 6.5 : 4.5, 0, Math.PI * 2);
      ctx.fillStyle = feature.color; ctx.shadowColor = feature.color; ctx.shadowBlur = on ? 22 : 9; ctx.fill(); ctx.shadowBlur = 0;
      if (on) { ctx.beginPath(); ctx.arc(x, y, 14, 0, Math.PI * 2); ctx.strokeStyle = feature.color; ctx.globalAlpha = 0.7; ctx.lineWidth = 1.5; ctx.stroke(); ctx.globalAlpha = 1; }
      if (!wide) return;
      const dir = x >= cx ? 1 : -1, lx = x + dir * 34, ly = y - 26;
      ctx.beginPath(); ctx.moveTo(x + dir * 8, y - 5); ctx.lineTo(lx, ly); ctx.lineTo(lx + dir * 14, ly);
      ctx.strokeStyle = on ? feature.color : "rgba(235,230,218,.3)"; ctx.lineWidth = 1; ctx.stroke();
      ctx.font = `${on ? 600 : 400} 12.5px 'Instrument Sans', system-ui, sans-serif`; ctx.textAlign = dir === 1 ? "left" : "right";
      ctx.fillStyle = on ? "#f6f1e6" : "rgba(235,230,218,.62)"; ctx.fillText(feature.label, lx + dir * 20, ly); ctx.textAlign = "left";
    });
    pinsRef.current = pins;
  }, [inclination, rotation, zoom, showDisk, showOrbits, selected]);

  useEffect(() => {
    draw();
    const canvas = canvasRef.current;
    if (!canvas) return;
    const observer = typeof ResizeObserver !== "undefined" ? new ResizeObserver(draw) : null;
    observer?.observe(canvas);
    window.addEventListener("resize", draw);
    return () => { observer?.disconnect(); window.removeEventListener("resize", draw); };
  }, [draw]);

  // slow automatic orbit, paused while dragging
  useEffect(() => {
    if (!autoOrbit) return;
    let id = 0, last = performance.now();
    const tick = (t: number) => { if (!dragRef.current) setRotation((r) => r + (t - last) * 0.005); last = t; id = requestAnimationFrame(tick); };
    id = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(id);
  }, [autoOrbit]);

  const reset = () => { setInclination(35); setRotation(-18); setZoom(1); setSelected("ring"); };
  const onPointerDown = (event: ReactPointerEvent<HTMLCanvasElement>) => {
    dragRef.current = { x: event.clientX, y: event.clientY, rotation, inclination };
    movedRef.current = false;
    event.currentTarget.setPointerCapture(event.pointerId);
  };
  const onPointerMove = (event: ReactPointerEvent<HTMLCanvasElement>) => {
    const d = dragRef.current;
    if (!d) return;
    const dx = event.clientX - d.x, dy = event.clientY - d.y;
    if (Math.abs(dx) + Math.abs(dy) > 4) movedRef.current = true;
    setRotation(d.rotation + dx * 0.45);
    setInclination(Math.round(clamp(d.inclination + dy * 0.25, 0, 80)));
  };
  const onPointerUp = (event: ReactPointerEvent<HTMLCanvasElement>) => {
    dragRef.current = null;
    if (movedRef.current) return;
    const rect = event.currentTarget.getBoundingClientRect();
    const x = event.clientX - rect.left, y = event.clientY - rect.top;
    const hit = pinsRef.current.map((p) => ({ id: p.id, d: Math.hypot(p.x - x, p.y - y) })).sort((a, b) => a.d - b.d)[0];
    if (hit && hit.d < 24) setSelected(hit.id);
  };

  return <main className="xp-page">
    <canvas ref={canvasRef} className="xp-canvas" aria-label="Interactive conceptual protoplanetary disk model. Drag to rotate and tilt, click a marker to inspect it." onPointerDown={onPointerDown} onPointerMove={onPointerMove} onPointerUp={onPointerUp} onPointerCancel={() => { dragRef.current = null; }} onWheel={(event) => setZoom((value) => clamp(value - event.deltaY * 0.001, 0.65, 1.5))} />

    <header className="xp-top">
      <div className="xp-title">
        <Link to="/" className="xp-back"><ArrowLeft size={15} /> Back to DISKWISE</Link>
        <span className="xp-kicker"><Sparkles size={13} /> Interactive research preview</span>
        <h1>Protoplanetary disk explorer</h1>
        <p>Drag to rotate and tilt, scroll to zoom, and tap a marker to read what it represents.</p>
      </div>
      <span className="xp-status"><i /> Preview mode</span>
    </header>

    <aside className="xp-rail xp-glass" aria-label="Feature inspector">
      <span className="xp-eyebrow">Features</span>
      {features.map((feature) => (
        <button key={feature.id} className={`xp-pin ${selected === feature.id ? "on" : ""}`} aria-pressed={selected === feature.id} onClick={() => setSelected(feature.id)}>
          <i style={{ background: feature.color, boxShadow: `0 0 10px ${feature.color}` }} />
          <span><strong>{feature.label}</strong><small>{feature.detail}</small></span>
        </button>
      ))}
    </aside>

    <div className="xp-dock xp-glass" role="group" aria-label="Scene controls">
      <label className="xp-slider" htmlFor="inclination"><span>Tilt <b>{inclination}°</b></span><input id="inclination" type="range" min="0" max="80" value={inclination} onChange={(event) => setInclination(Number(event.target.value))} /></label>
      <label className="xp-slider" htmlFor="zoom"><span>Zoom <b>{zoom.toFixed(2)}×</b></span><input id="zoom" type="range" min="0.65" max="1.5" step="0.05" value={zoom} onChange={(event) => setZoom(Number(event.target.value))} /></label>
      <div className="xp-toggles">
        <button aria-pressed={showDisk} onClick={() => setShowDisk((v) => !v)}>{showDisk ? <Eye size={15} /> : <EyeOff size={15} />} Disk</button>
        <button aria-pressed={showOrbits} onClick={() => setShowOrbits((v) => !v)}>{showOrbits ? <Eye size={15} /> : <EyeOff size={15} />} Orbits</button>
        <button aria-pressed={autoOrbit} onClick={() => setAutoOrbit((v) => !v)}><Orbit size={15} /> Auto-orbit</button>
        <button onClick={reset} aria-label="Reset view" className="xp-reset"><RotateCcw size={15} /></button>
      </div>
    </div>

    <div className="xp-note"><CircleHelp size={16} /><p><strong>Scientific note</strong>This is a procedural illustration, not an ALMA observation or a planet-detection result. Real-data visualization will use your authenticated FITS image and its metadata.</p></div>
    <Link className="xp-cta" to="/login">Open research workspace <ArrowRight size={15} /></Link>
  </main>;
}
