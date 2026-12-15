"""Embedding extraction (requires torch). Uses weights_only loading."""
import numpy as np
import torch

from .model import DiskAutoEncoder


def load_model(path, device="cpu"):
    ck = torch.load(path, map_location=device, weights_only=True)
    m = DiskAutoEncoder(ck["latent_dim"], ck["img_size"]).to(device)
    m.load_state_dict(ck["model_state"])
    return m.eval(), ck


@torch.no_grad()
def extract_embeddings(model, images: np.ndarray, batch_size: int = 32, device="cpu") -> np.ndarray:
    model.eval()
    x = torch.from_numpy(images).float().unsqueeze(1)
    return np.vstack([model.encode(x[i:i + batch_size].to(device)).cpu().numpy() for i in range(0, len(x), batch_size)])


@torch.no_grad()
def reconstruction_errors(model, images: np.ndarray, batch_size: int = 32, device="cpu") -> np.ndarray:
    """Per-image mean squared reconstruction error. Plain MSE (not the training loss), so values are
    comparable between datasets and do not depend on the loss weighting used in training."""
    model.eval()
    x = torch.from_numpy(images).float().unsqueeze(1)
    out = []
    for i in range(0, len(x), batch_size):
        batch = x[i:i + batch_size].to(device)
        recon, _ = model(batch)
        out.append(((recon - batch) ** 2).mean(dim=(1, 2, 3)).cpu().numpy())
    return np.concatenate(out)


@torch.no_grad()
def reconstruct(model, images: np.ndarray, batch_size: int = 32, device="cpu") -> np.ndarray:
    """Decoder output for each image, shape (N, H, W), values in [0, 1] (sigmoid output)."""
    model.eval()
    x = torch.from_numpy(images).float().unsqueeze(1)
    out = [model(x[i:i + batch_size].to(device))[0].cpu().numpy() for i in range(0, len(x), batch_size)]
    return np.concatenate(out)[:, 0]
