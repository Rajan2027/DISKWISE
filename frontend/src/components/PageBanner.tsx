import { useLocation } from "react-router-dom";
import { img } from "../assets/gallery";
import treeOfLife from "../assets/tree-of-life.jpg";

type Banner = { match: (p: string) => boolean; src: string; group: string; text: string; pos?: string };

/** Each page header uses an image that matches what the page does. */
const banners: Banner[] = [
  { match: (p) => p === "/", src: img.heroDiskGlow, group: "Workspace", text: "Datasets, models and the latest cluster map in one place.", pos: "50% 45%" },
  { match: (p) => p.startsWith("/datasets") || p.startsWith("/images"), src: img.diskOrange, group: "Workspace", text: "Upload FITS observations and check them before analysis.", pos: "50% 40%" },
  { match: (p) => p.startsWith("/pipeline"), src: img.cleanImaging, group: "Analysis", text: "Preprocess, train the autoencoder and extract features.", pos: "50% 38%" },
  { match: (p) => p.startsWith("/clusters"), src: img.umapCloud, group: "Analysis", text: "Compare groups of disks that share similar morphology.", pos: "50% 45%" },
  { match: (p) => p.startsWith("/inference"), src: treeOfLife, group: "Analysis · New-data inference", text: "Map new astronomical observations into an existing morphology landscape.", pos: "50% 42%" },
  { match: (p) => p.startsWith("/validation"), src: img.correlationPanels, group: "Analysis", text: "Test how stable the clusters are across splits and settings.", pos: "50% 45%" },
  { match: (p) => p.startsWith("/reports"), src: img.hltauTwhya, group: "Insights", text: "Export the parameters, seeds and results of a run.", pos: "20% 40%" },
  { match: (p) => p.startsWith("/jobs"), src: img.solarSystem, group: "Insights", text: "Every job with its status, parameters and outputs.", pos: "50% 50%" },
  { match: (p) => p.startsWith("/settings"), src: img.blackholeDisk, group: "Account", text: "Review active sign-in sessions and account security events.", pos: "50% 30%" },
];

export default function PageBanner() {
  const { pathname } = useLocation();
  if (pathname.startsWith("/datasets") || pathname.startsWith("/images")) return null;
  const b = banners.find((x) => x.match(pathname));
  if (!b) return null;
  return (
    <div className="gx-banner" data-home={pathname === "/" ? "" : undefined} aria-hidden="true">
      <img src={b.src} alt="" style={{ objectPosition: b.pos }} loading="lazy" decoding="async" />
      <div className="gx-banner-copy">
        <span className="gx-banner-eyebrow">{b.group}</span>
        <p>{b.text}</p>
      </div>
    </div>
  );
}

/** Top-of-page backdrop for each workspace route (fades to the solid page colour). */
const backgrounds: [(p: string) => boolean, string][] = [
  [(p) => p === "/", img.heroDiskGlow],
  [(p) => p.startsWith("/datasets") || p.startsWith("/images"), img.solarSystem],
  [(p) => p.startsWith("/pipeline"), img.blackholeDisk],
  [(p) => p.startsWith("/clusters"), img.umapCloud],
  [(p) => p.startsWith("/inference"), treeOfLife],
  [(p) => p.startsWith("/validation"), img.correlationPanels],
  [(p) => p.startsWith("/reports"), img.solarSystem],
  [(p) => p.startsWith("/jobs"), img.solarSystem],
  [(p) => p.startsWith("/settings"), img.blackholeDisk],
];

export function pageBackground(pathname: string): string {
  return backgrounds.find(([m]) => m(pathname))?.[1] ?? img.solarSystem;
}
