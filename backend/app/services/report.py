"""Scientific report assembly and rendering. Every number comes from stored results of one clustering run."""
from __future__ import annotations

import csv
import html
import io
import textwrap
from datetime import datetime, timezone

import numpy as np
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import (ClusterAssignment, ClusteringRun, Dataset, FeatureExtraction, Image, Job, ModelVersion,
                      PreprocessingRun, ValidationRun)
from ..workers.jobs import versions

LIMITATIONS_BASE = [
    "Clusters are groupings of learned image features. They are not detections: a ring, gap, spiral or cluster is never evidence that a planet exists.",
    "Silhouette, Davies-Bouldin and Calinski-Harabasz are internal measures in the clustered space. They are not accuracy and do not show physical meaning.",
    "UMAP is a visualization/dimensionality-reduction tool; distances in the plot are not a proof of physical similarity.",
    "Cluster interpretations are researcher-entered annotations only; none are generated automatically.",
    "Learned features may encode viewing geometry (e.g. inclination) rather than intrinsic structure unless explicitly tested.",
]


def build_report(db: Session, job_id: int) -> dict | None:
    cr = db.scalar(select(ClusteringRun).where(ClusteringRun.job_id == job_id))
    if not cr:
        return None
    job = db.get(Job, job_id)
    fe = db.get(FeatureExtraction, cr.feature_extraction_id)
    pre = db.get(PreprocessingRun, fe.preprocessing_run_id)
    ds = db.get(Dataset, pre.dataset_id)
    mv = db.get(ModelVersion, fe.model_version_id)
    n_images = db.query(Image).filter(Image.dataset_id == ds.id).count()
    rows = db.execute(select(ClusterAssignment, Image.original_filename).join(Image, Image.id == ClusterAssignment.image_id)
                      .where(ClusterAssignment.clustering_run_id == cr.id).order_by(ClusterAssignment.image_id)).all()
    ann = {c.label: c.annotation for c in cr.clusters}
    val = [{"kind": v.kind, "params": v.params, "results": v.results} for v in
           db.scalars(select(ValidationRun).where(ValidationRun.model_version_id == mv.id))]
    limits = list(LIMITATIONS_BASE)
    if ds.source == "synthetic":
        limits.insert(0, "This dataset is synthetic. Results do not describe real observations.")
    if pre.config.get("normalization") == "zscale":
        limits.append("The preprocessing preset clips bright pixels and normalizes each image independently; absolute flux is not preserved.")
    if not val:
        limits.append("No robustness experiments (rotation/noise/brightness/resolution) have been run for this model.")
    if not (mv.training_summary or {}).get("n_val"):
        limits.append("The model was trained without a held-out validation split.")
    return {
        "generated_at": datetime.now(timezone.utc).isoformat(), "analysis_job_id": job_id,
        "software_versions": {**(job.software_versions or {}), "report_generator": versions()},
        "dataset": {"id": ds.id, "name": ds.name, "source": ds.source, "provenance": ds.provenance, "n_images_in_dataset": n_images, "description": ds.description},
        "preprocessing": {"run_id": pre.id, "config": pre.config, "n_images_processed": pre.n_images, "n_warnings": len(pre.warnings or [])},
        "model": {"id": mv.id, "name": mv.name, "architecture": mv.architecture, "latent_dim": mv.latent_dim, "img_size": mv.img_size,
                  "n_parameters": mv.n_parameters, "training_config": mv.training_config, "training_summary": {k: v for k, v in (mv.training_summary or {}).items() if k != "history"}},
        "feature_extraction": {"id": fe.id, "n_images": fe.n_images, "latent_dim": fe.latent_dim},
        "pca": {"explained_variance_ratio_first10": cr.pca_explained_variance[:10], "n_components": len(cr.pca_explained_variance),
                "cumulative_variance": float(np.sum(cr.pca_explained_variance)) if cr.pca_explained_variance else None},
        "clustering": {"run_id": cr.id, "config": cr.config, "metrics": cr.metrics, "stability": cr.stability},
        "clusters": [{"label": c.label, "size": c.size, "annotation": c.annotation} for c in cr.clusters],
        "assignments": [{"image_id": a.image_id, "filename": n, "cluster": a.label, "probability": a.probability,
                         "umap": [a.umap_x, a.umap_y] + ([a.umap_z] if a.umap_z is not None else []), "cluster_annotation": ann.get(a.label)} for a, n in rows],
        "validation_experiments": val,
        "morphology": "Per-image morphology measurements are not included; request them per image via the morphology endpoint.",
        "limitations": limits,
    }


def _csv_safe(v):
    s = "" if v is None else str(v)
    return "'" + s if s[:1] in ("=", "+", "-", "@", "\t", "\r") else s     # block spreadsheet formula injection


def to_csv(rep: dict) -> str:
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["image_id", "filename", "cluster", "membership_probability", "umap_1", "umap_2", "cluster_annotation"])
    for a in rep["assignments"]:
        w.writerow([a["image_id"], _csv_safe(a["filename"]), a["cluster"], f"{a['probability']:.6g}", f"{a['umap'][0]:.6g}", f"{a['umap'][1]:.6g}", _csv_safe(a["cluster_annotation"])])
    return buf.getvalue()


