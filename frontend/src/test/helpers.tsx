import { type ReactElement } from "react";
import { MemoryRouter } from "react-router-dom";
import { render } from "@testing-library/react";
import { vi } from "vitest";

type Handler = unknown | ((url: string, init?: RequestInit) => unknown);
export interface Route { match: string | RegExp; method?: string; status?: number; body?: Handler }

/** Stub fetch with route table; unmatched calls fail loudly so tests cannot pass by accident. */
export function mockFetch(routes: Route[]) {
  const calls: { url: string; method: string; body?: string }[] = [];
  vi.stubGlobal("fetch", vi.fn(async (url: string, init?: RequestInit) => {
    const method = (init?.method ?? "GET").toUpperCase();
    calls.push({ url, method, body: init?.body as string | undefined });
    const r = routes.find((x) => (x.method ?? "GET") === method && (typeof x.match === "string" ? url.includes(x.match) : x.match.test(url)));
    if (!r) throw new Error(`Unmocked fetch: ${method} ${url}`);
    const body = typeof r.body === "function" ? (r.body as (u: string, i?: RequestInit) => unknown)(url, init) : r.body;
    const status = r.status ?? 200;
    return { ok: status < 400, status, statusText: "err", json: async () => body } as Response;
  }));
  return calls;
}

export const renderAt = (ui: ReactElement, path = "/") => render(<MemoryRouter initialEntries={[path]}>{ui}</MemoryRouter>);
export const page = (items: unknown[]) => ({ items, total: items.length, limit: 50, offset: 0 });
export const dataset = (o = {}) => ({ id: 1, name: "synth", description: null, source: "synthetic", provenance: null, created_at: "2026-11-01T00:00:00Z", n_images: 3, ...o });
export const job = (o = {}) => ({ id: 1, kind: "clustering", status: "completed", dataset_id: null, params: {}, progress: 1, result: null, error: null, created_at: "2026-11-01T00:00:00Z", started_at: null, finished_at: null, ...o });
