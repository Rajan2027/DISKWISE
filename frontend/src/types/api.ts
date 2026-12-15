export interface Page<T> { items: T[]; total: number; limit: number; offset: number }
export interface Dataset { id: number; name: string; description: string | null; source: "synthetic" | "observed" | "unknown"; provenance: string | null; created_at: string; n_images: number }
export interface ImageRec {
  id: number; dataset_id: number; original_filename: string; sha256: string; size_bytes: number; height: number; width: number;
  original_shape: number[]; layer_used: number | null; meta: Record<string, string | number | null>; warnings: string[]; uploaded_at: string;
}
export interface Job {
  id: number; kind: string; status: "queued" | "running" | "cancelling" | "cancelled" | "completed" | "failed"; dataset_id: number | null;
  params: Record<string, unknown>; progress: number; result: Record<string, unknown> | null; error: string | null;
  created_at: string; started_at: string | null; finished_at: string | null;
}
export interface UploadResult { filename: string; status: "stored" | "duplicate" | "rejected"; image_id: number | null; detail: string | null }
export type Scaling = "zscale" | "percentile" | "minmax" | "asinh";
export type Cmap = "gray" | "inferno" | "viridis" | "plasma" | "magma" | "cividis" | "turbo" | "hot" | "afmhot" | "gist_heat" | "bone" | "copper" | "cool" | "coolwarm" | "twilight";
export type Stretch = "linear" | "log" | "sqrt" | "asinh";

export interface Assignment { image_id: number; filename: string; label: number; probability: number; umap: number[] }
export interface ClusterInfo { id: number; label: number; size: number; annotation: string | null }
export interface ClusteringResults {
  clustering_run_id: number; config: Record<string, unknown>; metrics: Record<string, unknown>; metrics_note: string;
  stability: { pairwise_ari_mean: number; pairwise_ari_min: number; n_clusters_per_run: number[] } | null;
  pca_explained_variance?: number[];
  clusters: ClusterInfo[]; assignments: { total: number; limit: number; offset: number; items: Assignment[] };
}
export interface ClusterDetail { id: number; label: number; size: number; is_noise: boolean; annotation: string | null; members: { image_id: number; filename: string; probability: number }[] }

export interface Morphology {
  image_id: number; radius_unit: "arcsec" | "pixel"; intensity_unit: string; pixel_sum: number; peak: number; pixel_sum_note: string;
  center_yx: [number, number]; radial_profile: { r: number[]; intensity: (number | null)[] }; bright_region_count: number;
  candidates: { ring_candidates_r: number[]; gap_candidates: { r: number; depth: number }[]; note: string };
  parameters: Record<string, number | null>; warnings: string[];
}
export interface MorphParams { n_bins: number; inclination_deg?: number; pa_deg?: number; center_y?: number; center_x?: number; prominence_frac: number }

export interface PreRun { id: number; job_id: number; dataset_id: number; n_images: number; config: Record<string, unknown>; n_warnings: number; created_at: string }
export interface FeatRun { id: number; job_id: number; preprocessing_run_id: number; model_version_id: number; model_name?: string | null; dataset_id?: number | null; n_clustering_runs?: number; n_images: number; latent_dim: number; created_at: string }
export interface FeatureSummary { n_images: number; latent_dim: number; stats: { mean: number; std: number; min: number; max: number; per_dim_std_min: number; n_constant_dims: number }; preview: unknown[]; warnings?: string[] }
export interface ModelRec {
  dataset_id?: number | null;
  id: number; name: string; architecture: string; latent_dim: number; img_size: number; n_parameters: number; created_at: string;
  training_config: Record<string, unknown>; training_summary: { history?: { train_loss: number[]; val_loss: (number | null)[]; lr: number[] }; best_monitored_loss?: number; device?: string; seconds?: number; n_train?: number; n_val?: number; notes?: string[] };
}

export interface CheckItem { key: string; label: string; status: "completed" | "pending" | "not_implemented"; detail: string }
export interface ValRun { id: number; job_id: number; model_version_id: number; kind: string; params: Record<string, unknown>; created_at: string;
  results: { consistency: Record<string, unknown>; baseline_between_images_mean_cosine: number; n_images: number; note: string } }
