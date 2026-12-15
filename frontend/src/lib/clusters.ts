// Shared cluster identity: colours and names must match everywhere a cluster is drawn.
// Okabe–Ito (colour-vision-safe) plus two Tol colours; noise is neutral grey.
const PALETTE = ["#E69F00", "#56B4E9", "#009E73", "#F0E442", "#0072B2", "#D55E00", "#CC79A7", "#882255", "#44AA99", "#DDCC77"];
export const colorOf = (label: number) => (label < 0 ? "#8b95a1" : PALETTE[label % PALETTE.length]);
export const clusterName = (label: number) => (label < 0 ? "Noise" : `Cluster ${label}`);
/** "#RRGGBB" plus an opacity (0-1) as a CSS colour, for translucent bands. */
export const withAlpha = (hex: string, alpha: number) => {
  const n = parseInt(hex.slice(1), 16);
  return `rgba(${(n >> 16) & 255}, ${(n >> 8) & 255}, ${n & 255}, ${alpha})`;
};

