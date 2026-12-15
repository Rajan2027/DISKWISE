import type { Cmap, Scaling, Stretch } from "../types/api";

export const CMAPS: Cmap[] = ["gray", "inferno", "viridis", "plasma", "magma", "cividis", "turbo", "hot", "afmhot", "gist_heat", "bone", "copper", "cool", "coolwarm", "twilight"];
export const SCALINGS: Scaling[] = ["zscale", "percentile", "minmax", "asinh"];
export const STRETCHES: { value: Stretch | ""; label: string }[] = [
  { value: "", label: "Scaling default" }, { value: "linear", label: "Linear" }, { value: "log", label: "Logarithmic" },
  { value: "sqrt", label: "Square root" }, { value: "asinh", label: "Arcsinh" },
];
/** Named limits the server reports for a histogram, in the order shown as presets. */
export const LIMIT_PRESETS: { key: string; label: string }[] = [
  { key: "zscale", label: "ZScale" }, { key: "percentile", label: "99 %" }, { key: "minmax", label: "Min–max" },
];
