import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import Settings from "../pages/Settings";
import { AuthProvider } from "../auth/AuthContext";
import { DEFAULT_PREFERENCES } from "../preferences";
import { mockFetch, page, renderAt } from "./helpers";

afterEach(() => vi.restoreAllMocks());
beforeEach(() => localStorage.clear());

const user = { id: 1, email: "r@example.org", role: "researcher" };
const prefs = (change: (p: typeof DEFAULT_PREFERENCES) => void = () => {}) => { const p = JSON.parse(JSON.stringify(DEFAULT_PREFERENCES)); change(p); return p; };
const reply = (p = prefs(), customized = false) => ({ preferences: p, customized, updated_at: customized ? "2026-11-01T00:00:00Z" : null });
const routes = (extra: object[] = [], settings = reply()) => [...extra, { match: "/api/auth/refresh", method: "POST", body: user }, { match: "/api/settings", body: settings }] as Parameters<typeof mockFetch>[0];
const open = async (tab?: string) => {
  renderAt(<AuthProvider><Settings /></AuthProvider>);
  if (tab) await userEvent.click(await screen.findByRole("tab", { name: tab }));
};
const put = (calls: { url: string; method: string; body?: string }[]) => calls.find((c) => c.method === "PUT" && c.url === "/api/settings");

describe("settings: appearance", () => {
  it("remembers the chosen theme and says what is showing", async () => {
    mockFetch(routes());
    await open();
    expect(await screen.findByRole("radio", { name: /Dark/ })).toBeChecked();                                  // the default
    await userEvent.click(screen.getByRole("radio", { name: /Light/ }));
    expect(localStorage.getItem("dw-theme")).toBe("light");
    expect(screen.getByRole("status")).toHaveTextContent("Showing the light theme");
    await userEvent.click(screen.getByRole("radio", { name: /Match my system/ }));
    expect(localStorage.getItem("dw-theme")).toBe("system");
    expect(screen.getByRole("radio", { name: /Match my system/ })).toBeChecked();
  });
});

