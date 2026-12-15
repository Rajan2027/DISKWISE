import { useEffect, useRef, useState } from "react";
import { Spinner } from "./ui";

type PlotEl = HTMLDivElement & { on?: (ev: string, fn: (e: { points: { customdata?: unknown }[] }) => void) => void; removeAllListeners?: (ev: string) => void };

/** Thin Plotly wrapper. Plotly is loaded lazily so it stays out of the main bundle. */
export default function Plot({ data, layout, onPointClick, height = 460 }: {
  data: unknown[]; layout?: Record<string, unknown>; onPointClick?: (customdata: unknown) => void; height?: number;
}) {
  const ref = useRef<PlotEl>(null);
  const click = useRef(onPointClick);
  click.current = onPointClick;                 // latest handler without re-plotting on every render
  const [ready, setReady] = useState(false);
  const [theme, setTheme] = useState("dark");

  useEffect(() => {                              // re-plot when the shell switches between dark and light
    const shell = ref.current?.closest(".workspace-shell");
    if (!shell) return;
    const read = () => setTheme(shell.classList.contains("theme-light") ? "light" : "dark");
    read();
    const mo = new MutationObserver(read);
    mo.observe(shell, { attributes: true, attributeFilter: ["class"] });
    return () => mo.disconnect();
  }, []);

  useEffect(() => {
    let alive = true;
    const el = ref.current;
    if (!el) return;
    import("plotly.js-dist-min").then(({ default: Plotly }) => {
      if (!alive) return;
      const reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
      const cs = getComputedStyle(el);
      const tok = (name: string, fallback: string) => {            // "21 25 31" -> "rgb(21, 25, 31)"
        const v = cs.getPropertyValue(`--${name}`).trim();
        return v ? `rgb(${v.split(/\s+/).join(", ")})` : fallback;
      };
      const axis = { gridcolor: tok("line", "#2c333c"), zerolinecolor: tok("line-strong", "#46505d"), linecolor: tok("line-strong", "#46505d") };
      const lay = (layout ?? {}) as Record<string, Record<string, unknown> | undefined>;
      Plotly.react(el, data, {
        paper_bgcolor: "rgba(0,0,0,0)", plot_bgcolor: tok("surface", "#15191f"),
        font: { family: cs.fontFamily, color: tok("fg-2", "#afb7c1"), size: 13 }, autosize: true, height,
        margin: { l: 48, r: 12, t: 16, b: 40 }, legend: { orientation: "h", y: -0.15 }, transition: { duration: reduce ? 0 : 150 }, ...layout,
        xaxis: { ...axis, ...lay.xaxis }, yaxis: { ...axis, ...lay.yaxis },
      }, { responsive: true, displaylogo: false }).then(() => {
        if (!alive) return;
        setReady(true);
        el.removeAllListeners?.("plotly_click");
        el.on?.("plotly_click", (e) => click.current?.(e.points[0]?.customdata));
      });
    });
    return () => { alive = false; };
  }, [data, layout, height, theme]);

  useEffect(() => {                              // purge only when the component unmounts
    const el = ref.current;
    return () => { if (el) import("plotly.js-dist-min").then(({ default: P }) => P.purge(el)); };
  }, []);

  return <div className="relative">{!ready && <div className="absolute inset-0 flex items-center justify-center"><Spinner /></div>}<div ref={ref} style={{ minHeight: height }} /></div>;
}
