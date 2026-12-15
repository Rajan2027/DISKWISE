import { afterEach, describe, expect, it, vi } from "vitest";
import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import Validation from "../pages/Validation";
import { job, mockFetch, page, renderAt } from "./helpers";

afterEach(() => vi.restoreAllMocks());

const model = { id: 3, name: "disk-v1", architecture: "cae", latent_dim: 64, img_size: 128, n_parameters: 1000, dataset_id: 1, created_at: "2026-11-01T00:00:00Z",
  training_config: {}, training_summary: { best_monitored_loss: 0.01, device: "cpu", n_train: 20, n_val: 0 } };
const pre = (id: number, dataset_id: number) => ({ id, job_id: id, dataset_id, n_images: 24, config: { preset: "flux_preserving", target_size: 128 }, n_warnings: 0, created_at: "2026-11-01T00:00:00Z" });
const clusterRun = { id: 1, job_id: 11, feature_extraction_id: 5, created_at: "2026-11-02T00:00:00Z", n_clusters: 3, noise_fraction: 0.1, silhouette: 0.4, davies_bouldin: 1.2, space: "umap", seed: 0, min_cluster_size: 5, stability_ari_mean: null };
const heldoutRun = { id: 9, job_id: 21, model_version_id: 3, kind: "heldout", params: { heldout_dataset_id: 2, training_dataset_id: 1 }, created_at: "2026-11-03T00:00:00Z",
  results: { train: { n: 24, mean: 0.01, median: 0.01, p90: 0.02 }, heldout: { n: 12, mean: 0.015, median: 0.014, p90: 0.03 }, mean_ratio: 1.5, training_preprocessing_run_id: 1, n_overlapping_with_training: 4, note: "n" } };

const routes = (extra: object[] = [], results: unknown[] = []) => [
  ...extra,                                               // specific routes first: the first matching route wins
  { match: "/api/validation/checklist", body: [{ key: "independent_test", label: "Independent test dataset", status: "pending", detail: "No evaluation on a separate dataset has been run." }] },
  { match: "/api/validation/results", body: results },
  { match: "/api/models?", body: page([model]) },
  { match: "/api/preprocessing-runs", body: [pre(1, 1), pre(2, 2)] },
  { match: "/api/features", body: [] },
  { match: "/api/clustering", body: [clusterRun] },
] as Parameters<typeof mockFetch>[0];

describe("validation: checklist summary", () => {
  it("counts only checks that stored evidence can satisfy", async () => {
    mockFetch(routes());
    renderAt(<Validation />);
    expect(await screen.findByText("0 of 1 automatic checks with stored evidence")).toBeInTheDocument();
  });
});

