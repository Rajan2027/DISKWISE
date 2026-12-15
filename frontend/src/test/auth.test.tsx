import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import App from "../App";
import { AuthProvider } from "../auth/AuthContext";
import { mockFetch, renderAt } from "./helpers";

vi.mock("../components/Plot", () => ({ default: () => <div data-testid="plot" /> }));
afterEach(() => vi.restoreAllMocks());
beforeEach(() => localStorage.clear());

const signedOut = { match: "/api/auth/refresh", method: "POST", status: 401, body: { detail: "No session" } };
const researcher = { id: 1, email: "r@example.org", role: "researcher" };
const open = (path: string) => renderAt(<AuthProvider><App /></AuthProvider>, path);
const posted = (calls: { url: string; method: string; body?: string }[], url: string) => calls.filter((c) => c.method === "POST" && c.url.includes(url));

describe("sign in page", () => {
  it("shows a visible label for every field and no photograph", async () => {
    mockFetch([signedOut]);
    open("/login");
    expect(await screen.findByRole("heading", { name: "Sign in" })).toBeInTheDocument();
    expect(screen.getByLabelText("Email")).toHaveAttribute("type", "email");
    expect(screen.getByLabelText("Password")).toHaveAttribute("type", "password");
    expect(screen.queryByRole("img")).toBeNull();
    expect(screen.getByText(/not planet detections/i)).toBeInTheDocument();
  });

  it("asks for each missing field without contacting the server", async () => {
    const calls = mockFetch([signedOut]);
    open("/login");
    await userEvent.click(await screen.findByRole("button", { name: "Sign in" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Enter your email address.");
    await userEvent.type(screen.getByLabelText("Email"), "r@example.org");
    await userEvent.click(screen.getByRole("button", { name: "Sign in" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Enter your password.");
    expect(posted(calls, "/api/auth/login")).toHaveLength(0);
  });

  it("signs in with the typed credentials and opens the workspace", async () => {
    const calls = mockFetch([signedOut, { match: "/api/auth/login", method: "POST", body: researcher }]);
    open("/login");
    await userEvent.type(await screen.findByLabelText("Email"), " r@example.org ");
    await userEvent.type(screen.getByLabelText("Password"), "correct-horse-battery-1");
    await userEvent.click(screen.getByRole("button", { name: "Sign in" }));
    expect(await screen.findByRole("navigation", { name: "Main" })).toBeInTheDocument();
    expect(JSON.parse(posted(calls, "/api/auth/login")[0].body!)).toEqual({ email: "r@example.org", password: "correct-horse-battery-1" });   // trimmed email
  });

  it("shows the server's message when the credentials are wrong", async () => {
    mockFetch([signedOut, { match: "/api/auth/login", method: "POST", status: 401, body: { detail: "Invalid email or password" } }]);
    open("/login");
    await userEvent.type(await screen.findByLabelText("Email"), "r@example.org");
    await userEvent.type(screen.getByLabelText("Password"), "wrong-password-123");
    await userEvent.click(screen.getByRole("button", { name: "Sign in" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Invalid email or password");
  });

  it("can reveal and hide the password", async () => {
    mockFetch([signedOut]);
    open("/login");
    const field = await screen.findByLabelText("Password");
    const toggle = screen.getByRole("button", { name: "Show password" });
    expect(toggle).toHaveAttribute("aria-pressed", "false");
    await userEvent.click(toggle);
    expect(field).toHaveAttribute("type", "text");
    expect(screen.getByRole("button", { name: "Hide password" })).toHaveAttribute("aria-pressed", "true");
    await userEvent.click(screen.getByRole("button", { name: "Hide password" }));
    expect(field).toHaveAttribute("type", "password");
  });

  it("links to creating an account", async () => {
    mockFetch([signedOut]);
    open("/login");
    expect(await screen.findByRole("link", { name: "Create one" })).toHaveAttribute("href", "/register");
  });
});

describe("sign up page", () => {
  it("shows the password rule as met or not yet met, in words", async () => {
    mockFetch([signedOut]);
    open("/register");
    const rules = within(await screen.findByRole("list", { name: "Password requirement" }));
    expect(rules.getByText(/Not yet:/)).toBeInTheDocument();
    await userEvent.type(screen.getByLabelText("Password"), "twelve-chars!");
    expect(rules.getByText(/Met:/)).toBeInTheDocument();
  });

  it("flags a mismatched confirmation as soon as it is typed", async () => {
    mockFetch([signedOut]);
    open("/register");
    await userEvent.type(await screen.findByLabelText("Password"), "correct-horse-battery-1");
    await userEvent.type(screen.getByLabelText("Confirm password"), "correct-horse");
    expect(screen.getByText("The two passwords do not match.")).toBeInTheDocument();
    expect(screen.getByLabelText("Confirm password")).toHaveAttribute("aria-invalid", "true");
  });

  it("checks every requirement before contacting the server", async () => {
    const calls = mockFetch([signedOut]);
    open("/register");
    await userEvent.type(await screen.findByLabelText("Email"), "new@example.org");
    await userEvent.type(screen.getByLabelText("Password"), "short");
    await userEvent.click(screen.getByRole("button", { name: "Create account" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("at least 12 characters");
    await userEvent.clear(screen.getByLabelText("Password"));
    await userEvent.type(screen.getByLabelText("Password"), "correct-horse-battery-1");
    await userEvent.type(screen.getByLabelText("Confirm password"), "correct-horse-battery-1");
    await userEvent.click(screen.getByRole("button", { name: "Create account" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("responsible scientific research");           // terms not yet accepted
    expect(posted(calls, "/api/auth/register")).toHaveLength(0);
  });

  it("creates the account and signs in", async () => {
    const calls = mockFetch([signedOut, { match: "/api/auth/register", method: "POST", status: 201, body: researcher }]);
    open("/register");
    await userEvent.type(await screen.findByLabelText("Email"), "r@example.org");
    await userEvent.type(screen.getByLabelText("Password"), "correct-horse-battery-1");
    await userEvent.type(screen.getByLabelText("Confirm password"), "correct-horse-battery-1");
    await userEvent.click(screen.getByLabelText(/responsible scientific research/));
    await userEvent.click(screen.getByRole("button", { name: "Create account" }));
    expect(await screen.findByRole("navigation", { name: "Main" })).toBeInTheDocument();
    expect(JSON.parse(posted(calls, "/api/auth/register")[0].body!)).toEqual({ email: "r@example.org", password: "correct-horse-battery-1" });
  });

  it("shows the server's reason when the account cannot be created", async () => {
    mockFetch([signedOut, { match: "/api/auth/register", method: "POST", status: 409, body: { detail: "An account with this email already exists" } }]);
    open("/register");
    await userEvent.type(await screen.findByLabelText("Email"), "r@example.org");
    await userEvent.type(screen.getByLabelText("Password"), "correct-horse-battery-1");
    await userEvent.type(screen.getByLabelText("Confirm password"), "correct-horse-battery-1");
    await userEvent.click(screen.getByLabelText(/responsible scientific research/));
    await userEvent.click(screen.getByRole("button", { name: "Create account" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("An account with this email already exists");
  });
});

describe("product name", () => {
  it("is just DiskWise in the sign-in page and the workspace", async () => {
    mockFetch([signedOut]);
    open("/login");
    expect(await screen.findByRole("link", { name: "DiskWise" })).toBeInTheDocument();
    expect(document.body.textContent).not.toMatch(/\bAI\b/);
  });
});
