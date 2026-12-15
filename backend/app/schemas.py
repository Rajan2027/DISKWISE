from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


class ORM(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class DatasetCreate(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=5000)
    source: Literal["synthetic", "observed", "unknown"] = "unknown"
    provenance: str | None = Field(default=None, max_length=5000)


class DatasetOut(ORM):
    id: int
    name: str
    description: str | None
    source: str
    provenance: str | None
    created_at: datetime
    n_images: int = 0


class ImageOut(ORM):
    id: int
    dataset_id: int
    original_filename: str
    sha256: str
    size_bytes: int
    height: int
    width: int
    original_shape: list
    layer_used: int | None
    meta: dict
    warnings: list
    uploaded_at: datetime


class UploadFileResult(BaseModel):
    filename: str
    status: Literal["stored", "duplicate", "rejected"]
    image_id: int | None = None
    detail: str | None = None


class UploadResponse(BaseModel):
    dataset_id: int
    results: list[UploadFileResult]


class Page(BaseModel):
    items: list
    total: int
    limit: int
    offset: int


class PreprocessRequest(BaseModel):
    dataset_id: int
    preset: Literal["legacy", "notebook", "flux_preserving"] = "legacy"
    target_size: int = Field(default=128, ge=16, le=512, multiple_of=16)
    layer: int = Field(default=0, ge=0, le=16)


class JobOut(ORM):
    id: int
    kind: str
    status: str
    dataset_id: int | None
    params: dict
    progress: float
    result: dict | None
    error: str | None
    software_versions: dict
    created_at: datetime
    started_at: datetime | None
    finished_at: datetime | None


class TrainRequest(BaseModel):
    preprocessing_run_id: int
    model_name: str = Field(min_length=1, max_length=200)
    epochs: int = Field(default=80, ge=1, le=500)
    batch_size: int = Field(default=32, ge=1, le=256)
    lr: float = Field(default=3e-4, gt=0, le=1)
    weight_decay: float = Field(default=1e-4, ge=0, le=1)
    latent_dim: int = Field(default=128, ge=2, le=512)
    val_fraction: float = Field(default=0.0, ge=0, le=0.5)
    device: Literal["auto", "cpu", "cuda"] = "auto"
    seed: int = 42
    group_pattern: str | None = Field(default=None, max_length=200)   # regex with one capture group; default 'planetN_'

    @field_validator("group_pattern")
    @classmethod
    def _valid_pattern(cls, value):
        if value is not None:
            from diskwise_core import splits
            splits.compile_pattern(value)          # ValueError -> 422
        return value


class ModelOut(ORM):
    id: int
    name: str
    architecture: str
    latent_dim: int
    img_size: int
    n_parameters: int
    training_job_id: int | None
    dataset_id: int | None
    training_config: dict
    training_summary: dict
    created_at: datetime


class ModelRename(BaseModel):
    name: str = Field(min_length=1, max_length=200)


class ExtractRequest(BaseModel):
    preprocessing_run_id: int
    model_version_id: int


class ClusterRequest(BaseModel):
    feature_extraction_id: int
    pca_components: int = Field(default=50, ge=2, le=200)
    umap_n_neighbors: int | None = Field(default=None, ge=2, le=200)
    umap_min_dist: float = Field(default=0.05, ge=0, le=1)
    umap_n_components: Literal[2, 3] = 2
    min_cluster_size: int | None = Field(default=None, ge=2, le=1000)
    min_samples: int | None = Field(default=None, ge=1, le=1000)
    selection_method: Literal["eom", "leaf"] = "eom"
    cluster_space: Literal["umap", "latent"] = "umap"
    seed: int = 42
    run_stability: bool = False


class AnnotationIn(BaseModel):
    annotation: str | None = Field(default=None, max_length=2000)


class ExternalRequest(BaseModel):
    clustering_job_id: int
    pattern: str = Field(default=r"^(planet\d+)_", max_length=200)      # same default as the training group split


class HeldoutRequest(BaseModel):
    model_version_id: int
    preprocessing_run_id: int          # a run on a dataset the model was NOT trained on
    max_images: int = Field(default=100, ge=10, le=1000)
    seed: int = 0


class ValidationRequest(BaseModel):
    model_version_id: int
    preprocessing_run_id: int
    experiments: list[Literal["rotation", "noise", "brightness", "resolution"]] = Field(
        default=["rotation", "noise", "brightness", "resolution"], min_length=1)
    max_images: int = Field(default=100, ge=10, le=1000)
    seed: int = 0


class SensitivityRequest(BaseModel):
    feature_extraction_id: int
    min_cluster_sizes: list[int] = Field(default=[3, 5, 8, 12], min_length=1, max_length=8)
    min_samples: list[int] | None = Field(default=None, max_length=4)
    seed: int = 42
