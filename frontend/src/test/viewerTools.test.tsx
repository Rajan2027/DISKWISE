import { afterEach, describe, expect, it, vi } from "vitest";
import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { Route, Routes } from "react-router-dom";
import ImageViewer from "../pages/ImageViewer";
import { mockFetch, renderAt } from "./helpers";

vi.mock("../components/Plot", () => ({ default: () => <div data-testid="plot" /> }));
afterEach(() => vi.restoreAllMocks());

const image = { id: 1, dataset_id: 1, original_filename: "disk.fits", sha256: "x", size_bytes: 20000, height: 64, width: 64, original_shape: [64, 64],
  layer_used: 0, meta: { bunit: "Jy/beam" }, warnings: [], uploaded_at: "2026-11-01T00:00:00Z" };
const histogram = { image_id: 1, edges: [0, 0.25, 0.5, 0.75, 1], counts: [10, 20, 30, 40], n_finite: 100, n_below_range: 1, n_above_range: 2, range: [0, 1], min: -0.1, max: 1.2,
  limits: { zscale: [0.1, 0.9], percentile: [0, 1], minmax: [-0.1, 1.2], asinh: [0, 1.1] }, unit: "Jy/beam" };
const clipped = { sigma: 3, maxiters: 5, mean: 0.0021, median: 0.002, std: 0.0011, n_kept: 3900, n_clipped: 196 };
const stats = { image_id: 1, statistics: { shape: [64, 64], finite_fraction: 1, min: 0, max: 1, mean: 0.5, median: 0.5, std: 0.3, mad: 0.2, p01: 0.01, p99: 0.99, sigma_clipped: clipped }, metadata: { bunit: "Jy/beam" }, warnings: [] };
const region = (b: { x0: number; y0: number; x1: number; y1: number }) => ({ image_id: 1, box: b, unit: "Jy/beam", pixel_scale_arcsec: 0.01,
  statistics: { n_pixels: (b.x1 - b.x0) * (b.y1 - b.y0), n_finite: 99, min: 0.1, max: 0.9, mean: 0.5, median: 0.45, std: 0.2, sum: 49.5, sigma_clipped: clipped } });
const pixel = (x: number, y: number, withWindow = true) => ({ image_id: 1, x, y, value: 0.0123, unit: "Jy/beam", world: { ra_deg: 245.1, dec_deg: -24.2 },
  ...(withWindow ? { neighbourhood: { half_width: 1, x_range: [x - 1, x + 1], y_range: [y - 1, y + 1], n_finite: 8,
    values: [[1, 2, 3], [4, 5, null], [7, 8, 9]], statistics: { mean: 4.875, std: 2.6, min: 1, max: 9 } } } : {}) });
const routes = (extra: object[] = []) => [
  ...extra,
  { match: "/api/images/1/histogram", body: histogram }, { match: "/api/images/1/statistics", body: stats },
  { match: "/api/images/1/pixel", body: (u: string) => { const m = /x=(\d+)&y=(\d+)/.exec(u)!; return pixel(Number(m[1]), Number(m[2])); } },
  { match: "/api/images/1/region", body: (u: string) => { const q = new URL(u, "http://x").searchParams; return region({ x0: +q.get("x0")!, y0: +q.get("y0")!, x1: +q.get("x1")!, y1: +q.get("y1")! }); } },
  { match: "/api/images/1", body: image },
] as Parameters<typeof mockFetch>[0];
const open = () => renderAt(<Routes><Route path="/images/:id" element={<ImageViewer />} /></Routes>, "/images/1");
const picture = async (name = /Click to read a pixel/) => {
  const el = await screen.findByRole("img", { name });
  el.getBoundingClientRect = () => ({ left: 0, top: 0, width: 100, height: 100, right: 100, bottom: 100, x: 0, y: 0, toJSON: () => ({}) });
  return el;
};
const src = () => screen.getByRole("img", { name: /disk\.fits/ }).getAttribute("src")!;

