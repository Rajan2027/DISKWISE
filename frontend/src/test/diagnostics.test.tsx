import { afterEach, describe, expect, it, vi } from "vitest";
import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import Clusters from "../pages/Clusters";
import { Landscape } from "../pages/Inference";
import { ModelDiagnostics, RunStatistics } from "../components/PipelineDiagnostics";
import { PcaVariance } from "../components/ClusterDiagnostics";
import { job, mockFetch, page, renderAt } from "./helpers";

type Trace = Record<string, any>;
type PlotProps = { data: Trace[]; layout?: Trace };
const plots = vi.hoisted(() => [] as { data: Trace[]; layout?: Trace }[]);
vi.mock("../components/Plot", () => ({ default: (props: PlotProps) => { plots.push(props); return <div data-testid="plot" />; } }));
afterEach(() => { vi.restoreAllMocks(); plots.length = 0; });
const lastWith = (pred: (p: PlotProps) => boolean) => [...plots].reverse().find(pred);

const results = {
  clustering_run_id: 1, config: {}, metrics: { n_clusters: 2, n_noise: 0, noise_fraction: 0, silhouette: 0.8, davies_bouldin: 0.2 }, metrics_note: "Internal metrics only.", stability: null,
  pca_explained_variance: [0.5, 0.3, 0.2],
  clusters: [{ id: 1, label: 0, size: 3, annotation: null }, { id: 2, label: 1, size: 2, annotation: null }],
  assignments: { total: 5, limit: 1000, offset: 0, items: [1, 2, 3, 4, 5].map((i) => ({ image_id: i, filename: `planet${i}.fits`, label: i <= 3 ? 0 : 1, probability: i === 1 ? 0.2 : 1, umap: [i, i * 2] })) },
};
const feat = (base: number) => [1, 2, 3, 4, 5].map((i) => (i === 3 ? null : base + i));
const measurements = {
  job_id: 11, n: 5, image_ids: [1, 2, 3, 4, 5], filenames: [1, 2, 3, 4, 5].map((i) => `planet${i}.fits`), labels: [0, 0, 0, 1, 1], probabilities: [0.2, 1, 1, 1, 1],
  umap: [1, 2, 3, 4, 5].map((i) => [i, i * 2]), units_note: "legacy measurements, preprocessed units", note: "Proxies, not detections.",
  features: { total_flux: feat(100), peak_flux: feat(1), central_flux: feat(2), ring_fraction: feat(0.1), outer_fraction: feat(3), radial_std: feat(4), asymmetry: feat(5), n_bright_regions: feat(6) },
};
const tree = { root: 10, n_points: 5, lambda_note: "lambda = 1 / distance.", nodes: [
  { id: 10, parent: null, x: 0.5, size: 5, lambda_birth: 0, lambda_death: 0.8, selected: false, children: [11, 12] },
  { id: 11, parent: 10, x: 0, size: 3, lambda_birth: 0.8, lambda_death: 1.5, selected: true, children: [] },
  { id: 12, parent: 10, x: 1, size: 2, lambda_birth: 0.8, lambda_death: 1.2, selected: false, children: [] }] };
const routes = (extra: object[] = []) => [
  ...extra,
  { match: "/api/clustering/11/radial-profiles", body: { job_id: 11, bins: 2, radius: [0.2, 0.8], radius_unit: "x", note: "n", clusters: [] } },
  { match: "/api/clustering/11/measurements", body: measurements },
  { match: "/api/clustering/11/condensed-tree", body: tree },
  { match: "/api/clustering/11/results", body: results },
  { match: "/api/jobs?", body: page([job({ id: 11, kind: "clustering", status: "completed" })]) },
] as Parameters<typeof mockFetch>[0];
const mainUmap = () => lastWith((p) => p.layout?.xaxis?.title === "UMAP-1" && p.data.some((t) => t.name?.startsWith("Cluster 0") && t.marker && !t.marker.showscale))!;

