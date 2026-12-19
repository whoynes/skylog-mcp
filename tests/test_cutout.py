import numpy as np
import pytest

from skylog import cutout


def test_bounds_and_layout():
    with pytest.raises(ValueError, match="inside"):
        cutout.render(np.zeros((20, 20)), [(0, 0)], 17)
    with pytest.raises(ValueError, match="layout"):
        cutout.science_bytes("unknown", 2000000, lambda *a: b"unsupported")
    with pytest.raises(ValueError, match="range"):
        cutout._part("unknown", 80000000, 0, 75000000)


def test_detector_edge_centers_and_missing_values():
    pixels = np.ones((40, 40))
    _, origin = cutout.render(pixels, [(12.5, 20), (28.5, 20)], 17)
    assert origin == (13, 12)
    pixels[12, 13] = np.inf
    pixels[11, 12] = -np.inf
    image, origin = cutout.render(pixels, [(11.75, 20), (28.25, 20)], 17)
    assert origin == (12, 12)
    assert image.getpixel((1, 16)) == cutout.MISSING_RGB
    assert image.getpixel((0, 16)) == (0, 0, 0)
    with pytest.raises(ValueError, match="inside"):
        cutout.render(pixels, [(12, 20), (28.75, 20)], 17)
    with pytest.raises(ValueError, match="No finite"):
        cutout.render(np.full_like(pixels, np.nan), [(20, 20)], 17)
