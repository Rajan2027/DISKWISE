"""CAE training (requires torch). Training is an explicit call; existing checkpoints are never overwritten."""
import json
import time
from dataclasses import asdict
from pathlib import Path

import numpy as np
import torch
import torch.nn.functional as F
from torch.utils.data import DataLoader, Dataset

from .augmentation import DiskAugmenter
from .model import DiskAutoEncoder
from .train_config import TrainConfig


class DiskDataset(Dataset):
    def __init__(self, images: np.ndarray, augmenter: DiskAugmenter | None = None):
        self.x = torch.from_numpy(images).float().unsqueeze(1)
        self.aug = augmenter

    def __len__(self):
        return len(self.x)

    def __getitem__(self, i):
        x = self.x[i].clone()
        return self.aug(x) if self.aug else x


def combined_loss(recon, target, alpha=0.85):
    """MSE + finite-difference gradient loss (NOT SSIM, despite the notebook's wording)."""
    gx = lambda t: t[..., :, 1:] - t[..., :, :-1]
    gy = lambda t: t[..., 1:, :] - t[..., :-1, :]
    grad = F.mse_loss(gx(recon), gx(target)) + F.mse_loss(gy(recon), gy(target))
    return alpha * F.mse_loss(recon, target) + (1 - alpha) * grad


def train_cae(train_images: np.ndarray, out_path: str | Path, cfg: TrainConfig | None = None,
              val_images: np.ndarray | None = None, overwrite: bool = False, on_epoch=None) -> dict:
    cfg = cfg or TrainConfig()
    out_path = Path(out_path)
    if out_path.exists() and not overwrite:
        raise FileExistsError(f"{out_path} exists; pass overwrite=True explicitly.")
    torch.manual_seed(cfg.seed)
    dev = torch.device("cuda" if cfg.device == "auto" and torch.cuda.is_available() else
                       ("cpu" if cfg.device == "auto" else cfg.device))
    model = DiskAutoEncoder(cfg.latent_dim, cfg.img_size).to(dev)
    opt = torch.optim.AdamW(model.parameters(), lr=cfg.lr, weight_decay=cfg.weight_decay)
    sched = torch.optim.lr_scheduler.CosineAnnealingLR(opt, T_max=max(1, cfg.epochs - cfg.warmup_epochs), eta_min=1e-5)
    loader = DataLoader(DiskDataset(train_images, DiskAugmenter(seed=cfg.seed)), batch_size=cfg.batch_size, shuffle=True)
    val_loader = DataLoader(DiskDataset(val_images), batch_size=cfg.batch_size) if val_images is not None else None
    history = {"train_loss": [], "val_loss": [], "lr": []}
    best = float("inf")
    t0 = time.time()
    for ep in range(1, cfg.epochs + 1):
        if cfg.linear_warmup and ep <= cfg.warmup_epochs:
            for g in opt.param_groups:
                g["lr"] = cfg.lr * ep / cfg.warmup_epochs
        model.train()
        tot = 0.0
        for b in loader:
            b = b.to(dev)
            opt.zero_grad()
            recon, _ = model(b)
            loss = combined_loss(recon, b, cfg.alpha)
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
            opt.step()
            tot += loss.item() * len(b)
        tr = tot / len(loader.dataset)
        va = None
        if val_loader:
            model.eval()
            with torch.no_grad():
                va = sum(combined_loss(model(b.to(dev))[0], b.to(dev), cfg.alpha).item() * len(b) for b in val_loader) / len(val_loader.dataset)
        history["train_loss"].append(tr); history["val_loss"].append(va); history["lr"].append(opt.param_groups[0]["lr"])
        if ep > cfg.warmup_epochs:
            sched.step()
        monitor = va if va is not None else tr
        if monitor < best:
            best = monitor
            torch.save({"epoch": ep, "model_state": model.state_dict(), "loss": best, "monitored": "val" if va is not None else "train",
                        "latent_dim": cfg.latent_dim, "img_size": cfg.img_size}, out_path)
        if on_epoch:
            on_epoch(ep, tr, va)
    summary = {"config": asdict(cfg), "best_monitored_loss": best, "seconds": time.time() - t0, "device": str(dev),
               "n_parameters": model.n_parameters(), "history": history}
    out_path.with_suffix(".json").write_text(json.dumps(summary))
    return summary
