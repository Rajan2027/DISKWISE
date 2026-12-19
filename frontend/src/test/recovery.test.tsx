import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import App from "../App";
import Settings from "../pages/Settings";
import { AuthProvider } from "../auth/AuthContext";
import { DEFAULT_PREFERENCES } from "../preferences";
import { mockFetch, renderAt } from "./helpers";

vi.mock("../components/Plot", () => ({ default: () => <div data-testid="plot" /> }));
afterEach(() => vi.restoreAllMocks());
beforeEach(() => localStorage.clear());

const signedOut = { match: "/api/auth/refresh", method: "POST", status: 401, body: { detail: "No session" } };
const researcher = { id: 1, email: "r@example.org", role: "researcher" };
const CODES = ["7K3QM-X9P2D", "AB12C-DEF34", "GH56J-KM78N", "PQ90R-ST12V", "WX34Y-Z567A", "B8C9D-E0F1G", "H2J3K-M4N5P", "Q6R7S-T8V9W", "X0Y1Z-2A3B4", "C5D6E-7F8G9"];
const open = (path: string) => renderAt(<AuthProvider><App /></AuthProvider>, path);
const posted = (calls: { url: string; method: string; body?: string }[], url: string) => calls.filter((c) => c.method === "POST" && c.url.includes(url));

