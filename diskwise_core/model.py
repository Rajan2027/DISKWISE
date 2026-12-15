"""Convolutional autoencoder, architecture identical to the notebook (requires torch)."""
import torch.nn as nn


class ConvBlock(nn.Module):
    def __init__(self, i, o, k=3, s=2, p=1):
        super().__init__()
        self.block = nn.Sequential(nn.Conv2d(i, o, k, s, p, bias=False), nn.BatchNorm2d(o), nn.LeakyReLU(0.2, inplace=True))

    def forward(self, x):
        return self.block(x)


class ConvTBlock(nn.Module):
    def __init__(self, i, o, k=4, s=2, p=1, final=False):
        super().__init__()
        layers = [nn.ConvTranspose2d(i, o, k, s, p, bias=False)]
        layers += [nn.Sigmoid()] if final else [nn.BatchNorm2d(o), nn.ReLU(inplace=True)]
        self.block = nn.Sequential(*layers)

    def forward(self, x):
        return self.block(x)


class DiskAutoEncoder(nn.Module):
    def __init__(self, latent_dim: int = 128, img_size: int = 128):
        super().__init__()
        if img_size % 16:
            raise ValueError("img_size must be divisible by 16")
        self.latent_dim, self.img_size = latent_dim, img_size
        self.enc = nn.Sequential(ConvBlock(1, 32), ConvBlock(32, 64), ConvBlock(64, 128), ConvBlock(128, 256))
        self.hw = img_size // 16
        flat = 256 * self.hw ** 2
        self.fc_enc = nn.Sequential(nn.Flatten(), nn.Linear(flat, 512), nn.LeakyReLU(0.2), nn.Dropout(0.3),
                                    nn.Linear(512, latent_dim))
        self.fc_dec = nn.Sequential(nn.Linear(latent_dim, 512), nn.ReLU(), nn.Linear(512, flat), nn.ReLU())
        self.dec = nn.Sequential(ConvTBlock(256, 128), ConvTBlock(128, 64), ConvTBlock(64, 32), ConvTBlock(32, 1, final=True))

    def encode(self, x):
        return self.fc_enc(self.enc(x))

    def decode(self, z):
        return self.dec(self.fc_dec(z).view(-1, 256, self.hw, self.hw))

    def forward(self, x):
        z = self.encode(x)
        return self.decode(z), z

    def n_parameters(self, trainable_only: bool = True) -> int:
        return sum(p.numel() for p in self.parameters() if p.requires_grad or not trainable_only)
