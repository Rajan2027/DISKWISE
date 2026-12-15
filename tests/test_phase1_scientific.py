import numpy as np
import pytest
from diskwise_core.visualization import stretch_image, image_statistics

@pytest.mark.parametrize('mode', ['linear','log','sqrt','asinh'])
def test_stretch_modes_finite_and_bounded(mode):
    data=np.array([[0.,1.,2.],[3.,np.nan,5.]])
    result=stretch_image(data,mode,vmin=0,vmax=5)
    assert result.shape==data.shape
    assert np.isfinite(result).all()
    assert result.min()>=0 and result.max()<=1

def test_stretch_rejects_bad_range_and_unknown_mode():
    with pytest.raises(ValueError): stretch_image(np.ones((2,2)),vmin=1,vmax=1)
    with pytest.raises(ValueError): stretch_image(np.ones((2,2)),stretch='bogus')

def test_statistics_ignore_nonfinite():
    result=image_statistics(np.array([[1.,2.],[np.nan,4.]]))
    assert result['finite_fraction']==pytest.approx(0.75)
    assert result['median']==2
    assert result['max']==4
