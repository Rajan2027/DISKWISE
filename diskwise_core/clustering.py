"""PCA -> UMAP -> HDBSCAN with recorded parameters, plus honest metrics."""
from __future__ import annotations

from dataclasses import asdict, dataclass

import numpy as np
from sklearn.decomposition import PCA
from sklearn.metrics import (adjusted_rand_score, calinski_harabasz_score, davies_bouldin_score,
                             normalized_mutual_info_score, silhouette_score)
from sklearn.preprocessing import normalize


@dataclass(frozen=True)
class ClusterConfig:
    pca_components: int = 50
    umap_n_neighbors: int | None = None   # None -> max(5, min(30, N // 5)) as in notebook
    umap_min_dist: float = 0.05
    umap_metric: str = "cosine"
    umap_n_components: int = 2
    min_cluster_size: int | None = None   # None -> max(3, N // 15)
    min_samples: int | None = None        # None -> max(2, min_cluster_size // 2)
    selection_method: str = "eom"
    cluster_space: str = "umap"           # umap (legacy) | latent (PCA space)
    seed: int = 42


def resolve(cfg: ClusterConfig, n: int) -> ClusterConfig:
    nn = cfg.umap_n_neighbors or max(5, min(30, n // 5))
    mcs = cfg.min_cluster_size or max(3, n // 15)
    ms = cfg.min_samples or max(2, mcs // 2)
    return ClusterConfig(**{**asdict(cfg), "umap_n_neighbors": nn, "min_cluster_size": mcs, "min_samples": ms})


def run_pca(latents: np.ndarray, n_components: int, seed: int):
    z = normalize(latents, norm="l2")
    k = min(n_components, z.shape[0] - 1, z.shape[1])
    pca = PCA(n_components=k, random_state=seed)
    return pca.fit_transform(z), pca


def run_clustering(latents: np.ndarray, cfg: ClusterConfig | None = None) -> dict:
    import hdbscan
    import umap

    cfg = resolve(cfg or ClusterConfig(), len(latents))
    emb_pca, pca = run_pca(latents, cfg.pca_components, cfg.seed)
    reducer = umap.UMAP(n_components=cfg.umap_n_components, n_neighbors=cfg.umap_n_neighbors,
                        min_dist=cfg.umap_min_dist, metric=cfg.umap_metric, random_state=cfg.seed, n_jobs=1, compatibility_layout=True)
    emb = reducer.fit_transform(emb_pca)
    space = emb if cfg.cluster_space == "umap" else emb_pca
    clusterer = hdbscan.HDBSCAN(min_cluster_size=cfg.min_cluster_size, min_samples=cfg.min_samples,
                                cluster_selection_method=cfg.selection_method, prediction_data=True)
    labels = clusterer.fit_predict(space)
    return {"config": asdict(cfg), "embedding": emb, "pca_embedding": emb_pca, "labels": labels,
            "probabilities": clusterer.probabilities_, "pca_explained_variance": pca.explained_variance_ratio_,
            "metrics": internal_metrics(space, labels, cfg.cluster_space),
            "models": {"pca": pca, "umap": reducer, "hdbscan": clusterer}}


def internal_metrics(x: np.ndarray, labels: np.ndarray, space: str) -> dict:
    """Internal metrics. They measure geometric separation in `space`, NOT accuracy
    and NOT physical correctness. Computed on non-noise points only."""
    mask = labels >= 0
    k = len(set(labels[mask]))
    out = {"space": space, "n_clusters": k, "n_noise": int((~mask).sum()),
           "noise_fraction": float((~mask).mean()),
           "cluster_sizes": {int(c): int((labels == c).sum()) for c in sorted(set(labels))},
           "silhouette": None, "davies_bouldin": None, "calinski_harabasz": None,
           "note": "Internal metrics; computed on the same space that was clustered."}
    if k >= 2 and mask.sum() > k:
        out["silhouette"] = float(silhouette_score(x[mask], labels[mask]))
        out["davies_bouldin"] = float(davies_bouldin_score(x[mask], labels[mask]))
        out["calinski_harabasz"] = float(calinski_harabasz_score(x[mask], labels[mask]))
    else:
        out["note"] += " Fewer than 2 clusters: metrics undefined."
    return out


def external_metrics(labels: np.ndarray, reference: np.ndarray) -> dict:
    """Compare with independent reference labels (never used for training)."""
    labels, reference = np.asarray(labels), np.asarray(reference)
    purity = 0.0
    for c in set(labels):
        _, counts = np.unique(reference[labels == c], return_counts=True)
        purity += counts.max()
    return {"ari": float(adjusted_rand_score(reference, labels)),
            "nmi": float(normalized_mutual_info_score(reference, labels)),
            "purity": float(purity / len(labels))}


def clustering_stability(latents: np.ndarray, cfg: ClusterConfig | None = None,
                         seeds=(0, 1, 2, 3, 4)) -> dict:
    """Re-run UMAP+HDBSCAN with different seeds; report pairwise ARI of the labelings."""
    cfg = cfg or ClusterConfig()
    runs = [run_clustering(latents, ClusterConfig(**{**asdict(cfg), "seed": s}))["labels"] for s in seeds]
    aris = [adjusted_rand_score(runs[i], runs[j]) for i in range(len(runs)) for j in range(i + 1, len(runs))]
    return {"seeds": list(seeds), "n_clusters_per_run": [len(set(r[r >= 0])) for r in runs],
            "pairwise_ari_mean": float(np.mean(aris)), "pairwise_ari_min": float(np.min(aris))}


def hdbscan_sweep(latents: np.ndarray, cfg: ClusterConfig | None = None, min_cluster_sizes=(3, 5, 8, 12),
                  min_samples_list=None) -> dict:
    """Sensitivity of HDBSCAN to its parameters on ONE fixed PCA/UMAP embedding.

    Each setting is compared with the baseline (the config's own resolved parameters) via ARI.
    Low ARI or a changing cluster count means the clustering is parameter-dependent."""
    import hdbscan
    import umap

    cfg = resolve(cfg or ClusterConfig(), len(latents))
    n = len(latents)
    emb_pca, _ = run_pca(latents, cfg.pca_components, cfg.seed)
    emb = umap.UMAP(n_components=cfg.umap_n_components, n_neighbors=cfg.umap_n_neighbors, min_dist=cfg.umap_min_dist,
                    metric=cfg.umap_metric, random_state=cfg.seed, n_jobs=1, compatibility_layout=True).fit_transform(emb_pca)
    space = emb if cfg.cluster_space == "umap" else emb_pca

    def fit(mcs, ms):
        return hdbscan.HDBSCAN(min_cluster_size=mcs, min_samples=ms, cluster_selection_method=cfg.selection_method).fit_predict(space)

    base = fit(cfg.min_cluster_size, cfg.min_samples)
    rows = []
    for mcs in min_cluster_sizes:
        if not 2 <= mcs < n:
            raise ValueError(f"min_cluster_size {mcs} must be between 2 and {n - 1}")
        for ms in (min_samples_list or [None]):
            ms_eff = ms or max(2, mcs // 2)
            lab = fit(mcs, ms_eff)
            m = internal_metrics(space, lab, cfg.cluster_space)
            rows.append({"min_cluster_size": mcs, "min_samples": ms_eff, "n_clusters": m["n_clusters"],
                         "noise_fraction": m["noise_fraction"], "silhouette": m["silhouette"],
                         "ari_vs_baseline": float(adjusted_rand_score(base, lab))})
    bm = internal_metrics(space, base, cfg.cluster_space)
    return {"baseline": {"min_cluster_size": cfg.min_cluster_size, "min_samples": cfg.min_samples, "n_clusters": bm["n_clusters"],
                         "noise_fraction": bm["noise_fraction"]}, "rows": rows, "seed": cfg.seed,
            "note": "Fixed embedding; only HDBSCAN parameters vary. ARI near 1 across settings suggests parameter-robust grouping."}