describe("validation: held-out dataset evaluation", () => {
  it("only offers preprocessing runs from a different dataset than the model's, then starts the job", async () => {
    const calls = mockFetch(routes([
      { match: "/api/validation/heldout", method: "POST", status: 202, body: job({ id: 31, kind: "heldout", status: "queued", progress: 0 }) },
      { match: "/api/jobs/31", body: job({ id: 31, kind: "heldout", status: "completed", progress: 1 }) },
    ]));
    renderAt(<Validation />);
    await userEvent.selectOptions(await screen.findByLabelText("Model to evaluate"), "3");
    const runSelect = screen.getByLabelText("Held-out preprocessing run");
    expect(within(runSelect).queryByText(/#1 · dataset 1/)).toBeNull();            // the training dataset is not offered
    await userEvent.selectOptions(runSelect, "2");
    await userEvent.click(screen.getByRole("button", { name: "Run held-out evaluation" }));
    const post = calls.find((c) => c.method === "POST" && c.url.includes("/api/validation/heldout"))!;
    expect(JSON.parse(post.body!)).toEqual({ model_version_id: 3, preprocessing_run_id: 2, max_images: 100 });
  });

  it("asks for both selections before sending anything", async () => {
    const calls = mockFetch(routes());
    renderAt(<Validation />);
    await userEvent.click(await screen.findByRole("button", { name: "Run held-out evaluation" }));
    expect(await screen.findByRole("alert")).toHaveTextContent(/different dataset/);
    expect(calls.some((c) => c.method === "POST")).toBe(false);
  });

  it("shows the ratio and warns when held-out images also appear in the training data", async () => {
    mockFetch(routes([], [heldoutRun]));
    renderAt(<Validation />);
    const table = within(await screen.findByRole("region", { name: "Held-out evaluation results" })).getByRole("table");
    expect(within(table).getByText("1.50")).toBeInTheDocument();
    expect(within(table).getByText("4 also in training data")).toBeInTheDocument();
  });
});

describe("validation: comparison with known simulation properties", () => {
  const stored = { pattern: "^(planet\\d+)_", n_reference_groups: 6, ari: 0.512, nmi: 0.634, purity: 0.789, note: "Reference labels come from the supplied filename pattern.", validation_run_id: 4, job_id: 40 };

  it("stores the comparison for the chosen run and pattern and shows the scores", async () => {
    const calls = mockFetch(routes([{ match: "/api/validation/external", method: "POST", body: stored }]));
    renderAt(<Validation />);
    await userEvent.selectOptions(await screen.findByLabelText("Clustering run"), "11");
    await userEvent.click(screen.getByRole("button", { name: "Compare with reference" }));
    expect(await screen.findByText("0.512")).toBeInTheDocument();
    expect(screen.getByText("0.634")).toBeInTheDocument();
    expect(screen.getByText("0.789")).toBeInTheDocument();
    const post = calls.find((c) => c.method === "POST" && c.url.includes("/api/validation/external"))!;
    expect(JSON.parse(post.body!)).toEqual({ clustering_job_id: 11, pattern: "^(planet\\d+)_" });
  });

  it("refreshes the checklist after storing, so the row can turn completed", async () => {
    const calls = mockFetch(routes([{ match: "/api/validation/external", method: "POST", body: stored }]));
    renderAt(<Validation />);
    await userEvent.selectOptions(await screen.findByLabelText("Clustering run"), "11");
    const before = calls.filter((c) => c.url.includes("/api/validation/checklist")).length;
    await userEvent.click(screen.getByRole("button", { name: "Compare with reference" }));
    await screen.findByText("0.512");
    await waitFor(() => expect(calls.filter((c) => c.url.includes("/api/validation/checklist")).length).toBeGreaterThan(before));
  });

  it("asks for a clustering run before sending anything", async () => {
    const calls = mockFetch(routes());
    renderAt(<Validation />);
    await userEvent.click(await screen.findByRole("button", { name: "Compare with reference" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Choose a clustering run.");
    expect(calls.some((c) => c.method === "POST")).toBe(false);
  });

  it("shows the server's error for an invalid pattern", async () => {
    mockFetch(routes([{ match: "/api/validation/external", method: "POST", status: 422, body: { detail: "Pattern needs exactly one capture group" } }]));
    renderAt(<Validation />);
    await userEvent.selectOptions(await screen.findByLabelText("Clustering run"), "11");
    await userEvent.click(screen.getByRole("button", { name: "Compare with reference" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Pattern needs exactly one capture group");
  });

  it("lists earlier comparisons with the pattern each one used, apart from the robustness table", async () => {
    const run = { id: 7, job_id: 40, model_version_id: 3, kind: "external", params: { clustering_job_id: 11, pattern: "^(sim\\d+)_" }, created_at: "2026-11-04T00:00:00Z",
      results: { pattern: "^(sim\\d+)_", n_reference_groups: 5, ari: 0.25, nmi: 0.5, purity: 0.75, note: "n" } };
    mockFetch(routes([], [run]));
    renderAt(<Validation />);
    const table = within(await screen.findByRole("region", { name: "Reference comparison results" })).getByRole("table");
    expect(within(table).getByText("^(sim\\d+)_")).toBeInTheDocument();
    expect(within(table).getByText("0.750")).toBeInTheDocument();
    expect(screen.getByText("No experiments run yet")).toBeInTheDocument();      // an external run is not a robustness experiment
  });
});

describe("validation: next steps on the checklist", () => {
  const items = [
    { key: "group_split", label: "Simulation-level train/validation split", status: "pending", detail: "No model has been trained with a validation split." },
    { key: "hdbscan_sensitivity", label: "HDBSCAN parameter sensitivity", status: "pending", detail: "No parameter sweep has been run." },
    { key: "real_data", label: "Real ALMA data evaluation", status: "pending", detail: "No dataset is marked 'observed'." },
    { key: "rotation", label: "Rotation robustness", status: "completed", detail: "Embedding consistency under rotation." },
  ];

  it("links each unfinished check to where it can be done, and only those", async () => {
    mockFetch(routes([{ match: "/api/validation/checklist", body: items }]));
    renderAt(<Validation />);
    expect(await screen.findByRole("link", { name: "Train with a validation split: Simulation-level train/validation split" })).toHaveAttribute("href", "/pipeline");
    expect(screen.getByRole("link", { name: "Run sweep: HDBSCAN parameter sensitivity" })).toHaveAttribute("href", "#validation-sweep");
    expect(screen.getByRole("link", { name: "Open datasets: Real ALMA data evaluation" })).toHaveAttribute("href", "/datasets");
    expect(screen.queryByRole("link", { name: /Rotation robustness/ })).toBeNull();            // completed rows need no next step
  });
});