def umap_png(rep: dict) -> bytes:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    fig = _umap_figure(rep, plt)
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=130, bbox_inches="tight")
    plt.close(fig)
    return buf.getvalue()


def _umap_figure(rep, plt):
    pal = ["#E63946", "#457B9D", "#2A9D8F", "#E9C46A", "#F4A261", "#A8DADC", "#8338EC", "#FB5607", "#FFBE0B", "#3A86FF"]
    fig, ax = plt.subplots(figsize=(7, 5.5))
    for lab in sorted({a["cluster"] for a in rep["assignments"]}):
        pts = [a for a in rep["assignments"] if a["cluster"] == lab]
        ax.scatter([p["umap"][0] for p in pts], [p["umap"][1] for p in pts], s=22, alpha=0.85,
                   c="#888888" if lab < 0 else pal[lab % len(pal)], label=f"{'Noise' if lab < 0 else 'Cluster ' + str(lab)} (n={len(pts)})")
    ax.set_xlabel("UMAP-1"); ax.set_ylabel("UMAP-2"); ax.legend(fontsize=8)
    ax.set_title("UMAP projection (visualization only)")
    return fig


def to_html(rep: dict) -> str:
    import base64
    e = html.escape
    png = base64.b64encode(umap_png(rep)).decode()
    m = rep["clustering"]["metrics"]
    rows = "".join(f"<tr><td>{c['label'] if c['label'] >= 0 else 'Noise'}</td><td>{c['size']}</td><td>{e(c['annotation'] or '')}</td></tr>" for c in rep["clusters"])
    lim = "".join(f"<li>{e(x)}</li>" for x in rep["limitations"])
    cfg = e(str(rep["clustering"]["config"]))
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8"><title>DISKWISE report</title>
<style>body{{font-family:system-ui,sans-serif;max-width:860px;margin:2rem auto;padding:0 1rem;color:#1a2233}}table{{border-collapse:collapse}}td,th{{border:1px solid #ccd;padding:4px 8px}}code{{font-size:.85em}}</style></head><body>
<h1>DISKWISE analysis report</h1><p>Generated {e(rep['generated_at'])} · analysis job #{rep['analysis_job_id']}</p>
<h2>Dataset</h2><p>{e(rep['dataset']['name'])} ({e(rep['dataset']['source'])}), {rep['dataset']['n_images_in_dataset']} images. Provenance: {e(rep['dataset']['provenance'] or 'not recorded')}</p>
<h2>Pipeline</h2><p>Preprocessing: <code>{e(str(rep['preprocessing']['config']))}</code><br>Model: {e(rep['model']['name'])} ({e(rep['model']['architecture'])}, latent {rep['model']['latent_dim']}, {rep['model']['n_parameters']:,} parameters)<br>
Clustering parameters: <code>{cfg}</code></p>
<h2>Results</h2><p>{m.get('n_clusters')} clusters, {m.get('n_noise')} noise points. Silhouette: {m.get('silhouette')}; Davies-Bouldin: {m.get('davies_bouldin')} (internal measures, not accuracy).</p>
<img alt="UMAP projection" src="data:image/png;base64,{png}" style="max-width:100%"><table><tr><th>Cluster</th><th>Size</th><th>Researcher annotation</th></tr>{rows}</table>
<h2>Limitations</h2><ul>{lim}</ul><h2>Software</h2><p><code>{e(str(rep['software_versions']))}</code></p></body></html>"""


def to_pdf(rep: dict) -> bytes:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.backends.backend_pdf import PdfPages
    m = rep["clustering"]["metrics"]
    lines = [f"DISKWISE analysis report - job #{rep['analysis_job_id']}", f"Generated: {rep['generated_at']}", "",
             f"Dataset: {rep['dataset']['name']} ({rep['dataset']['source']}), {rep['dataset']['n_images_in_dataset']} images",
             f"Provenance: {rep['dataset']['provenance'] or 'not recorded'}", "",
             f"Model: {rep['model']['name']} | latent {rep['model']['latent_dim']} | {rep['model']['n_parameters']:,} parameters",
             f"Preprocessing: {rep['preprocessing']['config']}", f"Clustering: {rep['clustering']['config']}", "",
             f"Clusters: {m.get('n_clusters')}  Noise: {m.get('n_noise')}  Silhouette: {m.get('silhouette')}  Davies-Bouldin: {m.get('davies_bouldin')}",
             "(Internal measures; not accuracy.)", ""]
    for c in rep["clusters"]:
        lines.append(f"  {'Noise' if c['label'] < 0 else 'Cluster ' + str(c['label'])}: {c['size']} images  note: {c['annotation'] or '-'}")
    lines += ["", "Limitations:"] + [f"- {x}" for x in rep["limitations"]] + ["", f"Software: {rep['software_versions']}"]
    buf = io.BytesIO()
    with PdfPages(buf) as pdf:
        fig = plt.figure(figsize=(8.5, 11)); fig.text(0.07, 0.95, "\n".join(textwrap.fill(l, 100, subsequent_indent="    ") for l in lines), va="top", fontsize=7.5, family="monospace")
        pdf.savefig(fig); plt.close(fig)
        fig = _umap_figure(rep, plt); pdf.savefig(fig); plt.close(fig)
    return buf.getvalue()
