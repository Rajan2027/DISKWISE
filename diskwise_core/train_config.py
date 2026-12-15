"""Torch-free training configuration (importable without PyTorch)."""
from dataclasses import dataclass


@dataclass
class TrainConfig:
    epochs: int = 80
    batch_size: int = 32
    lr: float = 3e-4
    weight_decay: float = 1e-4
    latent_dim: int = 128
    img_size: int = 128
    alpha: float = 0.85           # weight of MSE vs gradient loss
    warmup_epochs: int = 5
    linear_warmup: bool = True    # notebook used a constant LR here (not a real warmup); set False to replicate
    seed: int = 42
    device: str = "auto"
