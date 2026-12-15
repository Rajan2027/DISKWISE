"""Per-researcher default settings (what forms start with). Nothing here changes stored data or past results."""
from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..auth import get_current_user
from ..deps import get_db
from ..models import AuditEvent, User, UserSettings

router = APIRouter(prefix="/api/settings", tags=["settings"])


class _Section(BaseModel):
    model_config = ConfigDict(extra="forbid")          # unknown keys are rejected, not silently stored


class ViewerPreferences(_Section):
    scaling: Literal["zscale", "percentile", "minmax", "asinh"] = "percentile"
    colormap: Literal["gray", "inferno", "viridis", "plasma", "magma", "cividis", "turbo", "hot", "afmhot", "gist_heat", "bone", "copper", "cool", "coolwarm", "twilight"] = "inferno"


class PreprocessingPreferences(_Section):
    preset: Literal["legacy", "notebook", "flux_preserving"] = "legacy"
    target_size: Literal[64, 96, 128, 192, 256] = 128
    fits_plane: int = Field(default=0, ge=0, le=16)


class TrainingPreferences(_Section):
    epochs: int = Field(default=80, ge=1, le=1000)
    batch_size: int = Field(default=32, ge=1, le=512)
    learning_rate: float = Field(default=0.0003, gt=0, le=1)
    weight_decay: float = Field(default=0.0001, ge=0, le=1)
    latent_dim: int = Field(default=128, ge=2, le=1024)
    validation_fraction: float = Field(default=0.2, ge=0, le=0.5)
    device: Literal["auto", "cpu", "cuda"] = "auto"


class ClusteringPreferences(_Section):
    umap_components: Literal[2, 3] = 2
    space: Literal["umap", "latent"] = "umap"
    seed: int = Field(default=42, ge=0, le=2_147_483_647)
    selection: Literal["eom", "leaf"] = "eom"
    stability_check: bool = False


class Preferences(_Section):
    viewer: ViewerPreferences = ViewerPreferences()
    preprocessing: PreprocessingPreferences = PreprocessingPreferences()
    training: TrainingPreferences = TrainingPreferences()
    clustering: ClusteringPreferences = ClusteringPreferences()


def _flatten(d: dict, prefix: str = "") -> dict:
    out = {}
    for k, v in d.items():
        out.update(_flatten(v, f"{prefix}{k}.") if isinstance(v, dict) else {f"{prefix}{k}": v})
    return out


def _row(db: Session, user: User) -> UserSettings | None:
    return db.scalar(select(UserSettings).where(UserSettings.owner_id == user.id))


def _current(row: UserSettings | None) -> Preferences:
    return Preferences.model_validate(row.preferences) if row and row.preferences else Preferences()


def _response(row: UserSettings | None) -> dict:
    return {"preferences": _current(row).model_dump(), "customized": row is not None, "updated_at": row.updated_at if row else None}


@router.get("")
def get_settings(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return _response(_row(db, user))


@router.put("")
def save_settings(body: Preferences, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    row = _row(db, user)
    before = _flatten(_current(row).model_dump())
    after = body.model_dump()
    if row is None:
        row = UserSettings(owner_id=user.id, preferences=after)
        db.add(row)
    else:
        row.preferences = after
    changed = sorted(k for k, v in _flatten(after).items() if before.get(k) != v)
    db.add(AuditEvent(user_id=user.id, action="settings.updated", detail={"changed": changed}))      # names only, never values
    db.commit()
    db.refresh(row)
    return _response(row)


@router.delete("")
def reset_settings(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    row = _row(db, user)
    if row is not None:
        db.delete(row)
        db.add(AuditEvent(user_id=user.id, action="settings.reset", detail={}))
        db.commit()
    return _response(None)