describe("display: stretch and colormap", () => {
  it("starts with the scaling's own stretch and sends the chosen stretch to the preview", async () => {
    mockFetch(routes()); open(); await picture();
    expect(src()).not.toContain("stretch=");
    await userEvent.selectOptions(screen.getByLabelText("Stretch"), "log");
    expect(src()).toContain("stretch=log");
    await userEvent.selectOptions(screen.getByLabelText("Stretch"), "");
    expect(src()).not.toContain("stretch=");
  });
  it("offers all four stretches", async () => {
    mockFetch(routes()); open(); await picture();
    expect(within(screen.getByLabelText("Stretch")).getAllByRole("option").map((o) => o.textContent)).toEqual(["Scaling default", "Linear", "Logarithmic", "Square root", "Arcsinh"]);
  });
  it("offers fifteen colormaps and applies a new one", async () => {
    mockFetch(routes()); open(); await picture();
    const opts = within(screen.getByLabelText("Colormap")).getAllByRole("option").map((o) => o.textContent);
    expect(opts).toHaveLength(15); expect(opts).toEqual(expect.arrayContaining(["cividis", "turbo", "twilight", "coolwarm"]));
    await userEvent.selectOptions(screen.getByLabelText("Colormap"), "cividis");
    expect(src()).toContain("cmap=cividis");
  });
});

describe("histogram and display limits", () => {
  it("explains what is drawn and what is not", async () => {
    mockFetch(routes()); open();
    expect(await screen.findByText(/100 finite pixels; 1 below and 2 above/)).toBeInTheDocument();
    expect(screen.getByText(/Display only: the stored FITS never changes/)).toBeInTheDocument();
  });
  it("shows the active preset's limits and switches presets", async () => {
    mockFetch(routes()); open();
    const black = await screen.findByLabelText("Black point");
    await waitFor(() => expect(black).toHaveValue("0"));
    expect(screen.getByLabelText("White point")).toHaveValue("1");
    await userEvent.click(screen.getByRole("button", { name: "ZScale" }));
    expect(src()).toContain("scaling=zscale");
    await waitFor(() => expect(black).toHaveValue("0.1"));
    expect(screen.getByRole("button", { name: "ZScale" })).toHaveAttribute("aria-pressed", "true");
    expect(screen.getByRole("button", { name: "99 %" })).toHaveAttribute("aria-pressed", "false");
    await userEvent.click(screen.getByRole("button", { name: "Min–max" }));
    await waitFor(() => expect(black).toHaveValue("-0.1"));
    expect(src()).toContain("scaling=minmax");
  });
  it("applies typed black and white points as custom cuts, after a short pause", async () => {
    mockFetch(routes()); open();
    const black = await screen.findByLabelText("Black point");
    await waitFor(() => expect(black).toHaveValue("0"));
    await userEvent.clear(black); await userEvent.type(black, "0.2");
    expect(src()).not.toContain("vmin=");                               // debounced: nothing sent while still typing
    await waitFor(() => expect(src()).toContain("scaling=custom&cmap=inferno&size=1024&vmin=0.2&vmax=1"));
    expect(screen.getByLabelText("Scaling")).toHaveValue("custom");
    expect(screen.getByRole("option", { name: "custom (histogram cuts)" })).toBeInTheDocument();
  });
  it("refuses a white point that is not above the black point and keeps the image as it was", async () => {
    mockFetch(routes()); open();
    const white = await screen.findByLabelText("White point");
    await waitFor(() => expect(white).toHaveValue("1"));
    await userEvent.clear(white); await userEvent.type(white, "-5");
    expect(await screen.findByRole("alert")).toHaveTextContent(/white point must be greater/i);
    expect(white).toHaveAttribute("aria-invalid", "true");
    await new Promise((r) => setTimeout(r, 400));
    expect(src()).not.toContain("vmin=");
  });
  it("moves the cuts with the keyboard-accessible sliders", async () => {
    mockFetch(routes()); open();
    const slider = await screen.findByLabelText("Black point slider");
    fireEvent.change(slider, { target: { value: "500" } });
    await waitFor(() => expect(src()).toContain("vmin=0.5&vmax=1"));
    fireEvent.change(screen.getByLabelText("White point slider"), { target: { value: "750" } });
    await waitFor(() => expect(src()).toContain("vmin=0.5&vmax=0.75"));
  });
  it("resets cuts and stretch to the defaults", async () => {
    mockFetch(routes()); open();
    const black = await screen.findByLabelText("Black point");
    await waitFor(() => expect(black).toHaveValue("0"));
    await userEvent.selectOptions(screen.getByLabelText("Stretch"), "sqrt");
    await userEvent.clear(black); await userEvent.type(black, "0.3");
    await waitFor(() => expect(src()).toContain("vmin=0.3"));
    await userEvent.click(screen.getByRole("button", { name: "Reset" }));
    expect(src()).not.toContain("vmin="); expect(src()).not.toContain("stretch=");
    expect(screen.getByLabelText("Scaling")).toHaveValue("percentile");
    await waitFor(() => expect(black).toHaveValue("0"));
  });
  it("says so when the histogram cannot be loaded, and the viewer still works", async () => {
    mockFetch(routes([{ match: "/api/images/1/histogram", status: 422, body: { detail: "Image has no finite pixels" } }])); open();
    expect(await screen.findByText(/no finite pixels/)).toBeInTheDocument();
    expect(await picture()).toBeInTheDocument();
  });
});