export interface Preferences {
  viewer: { scaling: Scaling; colormap: Cmap };
  preprocessing: { preset: "legacy" | "notebook" | "flux_preserving"; target_size: number; fits_plane: number };
  training: { epochs: number; batch_size: number; learning_rate: number; weight_decay: number; latent_dim: number; validation_fraction: number; device: "auto" | "cpu" | "cuda" };
  clustering: { umap_components: 2 | 3; space: "umap" | "latent"; seed: number; selection: "eom" | "leaf"; stability_check: boolean };
}
export interface SettingsResponse { preferences: Preferences; customized: boolean; updated_at: string | null }
export interface HeaderCard { key: string; value: string; comment: string }
export interface WcsSummary { available: boolean; axes?: string[]; ctype?: string[]; cunit?: string[]; pixel_shape?: number[] | null }
export interface FitsHeader { image_id: number; header: HeaderCard[]; wcs: WcsSummary }
export interface SigmaClipped { sigma: number; maxiters: number; mean: number; median: number; std: number; n_kept: number; n_clipped: number }
export interface ImageStats { shape: number[]; finite_fraction: number; min: number; max: number; mean: number; median: number; std: number; mad: number; p01: number; p99: number; sigma_clipped?: SigmaClipped }
export interface ImageStatistics { image_id: number; statistics: ImageStats; metadata: Record<string, string | number | null>; warnings: string[] }
export interface PixelReadout { image_id: number; x: number; y: number; value: number | null; unit: string | null; world: { ra_deg: number; dec_deg: number } | null; neighbourhood?: Neighbourhood }
export interface QualityDiagnostics {
  shape: number[]; masked_pixels: number; masked_fraction: number; saturation_threshold: number | null;
  noise: { median: number; mad: number; noise_sigma: number; valid_pixels: number }; background: { background: number; method: string; valid_pixels: number };
}
export interface ImageQuality { image_id: number; diagnostics: QualityDiagnostics; warnings: string[] }
export interface ClusterProfile { label: number; cluster_id: number | null; n: number; mean: (number | null)[]; std: (number | null)[] }
export interface ClusterProfiles { job_id: number; bins: number; radius: (number | null)[]; radius_unit: string; clusters: ClusterProfile[]; note: string }
export interface HeldoutStats { n: number; mean: number; median: number; p90: number }
/** `results` of a ValRun whose kind is "heldout". */
export interface HeldoutResults { train: HeldoutStats; heldout: HeldoutStats; mean_ratio: number | null; training_preprocessing_run_id: number; n_overlapping_with_training: number; note: string }
export interface ExternalMetrics { pattern: string; n_reference_groups: number; ari: number; nmi: number; purity: number; note: string; validation_run_id?: number; job_id?: number }
export interface ClusterRunRow { id: number; job_id: number; feature_extraction_id: number; created_at: string; n_clusters: number; noise_fraction: number;
  silhouette: number | null; davies_bouldin: number | null; space: string; seed: number; min_cluster_size: number; stability_ari_mean: number | null }

export interface PreInfo {
  image_id: number; preset: string; parameters: Record<string, unknown>; scale_factor: number | null; steps: string[]; warnings: string[];
  raw: { shape: number[]; min: number; max: number; mean: number; nonfinite_fraction: number; unit: string | null };
  processed: { shape: number[]; min: number; max: number; mean: number; nonzero_fraction: number };
}


export interface InferenceResponse {
  clustering_job_id: number; model_version_id: number; n_files: number; prediction_method: string;
  scientific_caution: string; results: { filename: string; cluster: number; cluster_label: string; membership_strength: number;
    umap: number[]; morphology: Record<string, number | null>; morphology_units_note: string;
    radial_profile: { radius_pixel: number[]; intensity: (number | null)[] };
    ring_gap_candidates: { ring_candidates_r: number[]; gap_candidates: { r: number; depth: number }[]; note: string }; warnings: string[] }[];
}

export interface ClusterMorphologySummary {
  cluster_id: number; label: number; n_images: number;
  features: Record<string, { mean: number; std: number; median: number } | null>;
  feature_units_note: string;
  radial_profile: { radius_normalized: number[]; mean: (number | null)[]; std: (number | null)[] };
  interpretation_note: string;
}

export interface Measurements {
  job_id: number; n: number; image_ids: number[]; filenames: (string | null)[]; labels: number[]; probabilities: number[];
  umap: number[][]; features: Record<string, (number | null)[]>; units_note: string; note: string;
}
export interface CondensedNode { id: number; parent: number | null; x: number; size: number; lambda_birth: number; lambda_death: number; selected: boolean; children: number[] }
export interface CondensedTree { root: number | null; nodes: CondensedNode[]; n_points: number; lambda_note: string }
export interface PixelStats {
  preprocessing_run_id: number; n: number; filenames: (string | null)[]; mean: number[]; std: number[]; peak: number[];
  summary: Record<string, { mean: number; std: number; min: number; max: number }>; note: string;
}

export interface Neighbourhood { half_width: number; x_range: number[]; y_range: number[]; values: (number | null)[][]; n_finite: number; statistics: { mean: number; std: number; min: number; max: number } | null }
export interface ImageHistogram {
  image_id: number; edges: number[]; counts: number[]; n_finite: number; n_below_range: number; n_above_range: number;
  range: number[]; min: number; max: number; limits: Record<string, number[]>; unit: string | null;
}
export interface RegionStats {
  n_pixels: number; n_finite: number; min: number; max: number; mean: number; median: number; std: number; sum: number; sigma_clipped: SigmaClipped;
}
export interface RegionResult { image_id: number; box: Box; statistics: RegionStats; unit: string | null; pixel_scale_arcsec: number | null }
export interface Box { x0: number; y0: number; x1: number; y1: number }
