import type { ClusterProfiles, SettingsResponse, Preferences, ExternalMetrics, FitsHeader, ImageQuality, ImageStatistics, PixelReadout, FeatureSummary, PreInfo, CheckItem, ClusterRunRow, ValRun, FeatRun, ModelRec, PreRun, MorphParams, Morphology, ClusterDetail, ClusteringResults, Dataset, ImageRec, Job, Page, UploadResult, InferenceResponse, ClusterMorphologySummary } from "../types/api";

import type { Box, ImageHistogram, Measurements, CondensedTree, PixelStats, RegionResult } from "../types/api";

export class ApiError extends Error {
  constructor(public status: number, message: string) { super(message); }
}

export interface SessionUser { id: number; email: string; role: "researcher" | "admin" }
let refreshInFlight: Promise<SessionUser | null> | null = null;

/** Single-flight refresh prevents concurrent 401 responses from rotating one cookie twice. */
export function refreshAuthSession(): Promise<SessionUser | null> {
  if (!refreshInFlight) {
    refreshInFlight = fetch("/api/auth/refresh", { method: "POST", credentials: "include" })
      .then(async (response) => {
        if (!response.ok) { window.dispatchEvent(new Event("diskwise:auth-expired")); return null; }
        return await response.json() as SessionUser;
      })
      .catch(() => null)
      .finally(() => { refreshInFlight = null; });
  }
  return refreshInFlight;
}

async function req<T>(path: string, init?: RequestInit): Promise<T> {
  const requestInit: RequestInit = { ...init, credentials: "include" };
  let res = await fetch(path, requestInit);
  if (res.status === 401 && !path.startsWith("/api/auth/")) {
    const refreshed = await refreshAuthSession();
    if (refreshed) res = await fetch(path, requestInit);
  }
  if (!res.ok) {
    let msg = res.statusText;
    try { const b = await res.json(); msg = typeof b.detail === "string" ? b.detail : JSON.stringify(b.detail); } catch { /* keep statusText */ }
    throw new ApiError(res.status, msg);
  }
  return res.status === 204 ? (undefined as T) : res.json();
}
const json = (method: string, body: unknown): RequestInit => ({ method, headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });

