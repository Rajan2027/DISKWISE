import { afterEach, describe, expect, it, vi } from "vitest";
import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { Route, Routes } from "react-router-dom";
import ImageViewer from "../pages/ImageViewer";
import { mockFetch, renderAt } from "./helpers";

vi.mock("../components/Plot", () => ({ default: () => <div data-testid="plot" /> }));
afterEach(() => vi.restoreAllMocks());

const image = { id: 1, dataset_id: 1, original_filename: "disk.fits", sha256: "x", size_bytes: 20000, height: 64, width: 64, original_shape: [64, 64],
  layer_used: 0, meta: { bunit: "Jy/beam", pixel_scale_arcsec: 0.01 }, warnings: [], uploaded_at: "2026-11-01T00:00:00Z" };
const stats = { image_id: 1, statistics: { shape: [64, 64], finite_fraction: 0.98, min: -0.001, max: 0.02, mean: 0.003, median: 0.002, std: 0.004, mad: 0.0015, p01: -0.0005, p99: 0.015 },
  metadata: { bunit: "Jy/beam" }, warnings: [] };
const quality = (sat: number | null) => ({ image_id: 1, warnings: [], diagnostics: { shape: [64, 64], masked_pixels: sat === null ? 82 : 120, masked_fraction: sat === null ? 0.02 : 0.03, saturation_threshold: sat,
  noise: { median: 0.002, mad: 0.0015, noise_sigma: 0.0022, valid_pixels: 4000 }, background: { background: 0.0011, method: "global_median", valid_pixels: 4000 } } });
const header = (celestial: boolean) => ({ image_id: 1, wcs: celestial ? { available: true, axes: ["lon", "lat"], ctype: ["RA---SIN", "DEC--SIN"], cunit: ["deg", "deg"], pixel_shape: [64, 64] } : { available: false },
  header: [{ key: "SIMPLE", value: "True", comment: "conforms to FITS standard" }, { key: "BUNIT", value: "Jy/beam", comment: "brightness unit" }, { key: "CDELT2", value: "2.7777778e-06", comment: "" }] });

const histogram = { image_id: 1, edges: [0, 0.25, 0.5, 0.75, 1], counts: [10, 20, 30, 40], n_finite: 100, n_below_range: 1, n_above_range: 2, range: [0, 1], min: -0.1, max: 1.2,
  limits: { zscale: [0.1, 0.9], percentile: [0, 1], minmax: [-0.1, 1.2], asinh: [0, 1.1] }, unit: "Jy/beam" };
const routes = (extra: object[] = []) => [
  ...extra,                                            // the first matching route wins, so specific routes come before "/api/images/1"
  { match: "/api/images/1/histogram", body: histogram },
  { match: "/api/images/1/statistics", body: stats },
  { match: "/api/images/1/quality", body: quality(null) },
  { match: "/api/images/1/header", body: header(true) },
  { match: "/api/images/1", body: image },
] as Parameters<typeof mockFetch>[0];
const open = () => renderAt(<Routes><Route path="/images/:id" element={<ImageViewer />} /></Routes>, "/images/1");

