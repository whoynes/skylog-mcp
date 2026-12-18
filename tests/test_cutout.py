import io
import json

import duckdb
import numpy as np
import pytest
from PIL import Image

from skylog import cutout


def test_native_stamp(tmp_path, monkeypatch):
    path = tmp_path / "data.parquet"
    with duckdb.connect() as db:
        db.execute(
            "COPY (SELECT 7 AS label, 20.25 AS x_centroid, 30.125 AS y_centroid, 6 AS image_flags) TO ? (FORMAT PARQUET)",
            [str(path)],
        )
    pixels = np.zeros((60, 60), dtype="f4")
    pixels[31, 20] = 50
    pixels[30, 19] = np.nan
    monkeypatch.setattr(cutout, "_jobs", lambda *a: {"obs": {"sha256": "abc"}})
    monkeypatch.setattr(cutout, "_cache_file", lambda job: path)
    monkeypatch.setattr(cutout, "_load", lambda k: (pixels, "digest"))
    info, png = cutout.cutout(None, "obs", [7], 17)
    meta = json.loads(info)
    assert meta["nonfinite_pixels"] == 1
    assert meta["detector_origin_lower_left"] == [12, 22]
    assert meta["targets"][0]["image_flags"] == 6
    assert meta["targets"][0]["display_x"] == 262.0
    assert meta["targets"][0]["display_y"] == 250.75
    assert set(meta["warnings"]) == {
        "nonfinite_pixels",
        "missing_quality_mask",
        "image_flags_present",
    }
    im = Image.open(io.BytesIO(png.data))
    assert im.size == (510, 510)
    assert im.getpixel((8 * 30, 7 * 30)) == (255, 255, 255)
    assert im.getpixel((8 * 30, 9 * 30)) == (0, 0, 0)
    assert im.getpixel((7 * 30, 8 * 30)) == tuple(meta["nonfinite_rgb"])
    assert np.sum(np.all(np.asarray(im) == meta["nonfinite_rgb"], axis=2)) == 30**2
    with pytest.raises(ValueError, match="Missing"):
        cutout.cutout(None, "obs", [8], 17)


@pytest.mark.parametrize(
    "labels,width", [([], 17), ([1, 1], 41), ([1, 2, 3], 41), ([1], 18), ([1], 259)]
)
def test_refuse_invalid_inputs(labels, width):
    with pytest.raises(ValueError):
        cutout.cutout(None, "obs", labels, width)


def test_bounds_and_layout():
    with pytest.raises(ValueError, match="inside"):
        cutout.render(np.zeros((20, 20)), [(0, 0)], 17)
    with pytest.raises(ValueError, match="layout"):
        cutout._plane("unknown", 2000000, lambda *a: b"unsupported")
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