describe("settings: defaults", () => {
  it("shows the saved values and keeps Save disabled until something changes", async () => {
    mockFetch(routes([], reply(prefs((p) => { p.training.epochs = 25; }), true)));
    await open("Defaults");
    expect(await screen.findByLabelText("Epochs")).toHaveValue("25");
    expect(screen.getByRole("button", { name: "Save defaults" })).toBeDisabled();
    await userEvent.clear(screen.getByLabelText("Epochs"));
    await userEvent.type(screen.getByLabelText("Epochs"), "30");
    expect(screen.getByRole("button", { name: "Save defaults" })).toBeEnabled();
  });

  it("saves numbers as numbers and confirms what the change affects", async () => {
    const calls = mockFetch(routes([{ match: "/api/settings", method: "PUT", body: reply(prefs((p) => { p.training.epochs = 30; p.viewer.colormap = "viridis"; }), true) }]));
    await open("Defaults");
    await userEvent.clear(await screen.findByLabelText("Epochs"));
    await userEvent.type(screen.getByLabelText("Epochs"), "30");
    await userEvent.selectOptions(screen.getByLabelText("Colormap"), "viridis");
    await userEvent.click(screen.getByRole("button", { name: "Save defaults" }));
    expect(await screen.findByText(/Defaults saved/)).toBeInTheDocument();
    const body = JSON.parse(put(calls)!.body!);
    expect(body.training.epochs).toBe(30);
    expect(typeof body.training.learning_rate).toBe("number");                                                // numbers, not strings
    expect(body.viewer.colormap).toBe("viridis");
    expect(screen.getByRole("button", { name: "Save defaults" })).toBeDisabled();                           // now matches what is saved
  });

  it("rejects out-of-range values before sending anything and says which", async () => {
    const calls = mockFetch(routes());
    await open("Defaults");
    await userEvent.clear(await screen.findByLabelText("Epochs"));
    await userEvent.type(screen.getByLabelText("Epochs"), "0");
    await userEvent.clear(screen.getByLabelText("Validation fraction"));
    await userEvent.type(screen.getByLabelText("Validation fraction"), "0.9");
    await userEvent.click(screen.getByRole("button", { name: "Save defaults" }));
    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent("Epochs must be a whole number from 1 to 1000.");
    expect(alert).toHaveTextContent("Validation fraction must be at least 0 and at most 0.5.");
    expect(put(calls)).toBeUndefined();
  });

  it("shows the server's message if it refuses the settings", async () => {
    mockFetch(routes([{ match: "/api/settings", method: "PUT", status: 422, body: { detail: "training.epochs: Input should be less than or equal to 1000" } }]));
    await open("Defaults");
    await userEvent.clear(await screen.findByLabelText("Epochs"));
    await userEvent.type(screen.getByLabelText("Epochs"), "50");
    await userEvent.click(screen.getByRole("button", { name: "Save defaults" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("less than or equal to 1000");
  });

  it("discards unsaved edits", async () => {
    mockFetch(routes());
    await open("Defaults");
    await userEvent.clear(await screen.findByLabelText("Epochs"));
    await userEvent.type(screen.getByLabelText("Epochs"), "5");
    await userEvent.click(screen.getByRole("button", { name: "Discard changes" }));
    expect(screen.getByLabelText("Epochs")).toHaveValue("80");
  });

  it("resets to the built-in defaults after confirmation", async () => {
    vi.spyOn(window, "confirm").mockReturnValue(true);
    const calls = mockFetch(routes([{ match: "/api/settings", method: "DELETE", body: reply() }], reply(prefs((p) => { p.training.epochs = 25; }), true)));
    await open("Defaults");
    expect(await screen.findByLabelText("Epochs")).toHaveValue("25");
    await userEvent.click(screen.getByRole("button", { name: "Reset to built-in defaults" }));
    expect(await screen.findByText("Defaults reset to the built-in values.")).toBeInTheDocument();
    expect(calls.some((c) => c.method === "DELETE" && c.url === "/api/settings")).toBe(true);
    expect(screen.getByLabelText("Epochs")).toHaveValue("80");
  });

  it("does not reset when the confirmation is declined", async () => {
    vi.spyOn(window, "confirm").mockReturnValue(false);
    const calls = mockFetch(routes([], reply(prefs((p) => { p.training.epochs = 25; }), true)));
    await open("Defaults");
    await userEvent.click(await screen.findByRole("button", { name: "Reset to built-in defaults" }));
    expect(calls.some((c) => c.method === "DELETE")).toBe(false);
    expect(screen.getByLabelText("Epochs")).toHaveValue("25");
  });
});

describe("settings: password", () => {
  const fill = async (current: string, next: string, confirm: string) => {
    await userEvent.type(await screen.findByLabelText("Current password"), current);
    await userEvent.type(screen.getByLabelText("New password"), next);
    await userEvent.type(screen.getByLabelText("Confirm new password"), confirm);
  };

  it("checks the new password before sending it", async () => {
    const calls = mockFetch(routes());
    await open("Password");
    await fill("old-password-1234", "short", "short");
    await userEvent.click(screen.getByRole("button", { name: "Change password" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("at least 12 characters");
    await userEvent.clear(screen.getByLabelText("New password")); await userEvent.clear(screen.getByLabelText("Confirm new password"));
    await userEvent.type(screen.getByLabelText("New password"), "old-password-1234"); await userEvent.type(screen.getByLabelText("Confirm new password"), "old-password-1234");
    await userEvent.click(screen.getByRole("button", { name: "Change password" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("must be different");
    await userEvent.clear(screen.getByLabelText("New password")); await userEvent.type(screen.getByLabelText("New password"), "brand-new-pass-123");   // valid and different from the current one
    await userEvent.clear(screen.getByLabelText("Confirm new password")); await userEvent.type(screen.getByLabelText("Confirm new password"), "something-else-123");
    await userEvent.click(screen.getByRole("button", { name: "Change password" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("do not match");
    expect(calls.some((c) => c.url.includes("change-password"))).toBe(false);
  });

  it("changes the password, clears the form and reports the other sessions that were signed out", async () => {
    const calls = mockFetch(routes([{ match: "/api/auth/change-password", method: "POST", body: { sessions_signed_out: 1 } }]));
    await open("Password");
    await fill("old-password-1234", "a-brand-new-passphrase", "a-brand-new-passphrase");
    await userEvent.click(screen.getByRole("button", { name: "Change password" }));
    expect(await screen.findByText(/1 other signed-in session was signed out/)).toBeInTheDocument();
    expect(JSON.parse(calls.find((c) => c.url.includes("change-password"))!.body!)).toEqual({ current_password: "old-password-1234", new_password: "a-brand-new-passphrase" });
    expect(screen.getByLabelText("Current password")).toHaveValue("");
  });

  it("shows a wrong current password without ending the session", async () => {
    mockFetch(routes([{ match: "/api/auth/change-password", method: "POST", status: 403, body: { detail: "Current password is incorrect" } }]));
    await open("Password");
    await fill("wrong-password-123", "a-brand-new-passphrase", "a-brand-new-passphrase");
    await userEvent.click(screen.getByRole("button", { name: "Change password" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Current password is incorrect");
    expect(screen.getByText("r@example.org")).toBeInTheDocument();                                          // still signed in
  });

  it("can show the passwords being typed", async () => {
    mockFetch(routes());
    await open("Password");
    const field = await screen.findByLabelText("Current password");
    expect(field).toHaveAttribute("type", "password");
    await userEvent.click(screen.getByLabelText("Show passwords"));
    expect(field).toHaveAttribute("type", "text");
  });
});

describe("settings: sessions and activity", () => {
  it("lists sessions and security events, and revokes a session", async () => {
    const calls = mockFetch(routes([
      { match: "/api/auth/sessions/2", method: "DELETE", status: 204, body: undefined },
      { match: "/api/auth/sessions", body: [{ id: 1, created_at: "2026-11-01T00:00:00Z", expires_at: "2027-01-01T00:00:00Z", user_agent: "Chrome", current: true }, { id: 2, created_at: "2026-11-02T00:00:00Z", expires_at: "2027-01-01T00:00:00Z", user_agent: null, current: false }] },
      { match: "/api/auth/audit-events", body: page([{ id: 1, action: "auth.password_changed", detail: {}, created_at: "2026-11-03T00:00:00Z" }]) },
    ]));
    await open("Sessions & activity");
    expect(await screen.findByText(/This session · #1/)).toBeInTheDocument();
    expect(screen.getByText("auth · password changed")).toBeInTheDocument();
    await userEvent.click(within(screen.getByText(/Other session · #2/).closest("li")!).getByRole("button", { name: "Revoke" }));
    expect(await screen.findByText(/Session revoked/)).toBeInTheDocument();
    expect(calls.some((c) => c.method === "DELETE" && c.url.includes("/api/auth/sessions/2"))).toBe(true);
  });
});
