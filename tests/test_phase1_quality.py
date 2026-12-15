import numpy as np
import pytest
from diskwise_core.quality import make_mask, robust_noise, estimate_background, quality_summary


def test_mask_nonfinite_saturation_and_exclusion():
    a=np.arange(25,dtype=float).reshape(5,5); a[0,0]=np.nan; a[4,4]=1000
    ex=np.zeros_like(a,dtype=bool); ex[1,1]=True
    m=make_mask(a,saturation=100, sigma_clip=None,exclude=ex)
    assert m[0,0] and m[4,4] and m[1,1]
    assert m.sum()==3


def test_robust_noise_ignores_masked_outlier():
    rng=np.random.default_rng(4); a=rng.normal(0,2,(64,64)); a[0,0]=999
    m=np.zeros_like(a,dtype=bool); m[0,0]=True
    r=robust_noise(a,m)
    assert r['noise_sigma'] == pytest.approx(2,abs=.25)


def test_background_global_median_and_map():
    a=np.ones((20,20))*7; a[0,0]=np.nan
    r=estimate_background(a)
    assert r['background']==7 and r['map'].shape==a.shape


def test_quality_summary_fields():
    a=np.ones((10,10)); a[0,0]=np.nan
    r=quality_summary(a)
    assert r['masked_pixels']==1 and r['masked_fraction']==.01


def test_mask_shape_errors():
    with pytest.raises(ValueError): make_mask(np.ones((3,3)),exclude=np.ones((2,2)))