describe("cluster explorer: new diagnostic views", () => {
  it("sizes UMAP points by membership probability, and can switch that off", async () => {
    mockFetch(routes()); renderAt(<Clusters />);
    await screen.findByText("Point size = membership probability");
    await waitFor(() => expect(mainUmap()).toBeDefined());
    const sizes = mainUmap().data[0].marker.size as number[];
    expect(sizes).toHaveLength(3);
    expect(sizes[0]).toBeLessThan(sizes[1]);                       // p = 0.2 draws smaller than p = 1
    await userEvent.click(screen.getByLabelText("Point size = membership probability"));
    await waitFor(() => expect(mainUmap().data[0].marker.size).toBe(8));
  });

  it("plots cumulative PCA variance from the stored per-component ratios", async () => {
    mockFetch(routes()); renderAt(<Clusters />);
    await screen.findByText(/PCA variance explained/);
    const p = lastWith((q) => q.layout?.xaxis?.title === "Number of PCA components")!;
    expect(p.data[0].y.map((v: number) => Math.round(v))).toEqual([50, 80, 100]);
  });

  it("colours the UMAP by the chosen measurement and leaves out images where it is undefined", async () => {
    mockFetch(routes()); renderAt(<Clusters />);
    await screen.findByText("UMAP coloured by a measurement");
    await waitFor(() => expect(lastWith((p) => p.data[0]?.marker?.showscale)).toBeDefined());
    let t = lastWith((p) => p.data[0]?.marker?.showscale)!.data[0];
    expect(t.marker.color).toEqual([0.1 + 1, 0.1 + 2, 0.1 + 4, 0.1 + 5]);                  // image 3 has no value
    expect(screen.getByText(/1 image\(s\) have no value/)).toBeInTheDocument();
    await userEvent.selectOptions(screen.getByLabelText("Measurement"), "central_flux");
    await waitFor(() => expect(lastWith((p) => p.data[0]?.marker?.showscale)!.data[0].marker.color).toEqual([3, 4, 6, 7]));
    t = lastWith((p) => p.data[0]?.marker?.showscale)!.data[0];
    expect(t.x).toEqual([1, 2, 4, 5]);
  });

  it("loads per-cluster histograms only when asked, one per measurement with every cluster overlaid", async () => {
    mockFetch(routes()); renderAt(<Clusters />);
    const open = await screen.findByRole("button", { name: "Show Per-cluster histograms of each measurement" });
    expect(open).toHaveAttribute("aria-expanded", "false");
    expect(plots.some((p) => p.data[0]?.type === "histogram")).toBe(false);
    await userEvent.click(open);
    await waitFor(() => expect(plots.filter((p) => p.data[0]?.type === "histogram").length).toBeGreaterThanOrEqual(8));
    const h = lastWith((p) => p.data[0]?.type === "histogram" && p.data[0].x.length === 2 && p.data[0].name.startsWith("Cluster 0"))!;
    expect(h.data.map((t) => t.name)).toEqual(["Cluster 0 (3)", "Cluster 1 (2)"]);
    expect(h.data[0].x).toHaveLength(2);                                                  // cluster 0 minus the null measurement
    expect(h.layout!.barmode).toBe("overlay");
  });

  it("fetches the condensed tree only on demand and highlights the clusters HDBSCAN kept", async () => {
    const calls = mockFetch(routes()); renderAt(<Clusters />);
    const open = await screen.findByRole("button", { name: "Show HDBSCAN condensed tree" });
    expect(calls.some((c) => c.url.includes("condensed-tree"))).toBe(false);
    await userEvent.click(open);
    await waitFor(() => expect(calls.some((c) => c.url.includes("condensed-tree"))).toBe(true));
    await waitFor(() => expect(lastWith((p) => p.layout?.yaxis?.autorange === "reversed")).toBeDefined());
    const bars = lastWith((p) => p.layout?.yaxis?.autorange === "reversed")!.data.filter((t) => t.text);
    expect(bars).toHaveLength(3);
    expect(bars.filter((t) => t.line.color === "#2A9D8F")).toHaveLength(1);
    expect(bars.find((t) => t.text.includes("selected cluster"))!.y).toEqual([0.8, 1.5]);
    expect(await screen.findByText(/lambda = 1 \/ distance/)).toBeInTheDocument();
  });

  it("explains a missing condensed tree instead of hiding the page", async () => {
    mockFetch(routes([{ match: "/api/clustering/11/condensed-tree", status: 409, body: { detail: "no saved state" } }])); renderAt(<Clusters />);
    await userEvent.click(await screen.findByRole("button", { name: "Show HDBSCAN condensed tree" }));
    expect(await screen.findByText(/no saved state/)).toBeInTheDocument();
    expect(screen.getByText("Cluster explorer")).toBeInTheDocument();
  });

  it("offers the clustering state download with a pickle safety warning", async () => {
    mockFetch(routes()); renderAt(<Clusters />);
    const link = await screen.findByRole("link", { name: /Download clustering state/ });
    expect(link).toHaveAttribute("href", "/api/clustering/11/state");
    expect(screen.getByText(/Only load a copy that you downloaded from your own server/)).toBeInTheDocument();
  });

  it("keeps the page usable when measurements cannot be loaded", async () => {
    mockFetch(routes([{ match: "/api/clustering/11/measurements", status: 409, body: { detail: "No preprocessed images are available for this run" } }])); renderAt(<Clusters />);
    expect(await screen.findByText(/No preprocessed images are available/)).toBeInTheDocument();
    expect(screen.getByText("Point size = membership probability")).toBeInTheDocument();
  });

  it("shows total and peak flux in a cluster's morphology summary", async () => {
    const feats = Object.fromEntries(["total_flux", "peak_flux", "central_flux", "ring_fraction", "outer_fraction", "radial_std", "asymmetry", "n_bright_regions"].map((k) => [k, { n: 3, mean: 1.5, median: 1.5, std: 0.25 }]));
    mockFetch(routes([{ match: "/api/clusters/1/morphology-summary", body: { features: feats, feature_units_note: "units", interpretation_note: "Descriptive." } }])); renderAt(<Clusters />);
    await userEvent.click(await screen.findByRole("button", { name: /Cluster 0/ }));
    expect(await screen.findByText("total flux")).toBeInTheDocument();
    expect(screen.getByText("peak flux")).toBeInTheDocument();
  });
});