describe("image inspector", () => {
  it("opens on an overview with metadata and a download link", async () => {
    mockFetch(routes());
    open();
    expect(await screen.findByRole("heading", { name: "disk.fits" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Download original FITS" })).toHaveAttribute("href", "/api/images/1/download");
    expect(screen.getByText("Jy/beam")).toBeInTheDocument();
  });

  it("switches tabs with the arrow keys", async () => {
    mockFetch(routes());
    open();
    const overview = await screen.findByRole("tab", { name: "Overview" });
    overview.focus();
    await userEvent.keyboard("{ArrowRight}");
    expect(screen.getByRole("tab", { name: "Pixel" })).toHaveAttribute("aria-selected", "true");
    expect(overview).toHaveAttribute("aria-selected", "false");
  });

  it("reads a pixel from typed coordinates and shows value, unit and sky position", async () => {
    const calls = mockFetch(routes([{ match: "/api/images/1/pixel", body: { image_id: 1, x: 40, y: 20, value: 0.0123456, unit: "Jy/beam", world: { ra_deg: 245.000001, dec_deg: -24.000002 } } }]));
    open();
    await userEvent.click(await screen.findByRole("tab", { name: "Pixel" }));
    await userEvent.type(screen.getByLabelText("Column (x)"), "40");
    await userEvent.type(screen.getByLabelText("Row (y)"), "20");
    await userEvent.click(screen.getByRole("button", { name: "Read pixel" }));
    const readout = await screen.findByLabelText("Pixel readout");
    expect(within(readout).getByText(/0\.0123456 Jy\/beam/)).toBeInTheDocument();
    expect(within(readout).getByText("245.000001°")).toBeInTheDocument();
    expect(calls.some((c) => c.url.includes("/api/images/1/pixel?x=40&y=20"))).toBe(true);
  });

  it("rejects coordinates outside the image without calling the server", async () => {
    const calls = mockFetch(routes());
    open();
    await userEvent.click(await screen.findByRole("tab", { name: "Pixel" }));
    await userEvent.type(screen.getByLabelText("Column (x)"), "64");
    await userEvent.type(screen.getByLabelText("Row (y)"), "5");
    await userEvent.click(screen.getByRole("button", { name: "Read pixel" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("column 0–63, row 0–63");
    expect(calls.some((c) => c.url.includes("/pixel"))).toBe(false);
  });

  it("maps a click on the image to a 0-based pixel with the origin at the lower left", async () => {
    const calls = mockFetch(routes([{ match: "/api/images/1/pixel", body: { image_id: 1, x: 16, y: 16, value: 0.001, unit: "Jy/beam", world: null } }]));
    open();
    const picture = await screen.findByRole("img", { name: /Click to read a pixel/ });
    picture.getBoundingClientRect = () => ({ left: 0, top: 0, width: 100, height: 100, right: 100, bottom: 100, x: 0, y: 0, toJSON: () => ({}) });
    fireEvent.click(picture, { clientX: 25, clientY: 75 });                 // 25% across, 75% down  ->  x = 16, y = 16 from the bottom
    expect(await screen.findByLabelText("Pixel readout")).toBeInTheDocument();
    expect(calls.some((c) => c.url.includes("/api/images/1/pixel?x=16&y=16"))).toBe(true);
    expect(screen.getByText(/no celestial coordinate system/i)).toBeInTheDocument();     // world is null for this file
  });

  it("shows summary statistics with the unit and the finite-pixel share", async () => {
    mockFetch(routes());
    open();
    await userEvent.click(await screen.findByRole("tab", { name: "Statistics" }));
    expect(await screen.findByText("Std deviation")).toBeInTheDocument();
    expect(screen.getByText("98.00%")).toBeInTheDocument();
    expect(screen.getByText(/Values are in/)).toBeInTheDocument();
  });

  it("applies a saturation level to the quality check and rejects text", async () => {
    const calls = mockFetch(routes([{ match: "/api/images/1/quality?saturation=0.5", body: quality(0.5) }]));
    open();
    await userEvent.click(await screen.findByRole("tab", { name: "Quality" }));
    expect(await screen.findByText("82 (2.00%)")).toBeInTheDocument();
    await userEvent.type(screen.getByLabelText(/Saturation level/), "abc");
    await userEvent.click(screen.getByRole("button", { name: "Apply" }));
    expect(await screen.findByRole("alert")).toHaveTextContent(/Enter a number/);
    await userEvent.clear(screen.getByLabelText(/Saturation level/));
    await userEvent.type(screen.getByLabelText(/Saturation level/), "0.5");
    await userEvent.click(screen.getByRole("button", { name: "Apply" }));
    expect(await screen.findByText("120 (3.00%)")).toBeInTheDocument();
    expect(calls.some((c) => c.url.includes("/quality?saturation=0.5"))).toBe(true);
  });

  it("lists header cards, filters them, and reports the coordinate system", async () => {
    mockFetch(routes());
    open();
    await userEvent.click(await screen.findByRole("tab", { name: "FITS header" }));
    expect(await screen.findByText("RA---SIN, DEC--SIN")).toBeInTheDocument();
    await userEvent.type(screen.getByLabelText("Filter cards"), "cdelt");
    expect(screen.getByText("CDELT2")).toBeInTheDocument();
    expect(screen.queryByText("BUNIT")).toBeNull();
    expect(screen.getByText("1 of 3 cards. The original file is never modified.")).toBeInTheDocument();
  });

  it("says when the header has no celestial coordinates", async () => {
    mockFetch(routes([{ match: "/api/images/1/header", body: header(false) }]));
    open();
    await userEvent.click(await screen.findByRole("tab", { name: "FITS header" }));
    expect(await screen.findByText(/No celestial coordinate system in this header/)).toBeInTheDocument();
  });

  it("opens with the researcher's saved scaling and colormap", async () => {
    const saved = { viewer: { scaling: "asinh", colormap: "viridis" }, preprocessing: { preset: "legacy", target_size: 128, fits_plane: 0 },
      training: { epochs: 80, batch_size: 32, learning_rate: 0.0003, weight_decay: 0.0001, latent_dim: 128, validation_fraction: 0.2, device: "auto" },
      clustering: { umap_components: 2, space: "umap", seed: 42, selection: "eom", stability_check: false } };
    mockFetch(routes([{ match: "/api/settings", body: { preferences: saved, customized: true, updated_at: "2026-11-01T00:00:00Z" } }]));
    open();
    await screen.findByRole("heading", { name: "disk.fits" });
    await waitFor(() => expect(screen.getByLabelText(/Scaling/)).toHaveValue("asinh"));
    expect(screen.getByLabelText(/Colormap/)).toHaveValue("viridis");
  });
});