export const api = {
  settings: () => req<SettingsResponse>("/api/settings"),
  saveSettings: (p: Preferences) => req<SettingsResponse>("/api/settings", json("PUT", p)),
  resetSettings: () => req<SettingsResponse>("/api/settings", { method: "DELETE" }),
  changePassword: (current_password: string, new_password: string) => req<{ sessions_signed_out: number }>("/api/auth/change-password", json("POST", { current_password, new_password })),
  resetPassword: (email: string, recovery_code: string, new_password: string) => req<{ recovery_codes_left: number }>("/api/auth/password-reset", json("POST", { email, recovery_code, new_password })),
  recoveryStatus: () => req<{ remaining: number; total: number; generated_at: string | null }>("/api/auth/recovery-codes"),
  generateRecoveryCodes: (password: string) => req<{ recovery_codes: string[] }>("/api/auth/recovery-codes", json("POST", { password })),
  sessions: () => req<SessionRecord[]>("/api/auth/sessions"),
  revokeSession: (id: number) => req<void>(`/api/auth/sessions/${id}`, { method: "DELETE" }),
  auditEvents: () => req<Page<AuditRecord>>("/api/auth/audit-events?limit=50"),
  datasets: (q = "", limit = 50, offset = 0) => req<Page<Dataset>>(`/api/datasets?limit=${limit}&offset=${offset}&q=${encodeURIComponent(q)}`),
  dataset: (id: number) => req<Dataset>(`/api/datasets/${id}`),
  createDataset: (b: { name: string; description?: string; source: string; provenance?: string }) => req<Dataset>("/api/datasets", json("POST", b)),
  deleteDataset: (id: number) => req<void>(`/api/datasets/${id}`, { method: "DELETE" }),
  images: (id: number, q = "", limit = 50, offset = 0) => req<Page<ImageRec>>(`/api/datasets/${id}/images?limit=${limit}&offset=${offset}&q=${encodeURIComponent(q)}`),
  image: (id: number) => req<ImageRec>(`/api/images/${id}`),
  imageHeader: (id: number) => req<FitsHeader>(`/api/images/${id}/header`),
  imageStatistics: (id: number) => req<ImageStatistics>(`/api/images/${id}/statistics`),
  imagePixel: (id: number, x: number, y: number) => req<PixelReadout>(`/api/images/${id}/pixel?x=${x}&y=${y}`),
  imageQuality: (id: number, saturation?: number) => req<ImageQuality>(`/api/images/${id}/quality${saturation === undefined ? "" : `?saturation=${saturation}`}`),
  jobs: (status?: string, limit = 50) => req<Page<Job>>(`/api/jobs?limit=${limit}${status ? `&status=${status}` : ""}`),
  startPreprocessing: (dataset_id: number, preset: string, target_size: number, layer = 0) => req<Job>("/api/preprocessing/run", json("POST", { dataset_id, preset, target_size, layer })),
  /** Goes through req() so an expired access token is refreshed transparently. */
  jobsList: (kind = "", status = "", limit = 100, offset = 0) => { const q = new URLSearchParams({ limit: String(limit), offset: String(offset) }); if (kind) q.set("kind", kind); if (status) q.set("status", status); return req<Page<Job>>(`/api/jobs?${q}`); },
  clusteringRuns: () => req<Page<Job>>("/api/jobs?kind=clustering&status=completed&limit=100"),
  clusteringResults: (job: number) => req<ClusteringResults>(`/api/clustering/${job}/results?limit=1000`),
  cluster: (id: number) => req<ClusterDetail>(`/api/clusters/${id}`),
  annotate: (id: number, annotation: string | null) => req<{ id: number; annotation: string | null }>(`/api/clusters/${id}`, json("PATCH", { annotation })),
  meanImageUrl: (id: number, cmap = "inferno") => `/api/clusters/${id}/mean-image?cmap=${cmap}&size=256`,
  medianImageUrl: (id: number, cmap = "inferno") => `/api/clusters/${id}/median-image?cmap=${cmap}&size=256`,
  medoidImageUrl: (id: number, cmap = "inferno") => `/api/clusters/${id}/medoid-image?cmap=${cmap}&size=256`,
  compareClusters: (ids: number[]) => req<ClusterComparison>(`/api/clusters/compare?${ids.map((id) => `cluster_ids=${id}`).join("&")}`),
  measurements: (job: number) => req<Measurements>(`/api/clustering/${job}/measurements`),
  condensedTree: (job: number) => req<CondensedTree>(`/api/clustering/${job}/condensed-tree`),
  clusteringStateUrl: (job: number) => `/api/clustering/${job}/state`,
  pixelStats: (run: number) => req<PixelStats>(`/api/preprocessing-runs/${run}/pixel-statistics`),
  sampleGridUrl: (run: number, n = 16, seed = 0) => `/api/preprocessing-runs/${run}/sample-grid?n=${n}&seed=${seed}`,
  reconstructionUrl: (model: number, run: number, n = 6, seed = 0) => `/api/models/${model}/reconstruction?preprocessing_run_id=${run}&n=${n}&seed=${seed}`,
  checkpointUrl: (model: number) => `/api/models/${model}/checkpoint`,
  clusterProfiles: (job: number) => req<ClusterProfiles>(`/api/clustering/${job}/radial-profiles`),
  clusterMorphology: (id: number) => req<ClusterMorphologySummary>(`/api/clusters/${id}/morphology-summary`),
  morphology: (id: number, p: MorphParams) => {
    const q = new URLSearchParams();
    Object.entries(p).forEach(([k, v]) => v !== undefined && !Number.isNaN(v) && q.set(k, String(v)));
    return req<Morphology>(`/api/images/${id}/morphology?${q}`);
  },
  job: (id: number) => req<Job>(`/api/jobs/${id}`),
  preRuns: () => req<PreRun[]>("/api/preprocessing-runs"),
  featRuns: () => req<FeatRun[]>("/api/features"),
  models: () => req<Page<ModelRec>>("/api/models?limit=100"),
  startTraining: (b: Record<string, unknown>) => req<Job>("/api/training/start", json("POST", b)),
  cancelJob: (id: number) => req<Job>(`/api/jobs/${id}/cancel`, { method: "POST" }),
  renameModel: (id: number, name: string) => req<ModelRec>(`/api/models/${id}`, json("PATCH", { name })),
  deleteModel: (id: number) => req<void>(`/api/models/${id}`, { method: "DELETE" }),
  deleteFeature: (id: number) => req<void>(`/api/features/${id}`, { method: "DELETE" }),
  featureSummary: (jobId: number) => req<FeatureSummary>(`/api/features/${jobId}`),
  featureCsvHref: (jobId: number) => `/api/features/${jobId}/csv`,
  cancelTraining: (id: number) => req<Job>(`/api/training/${id}/cancel`, { method: "POST" }),
  startExtraction: (preprocessing_run_id: number, model_version_id: number) => req<Job>("/api/features/extract", json("POST", { preprocessing_run_id, model_version_id })),
  startClustering: (b: Record<string, unknown>) => req<Job>("/api/clustering/run", json("POST", b)),
  checklist: () => req<CheckItem[]>("/api/validation/checklist"),
  validationResults: () => req<ValRun[]>("/api/validation/results"),
  clusterRuns: () => req<ClusterRunRow[]>("/api/clustering"),
  startHeldout: (b: { model_version_id: number; preprocessing_run_id: number; max_images: number }) => req<Job>("/api/validation/heldout", json("POST", b)),
  /** Computes the comparison and stores it with its pattern (so the validation checklist can show it was done). */
  recordExternal: (jobId: number, pattern: string) => req<ExternalMetrics>("/api/validation/external", json("POST", { clustering_job_id: jobId, pattern })),
  startValidation: (b: Record<string, unknown>) => req<Job>("/api/validation/run", json("POST", b)),
  rerunJob: (id: number) => req<Job>(`/api/jobs/${id}/rerun`, { method: "POST" }),
  deleteJob: (id: number) => req<void>(`/api/jobs/${id}`, { method: "DELETE" }),
  reportUrl: (job: number, format: string) => `/api/analysis/${job}/report?format=${format}`,
  async predictFiles(clusteringJobId: number, files: File[]): Promise<InferenceResponse> {
    const send = () => { const fd = new FormData(); files.forEach((f) => fd.append("files", f));
      return fetch(`/api/inference/predict?clustering_job_id=${clusteringJobId}`, { method: "POST", body: fd, credentials: "include" }); };
    let response = await send();
    if (response.status === 401 && await refreshAuthSession()) response = await send();
    if (!response.ok) { let message = response.statusText; try { const body = await response.json(); message = body.detail ?? message; } catch { /* keep status */ } throw new ApiError(response.status, String(message)); }
    return await response.json() as InferenceResponse;
  },
  startSensitivity: (feature_extraction_id: number, min_cluster_sizes: number[]) => req<Job>("/api/validation/sensitivity", json("POST", { feature_extraction_id, min_cluster_sizes })),
  preprocessInfo: (id: number, preset: string, size: number) => req<PreInfo>(`/api/images/${id}/preprocess-info?preset=${preset}&target_size=${size}`),
  processedUrl: (id: number, preset: string, size: number, cmap = "inferno") => `/api/images/${id}/processed?preset=${preset}&target_size=${size}&cmap=${cmap}`,
  augmentUrl: (id: number, q: Record<string, string | number>) => `/api/images/${id}/augment-preview?${new URLSearchParams(Object.entries(q).map(([k, v]) => [k, String(v)]))}`,
  previewUrl: (id: number, scaling: string, cmap: string, size = 1024, opts: { stretch?: string; vmin?: number; vmax?: number } = {}) =>
    `/api/images/${id}/preview?scaling=${scaling}&cmap=${cmap}&size=${size}${opts.stretch ? `&stretch=${opts.stretch}` : ""}${opts.vmin !== undefined && opts.vmax !== undefined ? `&vmin=${opts.vmin}&vmax=${opts.vmax}` : ""}`,
  imageHistogram: (id: number, bins = 128) => req<ImageHistogram>(`/api/images/${id}/histogram?bins=${bins}`),
  imageRegion: (id: number, b: Box) => req<RegionResult>(`/api/images/${id}/region?x0=${b.x0}&y0=${b.y0}&x1=${b.x1}&y1=${b.y1}`),
  downloadUrl: (id: number) => `/api/images/${id}/download`,
  /** XHR so we can report real upload progress (fetch cannot). */
  upload(datasetId: number, files: File[], onProgress: (f: number) => void): Promise<UploadResult[]> {
    return new Promise((resolve, reject) => {
      const send = (retried = false) => {
        const fd = new FormData();
        files.forEach((f) => fd.append("files", f));
        const xhr = new XMLHttpRequest();
        xhr.open("POST", `/api/datasets/${datasetId}/upload`);
        xhr.withCredentials = true;
        xhr.upload.onprogress = (e) => e.lengthComputable && onProgress(e.loaded / e.total);
        xhr.onload = async () => {
          if (xhr.status === 401 && !retried) {
            const refreshed = await refreshAuthSession();
            if (refreshed) { send(true); return; }
          }
          try {
            const b = JSON.parse(xhr.responseText);
            xhr.status < 300 ? resolve(b.results) : reject(new ApiError(xhr.status, typeof b.detail === "string" ? b.detail : "Upload failed"));
          } catch { reject(new ApiError(xhr.status, "Unreadable server response")); }
        };
        xhr.onerror = () => reject(new ApiError(0, "Network error: is the backend running?"));
        xhr.send(fd);
      };
      send();
    });
  },
};


export interface ClusterComparison {
  clusters: { cluster_id: number; label: number; n_images: number; features: Record<string, { n: number; mean: number; median: number; std: number } | null> }[];
  differences: Record<string, { mean_difference: number; standardized_mean_difference: number | null } | null>;
  note: string;
}

export interface SessionRecord { id: number; created_at: string; expires_at: string; user_agent: string | null; current: boolean }
export interface AuditRecord { id: number; action: string; detail: Record<string, unknown>; created_at: string }
