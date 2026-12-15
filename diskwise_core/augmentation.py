"""Augmentations (requires torch). Seeded via an explicit generator for reproducibility."""
import torch
import torchvision.transforms.functional as TF


class DiskAugmenter:
    def __init__(self, rotate=True, hflip=True, vflip=True, noise_max=0.02, brightness=0.10, seed=None):
        self.rotate, self.hflip, self.vflip = rotate, hflip, vflip
        self.noise_max, self.brightness = noise_max, brightness
        self.rng = torch.Generator().manual_seed(seed) if seed is not None else torch.Generator()

    def _u(self, lo=0.0, hi=1.0):
        return lo + (hi - lo) * torch.rand(1, generator=self.rng).item()

    def __call__(self, img: torch.Tensor) -> torch.Tensor:
        if self.rotate:
            img = TF.rotate(img, self._u(0, 360), interpolation=TF.InterpolationMode.BILINEAR)
        if self.hflip and self._u() > 0.5:
            img = TF.hflip(img)
        if self.vflip and self._u() > 0.5:
            img = TF.vflip(img)
        if self.noise_max > 0:
            img = img + torch.randn(img.shape, generator=self.rng) * self._u(0, self.noise_max)
        if self.brightness > 0:
            img = img * self._u(1 - self.brightness, 1 + self.brightness)
        return img.clamp(0, 1)
