import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import App from "../App";
import { AuthProvider } from "../auth/AuthContext";
import BackButton, { parentOf } from "../components/BackButton";
import { mockFetch, page, renderAt } from "./helpers";

vi.mock("../components/Plot", () => ({ default: () => <div data-testid="plot" /> }));
beforeEach(() => window.history.replaceState(null, ""));
afterEach(() => { vi.restoreAllMocks(); window.history.replaceState(null, ""); });

describe("parentOf", () => {
  it.each([
    ["/", null],
    ["/datasets", { to: "/", label: "Dashboard" }],
    ["/datasets/4", { to: "/datasets", label: "Datasets" }],
    ["/images/9", { to: "/datasets", label: "Datasets" }],
    ["/images/9/profile", { to: "/images/9", label: "Image" }],
    ["/images/9/preprocessing", { to: "/images/9", label: "Image" }],
    ["/clusters", { to: "/", label: "Dashboard" }],
    ["/settings/", { to: "/", label: "Dashboard" }],
    ["/no/such/page", { to: "/", label: "Dashboard" }],
  ])("%s", (path, expected) => expect(parentOf(path as string)).toEqual(expected));
});

const Harness = ({ entries, index }: { entries: string[]; index: number }) => (
  <MemoryRouter initialEntries={entries} initialIndex={index}>
    <BackButton />
    <Routes>{["/", "/datasets", "/datasets/:id", "/images/:id", "/images/:id/profile", "/clusters"].map((p) => <Route key={p} path={p} element={<p>on {p}</p>} />)}</Routes>
  </MemoryRouter>
);

describe("BackButton", () => {
  it("is not shown on the dashboard, which has nowhere to go back to", () => {
    render(<Harness entries={["/"]} index={0} />);
    expect(screen.queryByRole("button", { name: /back/i })).toBeNull();
  });
  it("returns to the previous page when the app has one", async () => {
    window.history.replaceState({ idx: 1 }, "");
    render(<Harness entries={["/clusters", "/images/3"]} index={1} />);
    const back = screen.getByRole("button", { name: "Go back to the previous page" });
    expect(back).toHaveTextContent("Back");
    await userEvent.click(back);
    expect(await screen.findByText("on /clusters")).toBeInTheDocument();
  });
  it.each([
    ["/images/3", "Back to Datasets", "on /datasets"],
    ["/images/3/profile", "Back to Image", "on /images/:id"],
    ["/datasets/2", "Back to Datasets", "on /datasets"],
    ["/clusters", "Back to Dashboard", "on /"],
  ])("with no earlier page, %s goes to its parent", async (path, label, landed) => {
    render(<Harness entries={[path]} index={0} />);                    // as if opened from a bookmark or a new tab
    await userEvent.click(screen.getByRole("button", { name: label }));
    expect(await screen.findByText(landed)).toBeInTheDocument();
  });
  it("treats a page index of 0 as having no earlier page", () => {
    window.history.replaceState({ idx: 0 }, "");
    render(<Harness entries={["/clusters"]} index={0} />);
    expect(screen.getByRole("button", { name: "Back to Dashboard" })).toBeInTheDocument();
  });
  it("is reachable with the keyboard", async () => {
    render(<Harness entries={["/datasets/2"]} index={0} />);
    await userEvent.tab();
    expect(screen.getByRole("button", { name: "Back to Datasets" })).toHaveFocus();
    await userEvent.keyboard("{Enter}");
    expect(await screen.findByText("on /datasets")).toBeInTheDocument();
  });
});

describe("Back in the signed-in workspace", () => {
  const topbar = async () => {
    await waitFor(() => expect(document.querySelector(".workspace-topbar")).not.toBeNull());
    return document.querySelector(".workspace-topbar") as HTMLElement;
  };
  const open = (path: string) => {
    mockFetch([{ match: "/api/auth/refresh", method: "POST", body: { id: 1, email: "r@example.org", role: "researcher" } }, { match: /\/api\//, body: page([]) }] as never);
    return renderAt(<AuthProvider><App /></AuthProvider>, path);
  };
  it.each(["/datasets", "/datasets/1", "/images/1", "/images/1/profile", "/images/1/preprocessing", "/pipeline", "/clusters", "/validation", "/inference", "/reports", "/jobs", "/settings", "/immersive"])(
    "every page has a Back button in the top bar: %s", async (path) => {
      open(path);
      const header = await topbar();
      expect(await within(header).findByRole("button", { name: /^Back to / })).toBeInTheDocument();
    });
  it("the dashboard has none", async () => {
    open("/");
    const header = await topbar();
    expect(within(header).queryByRole("button", { name: /back/i })).toBeNull();
  });
  it("takes you from a dataset's page back to the dataset list", async () => {
    open("/datasets/1");
    await userEvent.click(await screen.findByRole("button", { name: "Back to Datasets" }));
    expect(await screen.findByRole("heading", { name: "Datasets" })).toBeInTheDocument();
  });
});
