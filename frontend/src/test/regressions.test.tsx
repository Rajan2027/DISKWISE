import { describe, expect, it, vi } from "vitest";
import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import Inference from "../pages/Inference";
import Jobs from "../pages/Jobs";
import Datasets from "../pages/Datasets";
import DatasetDetail from "../pages/DatasetDetail";
import ErrorBoundary from "../components/ErrorBoundary";
import { Route, Routes } from "react-router-dom";
import { dataset, job, mockFetch, page, renderAt } from "./helpers";

describe("regressions from the audit", () => {
  it("inference results render when morphology fractions are null (previously crashed the whole app)", async () => {
    mockFetch([
      { match: "/api/jobs?", body: page([job({ id: 7, result: { n_clusters: 2 }, finished_at: "2026-11-01T00:00:00Z" })]) },
      { match: "/api/inference/predict", method: "POST", body: {
        clustering_job_id: 7, model_version_id: 1, n_files: 1, prediction_method: "m", scientific_caution: "c",
        results: [{ filename: "flat.fits", cluster: 0, cluster_label: "Cluster 0", membership_strength: 0.9, umap: [0, 0],
          morphology: { central_flux: 0, ring_fraction: null, outer_fraction: null, n_bright_regions: 0 }, morphology_units_note: "n",
          radial_profile: { radius_pixel: [], intensity: [] }, ring_gap_candidates: { ring_candidates_r: [], gap_candidates: [], note: "" }, warnings: [] }] } },
    ]);
    const user = userEvent.setup();
    renderAt(<Inference />);
    await screen.findByText(/Job #7/);
    await user.selectOptions(screen.getByLabelText(/Clustering run/i), "7");
    await user.upload(document.querySelector("input[type=file]") as HTMLInputElement, new File(["x"], "flat.fits"));
    await user.click(screen.getByRole("button", { name: /Run inference/i }));
    expect(await screen.findByText(/Inference results/)).toBeInTheDocument();
    expect(within(screen.getByRole("table")).getAllByText("—").length).toBeGreaterThan(0);   // null fractions render as an em dash, not "undefined" or a crash
  });

  it("an error boundary contains a crashing page instead of blanking the app", () => {
    const spy = vi.spyOn(console, "error").mockImplementation(() => {});
    const Boom = () => { throw new Error("kaboom"); };
    renderAt(<ErrorBoundary><Boom /></ErrorBoundary>);
    expect(screen.getByRole("alert")).toHaveTextContent("kaboom");
    spy.mockRestore();
  });

  it("jobs page refreshes an expired session instead of failing", async () => {
    let jobCalls = 0;
    vi.stubGlobal("fetch", vi.fn(async (url: string, init?: RequestInit) => {
      if (url.startsWith("/api/auth/refresh")) return { ok: true, status: 200, statusText: "ok", json: async () => ({ id: 1, email: "a@b.c", role: "researcher" }) } as Response;
      if (url.startsWith("/api/jobs")) {
        jobCalls += 1;
        return jobCalls === 1
          ? ({ ok: false, status: 401, statusText: "", json: async () => ({ detail: "expired" }) } as Response)
          : ({ ok: true, status: 200, statusText: "ok", json: async () => page([job({ id: 5, kind: "sensitivity" })]) } as Response);
      }
      throw new Error(`Unmocked ${init?.method ?? "GET"} ${url}`);
    }));
    renderAt(<Jobs />);
    expect(await screen.findByText("#5")).toBeInTheDocument();
    expect(screen.queryByRole("alert")).toBeNull();
  });

  it("datasets list is paginated", async () => {
    const calls = mockFetch([{ match: "/api/datasets?", body: (u: string) => ({ ...page([dataset()]), total: 120, offset: u.includes("offset=50") ? 50 : 0 }) }]);
    const user = userEvent.setup();
    renderAt(<Datasets />);
    await screen.findByText(/Showing 1–1 of 120/);
    await user.click(screen.getByRole("button", { name: "Next" }));
    await waitFor(() => expect(calls.some((c) => c.url.includes("offset=50"))).toBe(true));
  });

  it("preprocessing sends the chosen size and FITS plane", async () => {
    const calls = mockFetch([
      { match: "/api/datasets/1/images", body: page([]) },
      { match: "/api/datasets/1", body: dataset() },
      { match: "/api/preprocessing/run", method: "POST", body: job({ id: 9, kind: "preprocessing" }) },
    ]);
    const user = userEvent.setup();
    renderAt(<Routes><Route path="/datasets/:id" element={<DatasetDetail />} /></Routes>, "/datasets/1");
    await user.selectOptions(await screen.findByLabelText("Target size"), "192");
    await user.clear(screen.getByLabelText("FITS plane")); await user.type(screen.getByLabelText("FITS plane"), "2");
    await user.click(screen.getByRole("button", { name: /Run preprocessing/ }));
    await waitFor(() => expect(JSON.parse(calls.find((c) => c.url === "/api/preprocessing/run")!.body!)).toMatchObject({ target_size: 192, layer: 2 }));
  });
});
