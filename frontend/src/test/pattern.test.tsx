import { describe, expect, it } from "vitest";
import { useState } from "react";
import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import PatternField from "../components/PatternField";
import { checkPattern } from "../lib/pattern";
import { mockFetch, page, renderAt } from "./helpers";
import Validation from "../pages/Validation";

describe("checkPattern", () => {
  it("accepts one capture group and shows the group it gives the example file", () => {
    expect(checkPattern("^(planet\\d+)_")).toEqual({ state: "ok", groups: 1, example: "planet101", warning: undefined });
  });
  it("treats an empty pattern as empty, not as an error", () => expect(checkPattern("  ")).toEqual({ state: "empty" }));
  it("rejects a pattern with no brackets and explains what to do", () => {
    const r = checkPattern("^planet\\d+_");
    expect(r.state).toBe("bad"); expect((r as { message: string }).message).toMatch(/brackets/);
  });
  it("does not count non-capturing groups", () => expect(checkPattern("^(?:planet)\\d+_").state).toBe("bad"));
  it("warns that only the first of several groups is used", () => {
    const r = checkPattern("^(planet)(\\d+)_"); expect(r).toMatchObject({ state: "ok", groups: 2 });
    expect((r as { warning?: string }).warning).toMatch(/first/);
  });
  it("says when the pattern does not match the sample name, without calling it an error", () =>
    expect(checkPattern("^(disk\\d+)_")).toMatchObject({ state: "ok", example: null }));
  it("leaves syntax the browser cannot parse to the server instead of blocking it", () =>
    expect(checkPattern("^(?P<g>planet\\d+)_").state).toBe("unknown"));
  it("rejects over-long patterns", () => expect(checkPattern("(" + "a".repeat(250) + ")").state).toBe("bad"));
});

function Harness({ optionalDefault }: { optionalDefault?: string }) {
  const [v, setV] = useState("");
  return <PatternField label="Reference pattern" value={v} onChange={setV} optionalDefault={optionalDefault} />;
}

describe("PatternField", () => {
  it("has a real label, an example and the every-file-must-match rule", () => {
    renderAt(<Harness />);
    expect(screen.getByLabelText("Reference pattern")).toHaveAttribute("placeholder", expect.stringContaining("planet"));
    expect(screen.getByText(/turns/)).toBeInTheDocument();
    expect(screen.getByText(/Every file name in the data must match/)).toBeInTheDocument();
  });
  it("describes an empty optional field as using the default", () => {
    renderAt(<Harness optionalDefault="^(planet\d+)_" />);
    expect(screen.getByText(/Using the default/)).toBeInTheDocument();
  });
  it("flags a pattern without brackets as invalid, accessibly, and clears the flag when fixed", async () => {
    renderAt(<Harness />);
    const box = screen.getByLabelText("Reference pattern");
    await userEvent.type(box, "planet");
    expect(box).toHaveAttribute("aria-invalid", "true");
    expect(await screen.findByRole("alert")).toHaveTextContent(/brackets/);
    await userEvent.clear(box); await userEvent.type(box, "^(planet\\d+)_");
    expect(box).toHaveAttribute("aria-invalid", "false");
    expect(screen.queryByRole("alert")).toBeNull();
    expect(screen.getByText(/in the group/)).toHaveTextContent("planet101");
  });
});

describe("validation page uses the checked field", () => {
  it("does not send a pattern without brackets to the server, and says why", async () => {
    const clusterRun = { id: 1, job_id: 11, feature_extraction_id: 5, created_at: "2026-11-02T00:00:00Z", n_clusters: 3, noise_fraction: 0.1, silhouette: 0.4, davies_bouldin: 1.2,
      space: "umap", seed: 0, min_cluster_size: 5, stability: null };
    const calls = mockFetch([
      { match: "/api/validation/checklist", body: [] }, { match: "/api/validation/results", body: [] }, { match: "/api/models?", body: page([]) },
      { match: "/api/preprocessing-runs", body: [] }, { match: "/api/features", body: [] }, { match: "/api/clustering", body: [clusterRun] },
    ] as never);
    renderAt(<Validation />);
    await userEvent.selectOptions(await screen.findByLabelText("Clustering run"), "11");
    const box = screen.getByLabelText("Reference pattern (regular expression)");
    await userEvent.clear(box); await userEvent.type(box, "planet");
    await userEvent.click(screen.getByRole("button", { name: "Compare with reference" }));
    expect((await screen.findAllByText(/brackets/)).length).toBeGreaterThan(0);
    expect(calls.some((c) => c.url.includes("/external"))).toBe(false);
  });
});