describe("PcaVariance", () => {
  it("renders nothing when there is no variance data", () => {
    const { container } = renderAt(<PcaVariance ratios={[]} />);
    expect(container.textContent).toBe("");
  });
});

const run = (id: number, size = 32) => ({ id, job_id: id, dataset_id: 1, n_images: 24, config: { target_size: size }, n_warnings: 0, created_at: "2026-11-01T00:00:00Z" });
const model = (id: number, over: object = {}) => ({ id, name: `m${id}`, architecture: "DiskAutoEncoder", latent_dim: 64, img_size: 32, n_parameters: 1, created_at: "2026-11-01T00:00:00Z", training_config: {},
  training_summary: { history: { train_loss: [0.5, 0.1, 0.05], val_loss: [null, null, null], lr: [6e-5, 3e-4, 2e-4] } }, ...over });

describe("pipeline diagnostics", () => {
  it("shows pixel statistics and a reproducible sample grid only after a run is chosen", async () => {
    const calls = mockFetch([{ match: "/api/preprocessing-runs/2/pixel-statistics", body: { preprocessing_run_id: 2, n: 3, filenames: ["a", "b", "c"], mean: [0.1, 0.2, 0.3], std: [0.2, 0.2, 0.3], peak: [1, 1, 0.9], summary: {}, note: "Statistics of preprocessed pixels." } }]);
    renderAt(<RunStatistics runs={[run(1), run(2)]} />);
    expect(calls).toHaveLength(0);
    await userEvent.selectOptions(screen.getByLabelText("Preprocessing run"), "2");
    expect(await screen.findByText(/Statistics of preprocessed pixels/)).toBeInTheDocument();
    expect(plots.filter((p) => p.data[0]?.type === "histogram")).toHaveLength(3);
    const img = screen.getByRole("img", { name: /seed 0/ });
    expect(img).toHaveAttribute("src", "/api/preprocessing-runs/2/sample-grid?n=16&seed=0");
    await userEvent.click(screen.getByRole("button", { name: "New random sample" }));
    expect(screen.getByRole("img", { name: /seed 1/ })).toHaveAttribute("src", expect.stringContaining("seed=1"));
  });

  it("plots loss and the learning-rate schedule, and only offers runs at the model's image size", async () => {
    renderAt(<ModelDiagnostics models={[model(1)]} runs={[run(5, 32), run(6, 64)]} />);
    const loss = lastWith((p) => p.layout?.yaxis?.title === "Loss (MSE + gradient)")!;
    expect(loss.data).toHaveLength(1);                              // no validation series when there was no validation split
    expect(loss.data[0].y).toEqual([0.5, 0.1, 0.05]);
    expect(lastWith((p) => p.layout?.yaxis?.title === "Learning rate")!.data[0].y).toEqual([6e-5, 3e-4, 2e-4]);
    const select = screen.getByLabelText("Preprocessing run for reconstructions");
    expect(within(select).queryByText(/#6/)).toBeNull();
    expect(within(select).getByText(/#5/)).toBeInTheDocument();
  });

  it("adds a validation curve when one was recorded, and links the reconstruction image and checkpoint", async () => {
    const m = model(3, { training_summary: { history: { train_loss: [0.5, 0.1], val_loss: [0.6, 0.2], lr: [3e-4, 2e-4] } } });
    renderAt(<ModelDiagnostics models={[m]} runs={[run(5)]} />);
    expect(lastWith((p) => p.layout?.yaxis?.title === "Loss (MSE + gradient)")!.data.map((t) => t.name)).toEqual(["train", "validation"]);
    expect(screen.queryByRole("img", { name: /reconstruction/i })).toBeNull();
    await userEvent.selectOptions(screen.getByLabelText("Preprocessing run for reconstructions"), "5");
    expect(screen.getByRole("img", { name: /Input, reconstruction and residual/ })).toHaveAttribute("src", "/api/models/3/reconstruction?preprocessing_run_id=5&n=6&seed=0");
    expect(screen.getByRole("link", { name: /Download model checkpoint/ })).toHaveAttribute("href", "/api/models/3/checkpoint");
  });

  it("says so when no training history was stored", () => {
    renderAt(<ModelDiagnostics models={[model(1, { training_summary: {} })]} runs={[]} />);
    expect(screen.getByText("No training history was stored for this model.")).toBeInTheDocument();
    expect(screen.getByText(/No run at 32 px/)).toBeInTheDocument();
  });
});

describe("inference: new points on the training UMAP", () => {
  it("draws training points dimmed and new observations as stars at their own coordinates", async () => {
    mockFetch([{ match: "/api/clustering/11/results", body: results }]);
    const result = { n_files: 1, prediction_method: "approximate_predict", scientific_caution: "c", results: [{ filename: "new.fits", cluster: 1, cluster_label: "Cluster 1", membership_strength: 0.7, umap: [9.5, 8.5], morphology: {}, morphology_units_note: "", warnings: [] }] } as never;
    renderAt(<Landscape runId={11} result={result} />);
    await waitFor(() => expect(lastWith((p) => p.data.some((t) => t.name === "New observations"))).toBeDefined());
    const traces = lastWith((p) => p.data.some((t) => t.name === "New observations"))!.data;
    expect(traces.filter((t) => t.name.includes("training")).map((t) => t.name)).toEqual(["Cluster 0 (training, 3)", "Cluster 1 (training, 2)"]);
    const stars = traces.find((t) => t.name === "New observations")!;
    expect(stars.x).toEqual([9.5]); expect(stars.y).toEqual([8.5]); expect(stars.marker.symbol).toBe("star");
  });

  it("explains a failure to load the training embedding", async () => {
    mockFetch([{ match: "/api/clustering/11/results", status: 404, body: { detail: "Job not found" } }]);
    renderAt(<Landscape runId={11} result={{ n_files: 0, results: [] } as never} />);
    expect(await screen.findByText(/Job not found/)).toBeInTheDocument();
  });
});
