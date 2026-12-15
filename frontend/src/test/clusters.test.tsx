import { afterEach, describe, expect, it, vi } from "vitest";
import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import Clusters from "../pages/Clusters";
import { job, mockFetch, page, renderAt } from "./helpers";

type Trace = { name?: string; fill?: string; fillcolor?: string; opacity?: number; line?: { width: number; color?: string }; x: number[]; y: number[] };
const plots = vi.hoisted(() => [] as { data: Trace[]; layout?: { xaxis?: { title?: string } } }[]);
vi.mock("../components/Plot", () => ({ default: (props: { data: Trace[]; layout?: { xaxis?: { title?: string } } }) => { plots.push(props); return <div data-testid="plot" />; } }));
afterEach(() => { vi.restoreAllMocks(); plots.length = 0; });

const assignment = (id: number, label: number) => ({ image_id: id, filename: `planet${id}.fits`, label, probability: 1, umap: [id, id] });
const results = { clustering_run_id: 1, config: {}, metrics: { n_clusters: 2, n_noise: 0, noise_fraction: 0, silhouette: 0.8, davies_bouldin: 0.2 }, metrics_note: "Internal metrics only.", stability: null,
  clusters: [{ id: 1, label: 0, size: 3, annotation: null }, { id: 2, label: 1, size: 2, annotation: null }],
  assignments: { total: 5, limit: 1000, offset: 0, items: [assignment(1, 0), assignment(2, 0), assignment(3, 0), assignment(4, 1), assignment(5, 1)] } };
const radius = [0.1, 0.3, 0.5, 0.7, 0.9];
const profiles = { job_id: 11, bins: 5, radius, radius_unit: "fraction of the image half-width", note: "Profiles are measured on the preprocessed images.",
  clusters: [{ label: 0, cluster_id: 1, n: 3, mean: [0.9, 0.7, 0.5, 0.2, 0.0], std: [0.1, 0.1, 0.1, 0.05, 0.0] }, { label: 1, cluster_id: 2, n: 2, mean: [0.2, 0.6, 0.8, 0.3, null], std: [0.05, 0.1, 0.1, 0.1, null] }] };
const routes = (extra: object[] = []) => [
  ...extra,
  { match: "/api/clustering/11/radial-profiles", body: profiles },
  { match: "/api/clustering/11/results", body: results },
  { match: "/api/clustering/11/measurements", body: { job_id: 11, n: 0, image_ids: [], filenames: [], labels: [], probabilities: [], umap: [], features: Object.fromEntries(["total_flux", "peak_flux", "central_flux", "ring_fraction", "outer_fraction", "radial_std", "asymmetry", "n_bright_regions"].map((k) => [k, []])), units_note: "u", note: "n" } },
  { match: "/api/jobs?", body: page([job({ id: 11, kind: "clustering", status: "completed" })]) },
] as Parameters<typeof mockFetch>[0];
const profilePlot = () => { const all = plots.filter((p) => p.layout?.xaxis?.title?.startsWith("Normalised radius")); return all[all.length - 1]; };
const round = (values: number[]) => values.map((v) => Math.round(v * 1e6) / 1e6);          // avoid float noise such as 0.7 + 0.1

describe("cluster explorer: mean radial profile per cluster", () => {
  it("draws one mean line per cluster, named with its size, plus a band for each", async () => {
    const calls = mockFetch(routes());
    renderAt(<Clusters />);
    await screen.findByText("Mean radial profile per cluster");
    await waitFor(() => expect(profilePlot()).toBeDefined());
    expect(calls.some((c) => c.url.includes("/api/clustering/11/radial-profiles"))).toBe(true);
    const traces = profilePlot()!.data;
    expect(traces.filter((t) => t.name).map((t) => t.name)).toEqual(["Cluster 0 (n=3)", "Cluster 1 (n=2)"]);
    expect(traces.filter((t) => t.fill === "toself")).toHaveLength(2);
    expect(screen.getByText("Profiles are measured on the preprocessed images.")).toBeInTheDocument();
  });

  it("keeps gaps as gaps and builds each band from mean plus and minus one standard deviation", async () => {
    mockFetch(routes());
    renderAt(<Clusters />);
    await waitFor(() => expect(profilePlot()).toBeDefined());
    const [band0, , band1] = profilePlot()!.data;
    expect(band0.x).toHaveLength(10);                                      // 5 bins out, 5 back
    expect(round(band0.y.slice(0, 5))).toEqual([1.0, 0.8, 0.6, 0.25, 0.0]);       // mean + SD
    expect(round(band0.y.slice(5))).toEqual([0.0, 0.15, 0.4, 0.6, 0.8]);          // mean - SD, reversed
    expect(band1.x).toHaveLength(8);                                       // the empty last bin is left out of the band, not drawn as zero
    expect(profilePlot()!.data[3].y).toEqual([0.2, 0.6, 0.8, 0.3, null]);
  });

  it("can hide the bands", async () => {
    mockFetch(routes());
    renderAt(<Clusters />);
    await waitFor(() => expect(profilePlot()).toBeDefined());
    await userEvent.click(screen.getByLabelText("Show ±1 SD band"));
    await waitFor(() => expect(profilePlot()!.data.filter((t) => t.fill === "toself")).toHaveLength(0));
    expect(profilePlot()!.data).toHaveLength(2);
  });

  it("emphasises the cluster selected in the list and dims the others", async () => {
    mockFetch(routes());
    renderAt(<Clusters />);
    await waitFor(() => expect(profilePlot()).toBeDefined());
    await userEvent.click(await screen.findByRole("button", { name: "Cluster 1" }));
    await waitFor(() => {
      const lines = profilePlot()!.data.filter((t) => t.name);
      expect(lines.find((t) => t.name!.startsWith("Cluster 1"))).toMatchObject({ opacity: 1, line: { width: 3 } });
      expect(lines.find((t) => t.name!.startsWith("Cluster 0"))).toMatchObject({ opacity: 0.4, line: { width: 1.5 } });
    });
  });

  it("explains a failure and offers a retry without hiding the rest of the page", async () => {
    mockFetch(routes([{ match: "/api/clustering/11/radial-profiles", status: 500, body: { detail: "Profiles failed" } }]));
    renderAt(<Clusters />);
    expect(await screen.findByRole("alert")).toHaveTextContent("Profiles failed");
    expect(screen.getByRole("button", { name: "Retry" })).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Clusters" })).toBeInTheDocument();
  });

  it("says so when a run has no clusters to profile", async () => {
    mockFetch(routes([{ match: "/api/clustering/11/radial-profiles", body: { ...profiles, clusters: [] } }]));
    renderAt(<Clusters />);
    expect(await screen.findByText("No clusters to profile")).toBeInTheDocument();
  });
});
