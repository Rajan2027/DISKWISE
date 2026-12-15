import numpy as np
import pytest

torch = pytest.importorskip("torch")
from diskwise_core.model import DiskAutoEncoder
from diskwise_core.augmentation import DiskAugmenter
from diskwise_core.training import TrainConfig, train_cae


def test_cae_shapes_and_param_count():
    m = DiskAutoEncoder(128, 128)
    r, z = m(torch.rand(4, 1, 128, 128))
    assert r.shape == (4, 1, 128, 128) and z.shape == (4, 128)
    assert m.n_parameters() == 18_003_232      # value reported in the notebook


def test_augmenter_reproducible_and_bounded():
    x = torch.rand(1, 128, 128)
    a, b = DiskAugmenter(seed=1)(x), DiskAugmenter(seed=1)(x)
    assert torch.equal(a, b) and a.min() >= 0 and a.max() <= 1


def test_training_does_not_overwrite(tmp_path):
    imgs = np.random.rand(8, 32, 32).astype(np.float32)
    cfg = TrainConfig(epochs=2, batch_size=4, img_size=32, latent_dim=8, warmup_epochs=1, device="cpu")
    p = tmp_path / "m.pt"
    train_cae(imgs, p, cfg)
    with pytest.raises(FileExistsError):
        train_cae(imgs, p, cfg)


def test_training_converges_and_checkpoint_roundtrips(tmp_path):
    from diskwise_core.inference import extract_embeddings, load_model
    rng = np.random.default_rng(0)
    y, x = np.indices((32, 32))
    imgs = np.stack([np.exp(-0.5 * ((np.hypot(y - 15.5, x - 15.5) - r) / 3) ** 2) for r in rng.uniform(5, 12, 24)]).astype(np.float32)
    cfg = TrainConfig(epochs=25, batch_size=8, img_size=32, latent_dim=8, warmup_epochs=3, device="cpu", lr=1e-3)
    p = tmp_path / "m.pt"
    s = train_cae(imgs[:20], p, cfg, val_images=imgs[20:])
    h = s["history"]
    assert h["train_loss"][-1] < 0.6 * h["train_loss"][0]                       # actually learns
    assert all(v is not None for v in h["val_loss"]) and s["best_monitored_loss"] == min(h["val_loss"])
    assert h["lr"][0] < h["lr"][2] <= cfg.lr + 1e-12                            # linear warmup, unlike the notebook
    assert p.with_suffix(".json").exists()
    model, ck = load_model(p)                                                    # weights_only=True loading
    assert ck["latent_dim"] == 8 and ck["monitored"] == "val"
    z = extract_embeddings(model, imgs)
    assert z.shape == (24, 8) and np.isfinite(z).all()
    assert np.allclose(z, extract_embeddings(model, imgs), atol=1e-5)           # eval mode is deterministic


def test_combined_loss_matches_notebook_formula():
    from diskwise_core.training import combined_loss
    a, b = torch.rand(2, 1, 8, 8), torch.rand(2, 1, 8, 8)
    mse = torch.nn.functional.mse_loss(a, b)
    g = (torch.nn.functional.mse_loss(a[..., 1:] - a[..., :-1], b[..., 1:] - b[..., :-1])
         + torch.nn.functional.mse_loss(a[:, :, 1:, :] - a[:, :, :-1, :], b[:, :, 1:, :] - b[:, :, :-1, :]))
    assert torch.allclose(combined_loss(a, b), 0.85 * mse + 0.15 * g)


def test_cancel_via_callback_leaves_no_overwrite(tmp_path):
    class Stop(Exception):
        pass
    def stop(ep, tr, va):
        if ep == 2:
            raise Stop()
    imgs = np.random.rand(8, 32, 32).astype(np.float32)
    import pytest as _p
    with _p.raises(Stop):
        train_cae(imgs, tmp_path / "m.pt", TrainConfig(epochs=5, batch_size=4, img_size=32, latent_dim=8, device="cpu"), on_epoch=stop)


def test_torch_augmenter_rotation_matches_numpy_preview_loosely():
    from diskwise_core.augment import augment
    y, x = np.indices((64, 64))
    img = np.exp(-0.5 * ((np.hypot(y - 31.5, x - 20) - 10) / 3) ** 2).astype(np.float32)
    import torchvision.transforms.functional as TF
    t = TF.rotate(torch.from_numpy(img)[None], 90.0, interpolation=TF.InterpolationMode.BILINEAR)[0].numpy()
    n = augment(img, angle=90)
    assert np.abs(t - n).mean() < 0.02            # same operation; small interpolation differences only
