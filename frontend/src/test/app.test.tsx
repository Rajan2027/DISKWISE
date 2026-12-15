import { describe, expect, it, vi } from "vitest";
import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import App from "../App";
import { AuthProvider } from "../auth/AuthContext";
import Dashboard from "../pages/Dashboard";
import Datasets from "../pages/Datasets";
import DatasetDetail from "../pages/DatasetDetail";
import ImageViewer from "../pages/ImageViewer";
import Profile from "../pages/Profile";
import { Route, Routes } from "react-router-dom";
import { api } from "../services/api";
import { dataset, job, mockFetch, page, renderAt } from "./helpers";

vi.mock("../components/Plot", () => ({ default: () => <div data-testid="plot" /> }));

describe("immersive explorer routing", () => {
  it("opens the public immersive explorer without requiring sign-in", async () => {
    mockFetch([{ match: "/api/auth/refresh", method: "POST", status: 401, body: { detail: "No session" } }]);
    renderAt(<AuthProvider><App /></AuthProvider>, "/immersive");
    expect(await screen.findByRole("heading", { name: /Protoplanetary Disk Explorer/i })).toBeInTheDocument();
    expect(screen.getByText(/procedural illustration, not an ALMA observation/i)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /Open research workspace/i })).toHaveAttribute("href", "/login");
  });
});

describe("navigation", () => {
  it("renders the shell and navigates between pages", async () => {
    mockFetch([{ match: "/api/auth/refresh", method: "POST", body: { id: 1, email: "r@example.org", role: "researcher" } }, { match: "/api/datasets", body: page([]) }, { match: "/api/jobs", body: page([]) }, { match: "/api/models", body: page([]) }, { match: "/api/clustering", body: [] }, { match: "/api/preprocessing-runs", body: [] }, { match: "/api/features", body: [] }]);
    renderAt(<AuthProvider><App /></AuthProvider>);
    expect(await screen.findByRole("heading", { name: "Overview" })).toBeInTheDocument();
    const nav = screen.getByRole("navigation", { name: "Main" });
    await userEvent.click(within(nav).getByText("Datasets"));
    expect(await screen.findByRole("heading", { name: "Datasets" })).toBeInTheDocument();
    await userEvent.click(within(nav).getByText("Analysis history"));
    expect(await screen.findByRole("heading", { name: "Analysis history" })).toBeInTheDocument();
    expect(screen.getByText(/not planet detections/i)).toBeInTheDocument();
  });
  it("shows a not-found page", async () => {
    mockFetch([{ match: "/api/auth/refresh", method: "POST", body: { id: 1, email: "r@example.org", role: "researcher" } }]);
    renderAt(<AuthProvider><App /></AuthProvider>, "/nope");
    expect(await screen.findByText("Page not found.")).toBeInTheDocument();
  });
});

describe("dashboard", () => {
  it("shows backend numbers and empty states", async () => {
    mockFetch([
      { match: "/api/datasets", body: page([dataset({ n_images: 4 }), dataset({ id: 2, name: "b", n_images: 6 })]) },
      { match: "status=completed", body: { ...page([]), total: 7 } }, { match: "status=running", body: page([]) }, { match: "status=failed", body: { ...page([]), total: 2 } },
      { match: /\/api\/jobs\?limit=6$/, body: page([]) },
      { match: "/api/models", body: page([]) }, { match: "/api/clustering", body: [] }, { match: "/api/preprocessing-runs", body: [] }, { match: "/api/features", body: [] },
    ]);
    renderAt(<Dashboard />);
    expect(await screen.findByText("FITS images")).toBeInTheDocument();
    expect(screen.getByText("10")).toBeInTheDocument();        // 4 + 6 summed from the API
    expect(screen.getByText("7")).toBeInTheDocument();
    expect(screen.getByText("No jobs yet")).toBeInTheDocument();
  });
  it("derives each dataset's next step from what exists for it", async () => {
    mockFetch([
      { match: "/api/datasets", body: page([dataset({ id: 1, name: "a", n_images: 4 }), dataset({ id: 2, name: "b", n_images: 0 })]) },
      { match: "status=", body: { ...page([]), total: 0 } }, { match: /\/api\/jobs\?limit=6$/, body: page([]) },
      { match: "/api/models", body: page([]) }, { match: "/api/clustering", body: [] },
      { match: "/api/preprocessing-runs", body: [{ id: 1, job_id: 1, dataset_id: 1, n_images: 4, config: {}, n_warnings: 0, created_at: "2026-11-01T00:00:00Z" }] },
      { match: "/api/features", body: [] },
    ]);
    renderAt(<Dashboard />);
    expect(await screen.findByRole("link", { name: "Extract features" })).toHaveAttribute("href", "/pipeline");   // preprocessed, nothing extracted
    expect(screen.getByRole("link", { name: "Upload FITS files" })).toHaveAttribute("href", "/datasets/2");        // empty dataset
  });
  it("shows an error when the API fails", async () => {
    mockFetch([{ match: "/api/", status: 500, body: { detail: "boom" } }]);
    renderAt(<Dashboard />);
    expect(await screen.findByRole("alert")).toHaveTextContent("boom");
  });
});