describe("cursor readout", () => {
  it("shows the value and sky position under the pointer and clears when it leaves", async () => {
    const calls = mockFetch(routes()); open();
    const img = await picture();
    expect(screen.getByLabelText("Cursor readout")).toHaveTextContent(/Move the pointer/);
    fireEvent.mouseMove(img, { clientX: 25, clientY: 75 });             // x = 16, y = 16 as in the click test
    await waitFor(() => expect(screen.getByLabelText("Cursor readout")).toHaveTextContent("(16, 16) · 0.012300 Jy/beam · RA 245.10000° Dec -24.20000°"));
    expect(calls.some((c) => c.url.includes("/pixel?x=16&y=16"))).toBe(true);
    fireEvent.mouseLeave(img);
    await waitFor(() => expect(screen.getByLabelText("Cursor readout")).toHaveTextContent(/Move the pointer/));
  });
  it("asks the server once for a burst of movements over the same pixel", async () => {
    const calls = mockFetch(routes()); open();
    const img = await picture();
    for (const dx of [25, 26, 27]) fireEvent.mouseMove(img, { clientX: dx, clientY: 75 });   // all inside pixel x = 16..17
    await waitFor(() => expect(screen.getByLabelText("Cursor readout")).toHaveTextContent(/Jy\/beam/));
    expect(calls.filter((c) => c.url.includes("/pixel?")).length).toBe(1);
  });
});

