import { afterEach, describe, expect, it, vi } from "vitest";
import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import Jobs from "../pages/Jobs";
import Pipeline, { canCancel } from "../pages/Pipeline";
import { job, mockFetch, page, renderAt } from "./helpers";

afterEach(() => vi.restoreAllMocks());

const model = (o = {}) => ({ id: 3, name: "disk-v1", architecture: "cae", latent_dim: 64, img_size: 128, n_parameters: 1000, created_at: "2026-11-01T00:00:00Z",
  training_config: {}, training_summary: { best_monitored_loss: 0.01, device: "cpu", n_train: 20, n_val: 0 }, ...o });
const feat = (o = {}) => ({ id: 5, job_id: 11, preprocessing_run_id: 1, model_version_id: 3, model_name: "disk-v1", dataset_id: 1, n_clustering_runs: 0, n_images: 24, latent_dim: 64, created_at: "2026-11-01T00:00:00Z", ...o });
const baseRoutes = (extra: object[] = [], feats = [feat()]) => [
  ...extra,                                         // specific routes first: the first matching route wins
  { match: "/api/preprocessing-runs", body: [{ id: 1, n_images: 24, config: { preset: "flux_preserving", target_size: 128 } }] },
  { match: "/api/models?", body: page([model()]) },
  { match: "/api/features", body: feats },
] as Parameters<typeof mockFetch>[0];

describe("jobs: cancellation", () => {
  it("only offers Cancel where the backend can honour it", () => {
    expect(canCancel({ status: "queued", kind: "clustering" })).toBe(true);
    expect(canCancel({ status: "running", kind: "training" })).toBe(true);
    expect(canCancel({ status: "running", kind: "preprocessing" })).toBe(true);
    expect(canCancel({ status: "running", kind: "clustering" })).toBe(false);
    expect(canCancel({ status: "cancelling", kind: "training" })).toBe(false);
    expect(canCancel({ status: "completed", kind: "training" })).toBe(false);
  });

  it("cancels a running preprocessing job from the jobs page and explains uninterruptible ones", async () => {
    const calls = mockFetch([
      { match: "/api/jobs?", body: page([job({ id: 4, kind: "preprocessing", status: "running", progress: 0.4 }), job({ id: 5, kind: "clustering", status: "running", progress: 0 })]) },
      { match: "/api/jobs/4/cancel", method: "POST", body: job({ id: 4, kind: "preprocessing", status: "cancelling" }) },
    ]);
    const user = userEvent.setup();
    renderAt(<Jobs />);
    const cancelButtons = await screen.findAllByRole("button", { name: "Cancel" });
    expect(cancelButtons).toHaveLength(1);                                  // not offered for the running clustering job
    expect(screen.getByText("not interruptible")).toBeInTheDocument();
    await user.click(cancelButtons[0]);
    await waitFor(() => expect(calls.some((c) => c.method === "POST" && c.url === "/api/jobs/4/cancel")).toBe(true));
  });
});

describe("models", () => {
  it("renames a model", async () => {
    const calls = mockFetch(baseRoutes([{ match: "/api/models/3", method: "PATCH", body: model({ name: "disk-v2" }) }]));
    const user = userEvent.setup();
    renderAt(<Pipeline />);
    await user.click(await screen.findByRole("button", { name: "Rename" }));
    const box = screen.getByLabelText("New model name");
    await user.clear(box); await user.type(box, "disk-v2");
    await user.click(screen.getByRole("button", { name: "Save" }));
    await waitFor(() => expect(JSON.parse(calls.find((c) => c.method === "PATCH")!.body!)).toEqual({ name: "disk-v2" }));
  });

  it("deletes a model only after confirmation and shows the server's refusal", async () => {
    const calls = mockFetch(baseRoutes([{ match: "/api/models/3", method: "DELETE", status: 409, body: { detail: "1 feature extraction(s) were computed with this model; delete them first" } }]));
    const user = userEvent.setup();
    const confirm = vi.spyOn(window, "confirm").mockReturnValueOnce(false).mockReturnValueOnce(true);
    renderAt(<Pipeline />);
    const del = (await screen.findAllByRole("button", { name: "Delete" }))[0];
    await user.click(del);
    expect(calls.some((c) => c.method === "DELETE")).toBe(false);          // declined: nothing sent
    await user.click(del);
    expect(await screen.findByText(/delete them first/)).toBeInTheDocument();
    expect(confirm).toHaveBeenCalledTimes(2);
  });
});