describe("datasets", () => {
  it("creates a dataset with the chosen source and surfaces API errors", async () => {
    const calls = mockFetch([
      { match: "/api/datasets", body: page([dataset()]) },
      { match: "/api/datasets", method: "POST", status: 409, body: { detail: "A dataset with this name already exists" } },
    ]);
    renderAt(<Datasets />);
    expect(await screen.findByRole("link", { name: "synth" })).toBeInTheDocument();
    await userEvent.type(screen.getByLabelText(/^Name/), "obs1");
    await userEvent.selectOptions(screen.getByLabelText(/^Source/), "observed");
    await userEvent.click(screen.getByRole("button", { name: "Create dataset" }));
    expect(await screen.findByText("A dataset with this name already exists")).toBeInTheDocument();
    const post = calls.find((c) => c.method === "POST")!;
    expect(JSON.parse(post.body!)).toMatchObject({ name: "obs1", source: "observed" });
  });
  it("shows an empty state", async () => {
    mockFetch([{ match: "/api/datasets", body: page([]) }]);
    renderAt(<Datasets />);
    expect(await screen.findByText("No datasets yet")).toBeInTheDocument();
  });
});

describe("dataset detail / upload", () => {
  const img = { id: 5, dataset_id: 1, original_filename: "a.fits", sha256: "x", size_bytes: 2048, height: 64, width: 64, original_shape: [64, 64], layer_used: null, meta: {}, warnings: ["w1"], uploaded_at: "" };
  const routes = () => [{ match: "/api/datasets/1/images", body: page([img]) }, { match: "/api/datasets/1", body: dataset() }];
  it("warns that synthetic data is not real and lists images", async () => {
    mockFetch(routes());
    renderAt(<Routes><Route path="/datasets/:id" element={<DatasetDetail />} /></Routes>, "/datasets/1");
    expect(await screen.findByText(/Synthetic data: results do not describe real observations/)).toBeInTheDocument();
    expect(await screen.findByRole("link", { name: "a.fits" })).toBeInTheDocument();
  });
  it("shows per-file upload outcomes including duplicates and rejections", async () => {
    mockFetch(routes());
    vi.spyOn(api, "upload").mockResolvedValue([
      { filename: "a.fits", status: "stored", image_id: 1, detail: null },
      { filename: "b.fits", status: "duplicate", image_id: 1, detail: "Identical content already stored" },
      { filename: "c.fits", status: "rejected", image_id: null, detail: "Not a readable FITS file" }]);
    const { container } = renderAt(<Routes><Route path="/datasets/:id" element={<DatasetDetail />} /></Routes>, "/datasets/1");
    await screen.findByRole("link", { name: "a.fits" });
    await userEvent.upload(container.querySelector('input[type="file"]')!, [new File(["x"], "a.fits"), new File(["y"], "b.fits"), new File(["z"], "c.fits")]);
    expect(await screen.findByText(/Identical content already stored/)).toBeInTheDocument();
    expect(screen.getByText(/Not a readable FITS file/)).toBeInTheDocument();
  });
  it("shows an upload failure message", async () => {
    mockFetch(routes());
    vi.spyOn(api, "upload").mockRejectedValue(new Error("Network error: is the backend running?"));
    const { container } = renderAt(<Routes><Route path="/datasets/:id" element={<DatasetDetail />} /></Routes>, "/datasets/1");
    await screen.findByRole("link", { name: "a.fits" });
    await userEvent.upload(container.querySelector('input[type="file"]')!, new File(["x"], "a.fits"));
    expect(await screen.findByRole("alert")).toHaveTextContent("Network error");
  });
});