describe("forgot password", () => {
  it("is offered on the sign-in page", async () => {
    mockFetch([signedOut]);
    open("/login");
    expect(await screen.findByRole("link", { name: "Forgot password?" })).toHaveAttribute("href", "/forgot-password");
  });

  it("checks each field before contacting the server", async () => {
    const calls = mockFetch([signedOut]);
    open("/forgot-password");
    await userEvent.click(await screen.findByRole("button", { name: "Change password" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Enter your email address.");
    await userEvent.type(screen.getByLabelText("Email"), "r@example.org");
    await userEvent.click(screen.getByRole("button", { name: "Change password" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Enter one of your recovery codes.");
    await userEvent.type(screen.getByLabelText("Recovery code"), CODES[0]);
    await userEvent.type(screen.getByLabelText("New password"), "short");
    await userEvent.click(screen.getByRole("button", { name: "Change password" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("at least 12 characters");
    await userEvent.clear(screen.getByLabelText("New password"));
    await userEvent.type(screen.getByLabelText("New password"), "a-brand-new-password-2");
    await userEvent.type(screen.getByLabelText("Confirm new password"), "something-different-3");
    await userEvent.click(screen.getByRole("button", { name: "Change password" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("do not match");
    expect(posted(calls, "/api/auth/password-reset")).toHaveLength(0);
  });

  it("sets the new password with a recovery code and sends the person to sign in", async () => {
    const calls = mockFetch([signedOut, { match: "/api/auth/password-reset", method: "POST", body: { recovery_codes_left: 9 } }]);
    open("/forgot-password");
    await userEvent.type(await screen.findByLabelText("Email"), " R@Example.org ");
    await userEvent.type(screen.getByLabelText("Recovery code"), CODES[0].toLowerCase());
    await userEvent.type(screen.getByLabelText("New password"), "a-brand-new-password-2");
    await userEvent.type(screen.getByLabelText("Confirm new password"), "a-brand-new-password-2");
    await userEvent.click(screen.getByRole("button", { name: "Change password" }));
    expect(await screen.findByRole("heading", { name: "Password changed" })).toBeInTheDocument();
    expect(screen.getByRole("status")).toHaveTextContent("You have 9 recovery codes left.");
    expect(JSON.parse(posted(calls, "/api/auth/password-reset")[0].body!)).toEqual(
      { email: "R@Example.org", recovery_code: CODES[0].toLowerCase(), new_password: "a-brand-new-password-2" });
    expect(screen.getByRole("link", { name: "Go to sign in" })).toHaveAttribute("href", "/login");
  });

  it("warns when the last codes are being used", async () => {
    mockFetch([signedOut, { match: "/api/auth/password-reset", method: "POST", body: { recovery_codes_left: 0 } }]);
    open("/forgot-password");
    await userEvent.type(await screen.findByLabelText("Email"), "r@example.org");
    await userEvent.type(screen.getByLabelText("Recovery code"), CODES[1]);
    await userEvent.type(screen.getByLabelText("New password"), "a-brand-new-password-2");
    await userEvent.type(screen.getByLabelText("Confirm new password"), "a-brand-new-password-2");
    await userEvent.click(screen.getByRole("button", { name: "Change password" }));
    expect(await screen.findByRole("status")).toHaveTextContent("last recovery code");
  });

  it("shows the server's message when the code is not valid", async () => {
    mockFetch([signedOut, { match: "/api/auth/password-reset", method: "POST", status: 400, body: { detail: "The email address or recovery code is not valid" } }]);
    open("/forgot-password");
    await userEvent.type(await screen.findByLabelText("Email"), "r@example.org");
    await userEvent.type(screen.getByLabelText("Recovery code"), "AAAAA-AAAAA");
    await userEvent.type(screen.getByLabelText("New password"), "a-brand-new-password-2");
    await userEvent.type(screen.getByLabelText("Confirm new password"), "a-brand-new-password-2");
    await userEvent.click(screen.getByRole("button", { name: "Change password" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("not valid");
  });
});

describe("recovery codes after creating an account", () => {
  it("shows the codes once and only continues after they are confirmed as saved", async () => {
    mockFetch([signedOut, { match: "/api/auth/register", method: "POST", body: { ...researcher, recovery_codes: CODES } }]);
    open("/register");
    await userEvent.type(await screen.findByLabelText("Email"), "r@example.org");
    await userEvent.type(screen.getByLabelText("Password"), "correct-horse-battery-1");
    await userEvent.type(screen.getByLabelText("Confirm password"), "correct-horse-battery-1");
    await userEvent.click(screen.getByRole("checkbox", { name: /responsible scientific research/ }));
    await userEvent.click(screen.getByRole("button", { name: "Create account" }));
    expect(await screen.findByRole("heading", { name: "Save your recovery codes" })).toBeInTheDocument();
    const list = within(screen.getByRole("list", { name: "Recovery codes" }));
    expect(list.getAllByRole("listitem")).toHaveLength(10);
    expect(list.getByText("7K3QM-X9P2D")).toBeInTheDocument();
    expect(screen.queryByRole("navigation", { name: "Main" })).toBeNull();                          // the workspace waits
    const next = screen.getByRole("button", { name: "Continue to DiskWise" });
    expect(next).toBeDisabled();
    await userEvent.click(screen.getByRole("checkbox", { name: /saved these codes/ }));
    await userEvent.click(next);
    expect(await screen.findByRole("navigation", { name: "Main" })).toBeInTheDocument();
    expect(screen.queryByText("7K3QM-X9P2D")).toBeNull();                                           // and the codes are gone
  });

  it("goes straight to the workspace when the server sent no codes", async () => {
    mockFetch([signedOut, { match: "/api/auth/register", method: "POST", body: researcher }]);
    open("/register");
    await userEvent.type(await screen.findByLabelText("Email"), "r@example.org");
    await userEvent.type(screen.getByLabelText("Password"), "correct-horse-battery-1");
    await userEvent.type(screen.getByLabelText("Confirm password"), "correct-horse-battery-1");
    await userEvent.click(screen.getByRole("checkbox", { name: /responsible scientific research/ }));
    await userEvent.click(screen.getByRole("button", { name: "Create account" }));
    expect(await screen.findByRole("navigation", { name: "Main" })).toBeInTheDocument();
  });
});

const prefs = JSON.parse(JSON.stringify(DEFAULT_PREFERENCES));
const settingsRoutes = (extra: object[]) => [...extra, { match: "/api/auth/refresh", method: "POST", body: researcher },
  { match: "/api/settings", body: { preferences: prefs, customized: false, updated_at: null } }] as Parameters<typeof mockFetch>[0];
const openPasswordTab = async () => {
  renderAt(<AuthProvider><Settings /></AuthProvider>);
  await userEvent.click(await screen.findByRole("tab", { name: "Password" }));
};

describe("recovery codes in Settings", () => {
  it("says how many codes are left and warns when they run low", async () => {
    mockFetch(settingsRoutes([{ match: "/api/auth/recovery-codes", body: { remaining: 2, total: 10, generated_at: "2026-11-01T00:00:00Z" } }]));
    await openPasswordTab();
    expect(await screen.findByText(/You have 2 of 10 recovery codes left/)).toBeInTheDocument();
    expect(screen.getByText(/running low/)).toBeInTheDocument();
  });

  it("offers to make codes when there are none yet", async () => {
    mockFetch(settingsRoutes([{ match: "/api/auth/recovery-codes", body: { remaining: 0, total: 10, generated_at: null } }]));
    await openPasswordTab();
    expect(await screen.findByText("You have no recovery codes yet.")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Make recovery codes" })).toBeDisabled();           // needs the password first
  });

  it("makes a new set after asking for the password, and shows it once", async () => {
    let remaining = 0;
    const calls = mockFetch(settingsRoutes([
      { match: "/api/auth/recovery-codes", method: "POST", body: () => { remaining = 10; return { recovery_codes: CODES }; } },
      { match: "/api/auth/recovery-codes", body: () => ({ remaining, total: 10, generated_at: "2026-11-01T00:00:00Z" }) },
    ]));
    await openPasswordTab();
    await userEvent.type(await screen.findByLabelText("Your password"), "correct-horse-battery-1");
    await userEvent.click(screen.getByRole("button", { name: "Make recovery codes" }));
    const list = within(await screen.findByRole("list", { name: "Recovery codes" }));
    expect(list.getAllByRole("listitem")).toHaveLength(10);
    expect(JSON.parse(posted(calls, "/api/auth/recovery-codes")[0].body!)).toEqual({ password: "correct-horse-battery-1" });
    await userEvent.click(screen.getByRole("button", { name: "I have saved them" }));
    expect(screen.queryByRole("list", { name: "Recovery codes" })).toBeNull();
    expect(await screen.findByText(/You have 10 of 10 recovery codes left/)).toBeInTheDocument();
  });

  it("shows the server's message when the password is wrong", async () => {
    mockFetch(settingsRoutes([
      { match: "/api/auth/recovery-codes", method: "POST", status: 403, body: { detail: "Password is incorrect" } },
      { match: "/api/auth/recovery-codes", body: { remaining: 3, total: 10, generated_at: "2026-11-01T00:00:00Z" } },
    ]));
    await openPasswordTab();
    await userEvent.type(await screen.findByLabelText("Your password"), "not-my-password");
    await userEvent.click(screen.getByRole("button", { name: "Make new codes" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Password is incorrect");
  });
});