describe("features", () => {
  it("shows a feature summary with warnings and offers CSV download", async () => {
    mockFetch(baseRoutes([{ match: "/api/features/11", body: { n_images: 24, latent_dim: 64, preview: [], warnings: ["3 of 64 latent dimensions are constant; the model may have collapsed (dead units)."],
      stats: { mean: 0.1, std: 0.5, min: -1, max: 1, per_dim_std_min: 0, n_constant_dims: 3 } } }]));
    const user = userEvent.setup();
    renderAt(<Pipeline />);
    expect(await screen.findByRole("link", { name: "CSV" })).toHaveAttribute("href", "/api/features/11/csv");
    await user.click(screen.getByRole("button", { name: "Summary" }));
    expect(await screen.findByRole("alert")).toHaveTextContent(/dead units/);
  });

  it("deletes a feature extraction, but not while analyses depend on it", async () => {
    const calls = mockFetch(baseRoutes([{ match: "/api/features/5", method: "DELETE", status: 204, body: null }], [feat(), feat({ id: 6, job_id: 12, n_clustering_runs: 2 })]));
    vi.spyOn(window, "confirm").mockReturnValue(true);
    const user = userEvent.setup();
    renderAt(<Pipeline />);
    const row = async (id: string) => within((await screen.findByText(id)).closest("tr")!);
    expect((await row("#6")).getByRole("button", { name: "Delete" })).toBeDisabled();   // 2 clustering runs depend on #6
    await user.click((await row("#5")).getByRole("button", { name: "Delete" }));
    await waitFor(() => expect(calls.some((c) => c.method === "DELETE" && c.url === "/api/features/5")).toBe(true));
  });

  it("sends the optional clustering parameters only when filled in", async () => {
    const calls = mockFetch(baseRoutes([{ match: "/api/clustering/run", method: "POST", body: job({ id: 20, status: "queued", kind: "clustering" }) },
      { match: "/api/jobs/20", body: job({ id: 20, status: "queued", kind: "clustering" }) }]));
    const user = userEvent.setup();
    renderAt(<Pipeline />);
    await user.selectOptions(await screen.findByLabelText("Feature extraction"), "5");
    await user.type(screen.getByLabelText("Min cluster size"), "8");
    await user.selectOptions(screen.getByLabelText("Cluster selection"), "leaf");
    await user.click(screen.getByRole("button", { name: "Run clustering" }));
    await waitFor(() => expect(calls.some((c) => c.url === "/api/clustering/run")).toBe(true));
    const body = JSON.parse(calls.find((c) => c.url === "/api/clustering/run")!.body!);
    expect(body).toMatchObject({ feature_extraction_id: 5, min_cluster_size: 8, selection_method: "leaf" });
    expect(body).not.toHaveProperty("min_samples");
    expect(body).not.toHaveProperty("umap_n_neighbors");
  });

  it("trains with a 20% validation split unless the researcher changes it", async () => {
    const calls = mockFetch(baseRoutes([{ match: "/api/training/start", method: "POST", body: job({ id: 30, status: "queued", kind: "training" }) },
      { match: "/api/jobs/30", body: job({ id: 30, status: "queued", kind: "training" }) }]));
    const user = userEvent.setup();
    renderAt(<Pipeline />);
    await user.selectOptions((await screen.findAllByLabelText("Preprocessing run"))[0], "1");
    await user.type(screen.getByLabelText("Model name"), "split-test");
    expect(screen.getByLabelText(/Validation fraction/)).toHaveValue("0.2");
    await user.click(screen.getByRole("button", { name: "Start training" }));
    await waitFor(() => expect(calls.some((c) => c.url === "/api/training/start")).toBe(true));
    expect(JSON.parse(calls.find((c) => c.url === "/api/training/start")!.body!)).toMatchObject({ preprocessing_run_id: 1, model_name: "split-test", val_fraction: 0.2 });
  });

  it("starts the training and clustering forms from the researcher's saved defaults", async () => {
    const saved = { viewer: { scaling: "percentile", colormap: "inferno" }, preprocessing: { preset: "legacy", target_size: 128, fits_plane: 0 },
      training: { epochs: 25, batch_size: 16, learning_rate: 0.001, weight_decay: 0.0001, latent_dim: 64, validation_fraction: 0.1, device: "cpu" },
      clustering: { umap_components: 3, space: "latent", seed: 7, selection: "leaf", stability_check: true } };
    mockFetch(baseRoutes([{ match: "/api/settings", body: { preferences: saved, customized: true, updated_at: "2026-11-01T00:00:00Z" } }]));
    renderAt(<Pipeline />);
    await waitFor(() => expect(screen.getByLabelText("Epochs")).toHaveValue("25"));
    expect(screen.getByLabelText("Batch size")).toHaveValue("16");
    expect(screen.getByLabelText(/Validation fraction/)).toHaveValue("0.1");
    expect(screen.getByLabelText("Device")).toHaveValue("cpu");
    expect(screen.getByLabelText("UMAP dimensions")).toHaveValue("3");
    expect(screen.getByLabelText("Seed")).toHaveValue("7");
    expect(screen.getByLabelText(/Also run seed-stability check/)).toBeChecked();
  });
});

describe("clustering needs enough images", () => {
  it("explains the minimum and blocks Run clustering when the extraction has too few images", async () => {
    const calls = mockFetch(baseRoutes([], [feat({ id: 7, n_images: 9 })]));
    const user = userEvent.setup();
    renderAt(<Pipeline />);
    await user.selectOptions(await screen.findByLabelText("Feature extraction"), "7");
    expect(await screen.findByText(/has 9 images, and clustering needs at least 10/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Run clustering" })).toBeDisabled();
    expect(calls.some((c) => c.url === "/api/clustering/run")).toBe(false);
  });

  it("allows clustering from 10 images", async () => {
    mockFetch(baseRoutes([], [feat({ id: 8, n_images: 10 })]));
    const user = userEvent.setup();
    renderAt(<Pipeline />);
    await user.selectOptions(await screen.findByLabelText("Feature extraction"), "8");
    expect(screen.getByRole("button", { name: "Run clustering" })).toBeEnabled();
    expect(screen.queryByText(/clustering needs at least 10/)).toBeNull();
  });
});