describe("image viewer", () => {
  const rec = { id: 9, dataset_id: 1, original_filename: "d.fits", sha256: "", size_bytes: 1000, height: 600, width: 600, original_shape: [4, 1, 1, 600, 600], layer_used: 0,
    meta: { bunit: "Jy/beam", wavelength_um: null }, warnings: ["Missing metadata: wavelength_um."], uploaded_at: "" };
  it("changes the preview URL with scaling and colormap, and flags missing metadata", async () => {
    mockFetch([{ match: "/api/images/9", body: rec }]);
    renderAt(<Routes><Route path="/images/:id" element={<ImageViewer />} /></Routes>, "/images/9");
    const img = await screen.findByRole("img");
    expect(img.getAttribute("src")).toContain("scaling=percentile");
    await userEvent.selectOptions(screen.getByLabelText(/Scaling/), "asinh");
    await userEvent.selectOptions(screen.getByLabelText(/Colormap/), "viridis");
    expect(screen.getByRole("img").getAttribute("src")).toMatch(/scaling=asinh&cmap=viridis/);
    expect(screen.getByText("not in header")).toBeInTheDocument();
    expect(screen.getByText(/Missing metadata: wavelength_um/)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /Download original FITS/ })).toHaveAttribute("href", "/api/images/9/download");
  });
  it("shows an error for a missing image", async () => {
    mockFetch([{ match: "/api/images/9", status: 404, body: { detail: "Image not found" } }]);
    renderAt(<Routes><Route path="/images/:id" element={<ImageViewer />} /></Routes>, "/images/9");
    expect(await screen.findByRole("alert")).toHaveTextContent("Image not found");
  });
});

describe("profile form validation", () => {
  it("rejects inclination without position angle before calling the API", async () => {
    const calls = mockFetch([{ match: "/morphology", status: 200, body: { image_id: 3, radius_unit: "pixel", intensity_unit: "unknown", pixel_sum: 1, peak: 1, pixel_sum_note: "n", center_yx: [1, 1], radial_profile: { r: [1], intensity: [1] }, bright_region_count: 0, candidates: { ring_candidates_r: [], gap_candidates: [], note: "n" }, parameters: {}, warnings: [] } }]);
    renderAt(<Routes><Route path="/images/:id/profile" element={<Profile />} /></Routes>, "/images/3/profile");
    await screen.findByText("Azimuthally averaged profile");
    const before = calls.length;
    await userEvent.type(screen.getByLabelText(/Inclination/), "40");
    await userEvent.click(screen.getByRole("button", { name: "Apply" }));
    expect(await screen.findByRole("alert")).toHaveTextContent(/together/);
    expect(calls.length).toBe(before);
  });
});

describe("job status badge", () => {
  it("is exercised through the history page filters", async () => {
    mockFetch([{ match: "/api/jobs", body: page([job({ id: 4, kind: "training", status: "failed", error: "CUDA out of memory" })]) }]);
    const { default: Jobs } = await import("../pages/Jobs");
    renderAt(<Jobs />);
    expect(within(await screen.findByRole("table")).getByText("failed")).toBeInTheDocument();   // scoped: the status filter also has a "failed" option
    await userEvent.click(screen.getByRole("button", { name: "Details" }));
    await waitFor(() => expect(screen.getByText("CUDA out of memory")).toBeInTheDocument());
  });
});