describe("region selection", () => {
  it("drags a rectangle, shows it, and reports its statistics", async () => {
    const calls = mockFetch(routes()); open();
    await userEvent.click(await screen.findByLabelText("Select region"));
    const img = await picture(/Drag to select a region/);
    fireEvent.mouseDown(img, { clientX: 10, clientY: 90, button: 0 });
    fireEvent.mouseMove(img, { clientX: 40, clientY: 30 });
    expect(screen.getByTestId("region-box")).toBeInTheDocument();       // visible while dragging
    fireEvent.mouseUp(img, { clientX: 40, clientY: 30 });
    expect(await screen.findByRole("tab", { name: "Region", selected: true })).toBeInTheDocument();
    await waitFor(() => expect(calls.some((c) => c.url.includes("/region?x0=6&y0=6&x1=26&y1=45"))).toBe(true));
    const stats = await screen.findByLabelText("Region statistics");
    expect(within(stats).getByText("Clipped mean")).toBeInTheDocument();
    expect(screen.getByLabelText("Region size")).toHaveTextContent("20 × 39 pixels (780)");
    expect(screen.getByTestId("region-box")).toBeInTheDocument();       // stays after the drag
  });
  it("finishes the drag when the button is released outside the picture", async () => {
    const calls = mockFetch(routes()); open();
    await userEvent.click(await screen.findByLabelText("Select region"));
    const img = await picture(/Drag to select a region/);
    fireEvent.mouseDown(img, { clientX: 10, clientY: 90, button: 0 });
    fireEvent.mouseMove(img, { clientX: 40, clientY: 30 });
    fireEvent.mouseUp(window);
    await waitFor(() => expect(calls.some((c) => c.url.includes("/region?"))).toBe(true));
  });
  it("does not read a pixel on click while in region mode, and does not start a drag in pixel mode", async () => {
    const calls = mockFetch(routes()); open();
    const img0 = await picture();
    fireEvent.mouseDown(img0, { clientX: 10, clientY: 90, button: 0 }); fireEvent.mouseUp(window);
    expect(screen.queryByTestId("region-box")).toBeNull();
    await userEvent.click(screen.getByLabelText("Select region"));
    const img = await picture(/Drag to select a region/);
    fireEvent.click(img, { clientX: 25, clientY: 75 });
    expect(screen.getByRole("tab", { name: "Overview" })).toHaveAttribute("aria-selected", "true");
    expect(calls.some((c) => c.url.includes("/region?"))).toBe(false);
  });
  it("accepts typed corners, rejects bad ones, and clears the region", async () => {
    const calls = mockFetch(routes()); open();
    await userEvent.click(await screen.findByRole("tab", { name: "Region" }));
    const type = async (l: string, v: string) => { const el = screen.getByLabelText(l); await userEvent.clear(el); await userEvent.type(el, v); };
    await type("Left (x0)", "5"); await type("Bottom (y0)", "5"); await type("Right (x1)", "70"); await type("Top (y1)", "20");
    await userEvent.click(screen.getByRole("button", { name: "Measure region" }));
    expect(await screen.findByRole("alert")).toHaveTextContent(/0 ≤ left < right ≤ 64/);
    expect(calls.some((c) => c.url.includes("/region?"))).toBe(false);
    await type("Right (x1)", "30");
    await userEvent.click(screen.getByRole("button", { name: "Measure region" }));
    expect(await screen.findByLabelText("Region size")).toHaveTextContent("25 × 15 pixels (375)");
    await userEvent.click(screen.getByRole("button", { name: "Clear region" }));
    expect(screen.queryByLabelText("Region size")).toBeNull(); expect(screen.queryByTestId("region-box")).toBeNull();
  });
  it("requires all four corners to be whole numbers", async () => {
    mockFetch(routes()); open();
    await userEvent.click(await screen.findByRole("tab", { name: "Region" }));
    await userEvent.type(screen.getByLabelText("Left (x0)"), "1.5");
    await userEvent.click(screen.getByRole("button", { name: "Measure region" }));
    expect(await screen.findByRole("alert")).toHaveTextContent(/whole numbers in all four boxes/);
  });
  it("explains a server refusal", async () => {
    mockFetch(routes([{ match: "/api/images/1/region", status: 422, body: { detail: "The region has no finite pixels" } }])); open();
    await userEvent.click(await screen.findByRole("tab", { name: "Region" }));
    for (const [l, v] of [["Left (x0)", "0"], ["Bottom (y0)", "0"], ["Right (x1)", "5"], ["Top (y1)", "5"]]) await userEvent.type(screen.getByLabelText(l), v);
    await userEvent.click(screen.getByRole("button", { name: "Measure region" }));
    expect(await screen.findByText(/no finite pixels/)).toBeInTheDocument();
  });
});

describe("pixel neighbourhood and clipped statistics", () => {
  it("shows the 3×3 window around a pixel with gaps for missing values", async () => {
    mockFetch(routes()); open();
    fireEvent.click(await picture(), { clientX: 25, clientY: 75 });
    const table = await screen.findByRole("table", { name: "3 by 3 neighbourhood" });
    const rows = within(table).getAllByRole("row");
    expect(rows).toHaveLength(4);                                        // header + 3 rows
    expect(within(rows[1]).getAllByRole("cell").map((c) => c.textContent)).toEqual(["1.000", "2.000", "3.000"]);
    expect(within(rows[2]).getAllByRole("cell").map((c) => c.textContent)).toEqual(["4.000", "5.000", "—"]);
    expect(within(rows[1]).getByRole("rowheader")).toHaveTextContent("17");   // top row is y + 1
    expect(screen.getByText(/over 8 finite pixels/)).toBeInTheDocument();
  });
  it("still works against a server that sends no neighbourhood", async () => {
    mockFetch(routes([{ match: "/api/images/1/pixel", body: pixel(16, 16, false) }])); open();
    fireEvent.click(await picture(), { clientX: 25, clientY: 75 });
    expect(await screen.findByLabelText("Pixel readout")).toBeInTheDocument();
    expect(screen.queryByRole("table", { name: "3 by 3 neighbourhood" })).toBeNull();
  });
  it("lists sigma-clipped statistics and explains them", async () => {
    mockFetch(routes()); open();
    await userEvent.click(await screen.findByRole("tab", { name: "Statistics" }));
    expect(await screen.findByText("Clipped mean")).toBeInTheDocument();
    expect(screen.getByText("Clipped std")).toBeInTheDocument();
    expect(screen.getByText(/196 pixels rejected/)).toBeInTheDocument();
  });
});
