"""Offline numerical and integrity controls for the public FITS workflow."""

import hashlib
import json
from types import SimpleNamespace

import numpy as np
import pytest
from astropy import units as u
from astropy.io import fits
from astropy.wcs import WCS
from PIL import Image

from skylog import science
from skylog.science.review import compare_positions, preview
from skylog.science_tools import ReferencePosition


def observation(tmp_path, name, data, dq=None, rotation=False):
    """Independent test WCS. Positive array rows point north unless rotated."""
    w = WCS(naxis=2)
    w.wcs.ctype = ["RA---TAN", "DEC--TAN"]
    w.wcs.crpix = [31, 31]
    w.wcs.crval = [150, 2]
    w.wcs.cd = np.array([[0, 1], [1, 0]] if rotation else [[-1, 0], [0, 1]]) * (
        0.11 / 3600
    )
    plane = fits.ImageHDU(data, header=w.to_header(), name="SCI")
    plane.header["BUNIT"] = "MJy / sr"
    hdus = [fits.PrimaryHDU(), plane]
    if dq is not None:
        hdus.append(fits.ImageHDU(dq, name="DQ"))
    file = tmp_path / name
    fits.HDUList(hdus).writeto(file)
    return file


def test_demo_replay_two_round_sources_and_one_elongated(tmp_path):
    images = science.demo(tmp_path / "input")
    args = science.DEMO_REQUEST
    plan = science.plan(images, **args)
    out = tmp_path / "run"
    out.mkdir()
    result = science.analyze(images, output=out, **args)
    assert plan["synthetic"] and result["synthetic"]
    assert result["status"] == "ok"
    assert result["counts"]["positive_peaks"] == result["counts"]["returned"] == 3
    assert result["counts"]["elongated_returned"] == 1
    assert result["counts"]["negative_peaks"] > 0  # Background subtraction lobes.
    rows = {(p["x"], p["y"]): p for p in result["candidates"]}
    assert set(rows) == {(30, 30), (16, 40), (45, 35)}
    elongated = science.inspect(result, rows[16, 40]["id"])
    assert elongated["flags"] == ["elongated_candidate"]
    assert elongated["shape"]["elongated"]
    assert elongated["shape"]["axis_ratio"] == pytest.approx(0.355, abs=0.01)
    assert elongated["shape"]["pa_east_of_north_deg"] == pytest.approx(90, abs=2)
    for row in [rows[30, 30], rows[45, 35]]:
        assert not row["shape"]["elongated"]
        assert row["shape"]["axis_ratio"] > 0.95
        assert row["shape"]["pa_east_of_north_deg"] is None
    assert rows[30, 30]["dec_deg"] == pytest.approx(2)
    assert rows[30, 30]["ra_deg"] == pytest.approx(150)
    with pytest.raises(ValueError, match="unknown_candidate"):
        science.inspect(result, "missing")
    data = (out / "record.json").read_text()
    assert json.loads(data) == result and str(tmp_path) not in data
    for item in result["artifacts"]:
        raw = (out / item["filename"]).read_bytes()
        assert len(raw) == item["bytes"]
        assert hashlib.sha256(raw).hexdigest() == item["sha256"]
    with Image.open(out / "observed.png") as picture:
        assert "Synthetic" in picture.info["Description"]
        assert picture.size == (61, 61)
    replay = science.analyze(
        dict(reversed(images.items())), output=tmp_path / "replay", **args
    )
    assert replay == result
    with pytest.raises(ValueError, match="empty"):
        science.analyze(images, output=out, **args)


def test_rotated_shifted_input_and_physical_units(tmp_path):
    yy, xx = np.indices((61, 61))
    rng = np.random.default_rng(7)
    image = rng.normal(0, 0.002, size=xx.shape)
    image[(xx - 26) ** 2 + (yy - 38) ** 2 <= 2] += 1
    a = observation(tmp_path, "a.fits", image)
    b = observation(tmp_path, "b.fits", np.rot90(image, 1), rotation=True)
    result = science.analyze(
        {"F158": b, "F106": a}, output=tmp_path / "run", **science.DEMO_REQUEST
    )
    assert result["status"] == "partial"
    assert "missing_quality_mask" in result["flags"]
    first = result["candidates"][0]
    assert (first["x"], first["y"]) == (26, 38)
    assert first["ra_deg"] > 150 and first["dec_deg"] > 2
    # Nine pixels with unit contrast. Astropy computes the solid angle conversion.
    expected = (9 * u.MJy / u.sr * (0.11 * u.arcsec) ** 2).to_value(u.nJy)
    for band in first["bands"].values():
        assert band["flux_njy"] == pytest.approx(expected, rel=0.015)
    with fits.open(tmp_path / "run/aligned.fits") as hdus:
        assert hdus["F106"].header["BUNIT"] == "MJy/sr"
        assert np.allclose(hdus["F158"].data, image)
        assert np.allclose(hdus["F106"].data, image)
        assert hdus["VALID"].data.all()
    with Image.open(tmp_path / "run/observed.png") as image:
        assert image.getpixel((26, 60 - 38))[0] > 200


def test_masks_nonfinite_pixels_and_empty_field(tmp_path):
    rng = np.random.default_rng(7)
    image = rng.normal(0, 0.002, size=(61, 61))
    image[30, 30] = 1e5
    image[14, 15] = np.nan
    dq = np.zeros_like(image, dtype="uint16")
    dq[30, 30] = 128
    path = observation(tmp_path, "a.fits", image, dq)
    result = science.analyze(
        {"F062": path}, output=tmp_path / "masked", **science.DEMO_REQUEST
    )
    assert result["counts"]["common_pixels"] == 61**2 - 2
    assert not result["candidates"]
    center = ReferencePosition(label="center", ra_deg=150.0, dec_deg=2.0)
    matched = compare_positions(
        result, (tmp_path / "masked/aligned.fits").read_bytes(), [center], 0.2
    )
    assert matched["rows"][0]["coverage"] == "masked"
    assert matched["matched"] == matched["common_coverage"] == 0
    with fits.open(tmp_path / "masked/aligned.fits") as hdus:
        assert np.isnan(hdus["F062"].data[30, 30])
        assert not hdus["VALID"].data[14, 15]
        assert hdus["VALID"].data[30, 29]
    args = science.DEMO_REQUEST | {"ra_deg": 0}
    missing = science.analyze({"F062": path}, output=tmp_path / "missing", **args)
    assert missing["status"] == "insufficient_evidence"
    assert missing["counts"]["scored_pixels"] == 0
    assert not missing["candidates"]
    assert "limited_coverage" in missing["flags"]


def test_flat_masks_and_partial_apertures(tmp_path):
    flat = observation(tmp_path, "flat.fits", np.full((61, 61), 0.25))
    result = science.analyze(
        {"F062": flat}, output=tmp_path / "flat", **science.DEMO_REQUEST
    )
    assert result["status"] == "insufficient_evidence"
    assert "zero_contrast_mad" in result["flags"]
    center = ReferencePosition(label="center", ra_deg=150.0, dec_deg=2.0)
    matched = compare_positions(
        result, (tmp_path / "flat/aligned.fits").read_bytes(), [center], 0.2
    )
    assert matched["rows"][0]["coverage"] == "common"
    assert matched["matched"] == 0
    assert "nearest_label" not in matched["rows"][0]
    files = science.demo(tmp_path / "input")
    with fits.open(files["F158"], mode="update") as hdus:
        hdus["DQ"].data[40, 42] = 1
    result = science.analyze(files, output=tmp_path / "run", **science.DEMO_REQUEST)
    row = next(r for r in result["candidates"] if r["x"] == r["y"] == 30)
    assert row["bands"]["F158"]["flux_njy"] is None
    assert row["bands"]["F062"]["flux_njy"] is not None
    assert row["shape"]["elongated"] is None
    assert "incomplete_aperture" in row["flags"]
    assert "shape_unavailable" in row["flags"]


def test_limits_and_input_validation(tmp_path, monkeypatch):
    files = science.demo(tmp_path / "input")
    args = science.DEMO_REQUEST
    for key, value in [
        ("ra_deg", 360),
        ("ra_deg", float("nan")),
        ("dec_deg", 90),
        ("width_arcsec", 120),
        ("width_arcsec", 0.01),
    ]:
        with pytest.raises(ValueError):
            science.plan(files, **(args | {key: value}))
    with pytest.raises(ValueError, match="FILTER"):
        science.plan({"F106": files["F062"]}, **args)
    with fits.open(files["F062"], mode="update") as hdus:
        hdus[0].header["BUNIT"] = "mJy/sr"
    with pytest.raises(ValueError, match="MJy"):
        science.plan(files, **args)
    with pytest.raises(ValueError, match="regular"):
        science.plan({"F158": "https://example.invalid/a.fits"}, **args)
    with pytest.raises(ValueError, match="one to five"):
        science.plan({"../../image": files["F158"]}, **args)
    monkeypatch.setattr(
        science.shutil, "disk_usage", lambda _: SimpleNamespace(free=5_000_000_000)
    )
    with pytest.raises(OSError, match="5 GB"):
        science.analyze({"F158": files["F158"]}, output=tmp_path / "out", **args)
    assert not (tmp_path / "out").exists()


@pytest.mark.parametrize("missing", ["CRVAL2", "CRPIX1", "CDELT2"])
def test_missing_coordinate_metadata(tmp_path, missing):
    p = tmp_path / "incomplete.fits"
    header = science.tangent(150, 2, 21, 0.11).to_header()
    header["BUNIT"] = "MJy/sr"
    del header[missing]
    fits.PrimaryHDU(np.ones((21, 21)), header).writeto(p)
    with pytest.raises(ValueError, match="WCS|scale"):
        science.plan({"F106": p}, **science.DEMO_REQUEST)


def test_primary_synthetic_marker_is_protected(tmp_path):
    header = science.tangent(150, 2, 21, 0.11).to_header()
    header["BUNIT"] = "MJy/sr"
    primary = fits.PrimaryHDU()
    primary.header["SYNTHET"] = True
    plane = fits.ImageHDU(np.ones((21, 21)), header, name="SCI")
    plane.header["SYNTHET"] = False
    p = tmp_path / "mixed.fits"
    fits.HDUList([primary, plane]).writeto(p)
    with pytest.raises(ValueError, match="SYNTHET"):
        science.plan({"F106": p}, **science.DEMO_REQUEST)


def test_zoom_small_image_and_old_study(tmp_path):
    images = science.demo(tmp_path / "demo")
    result = science.analyze(
        images,
        output=tmp_path / "out",
        **(science.DEMO_REQUEST | {"width_arcsec": 1.8}),
    )
    assert result["shape"] == [17, 17]
    result.pop("ridges")
    raw = (tmp_path / "out/observed.png").read_bytes()
    meta, _ = preview(raw, result, "observed", 512, "peaks", "P001", 8)
    assert meta["shape"] == [512, 512]
    assert meta["crop_xyxy"] == [7, 7, 10, 10]
    with pytest.raises(ValueError, match="ridge_screen_unavailable"):
        preview(raw, result, "observed", 512, "ridges", None, 1)


def test_position_coverage_edges(tmp_path):
    mask = np.zeros((61, 61), dtype="uint16")
    mask[30, 1] = 1
    path = observation(tmp_path, "edge.fits", np.ones(mask.shape), dq=mask)
    result = science.analyze(
        {"F062": path}, output=tmp_path / "edge", **science.DEMO_REQUEST
    )
    aligned = tmp_path / "edge/aligned.fits"
    w = WCS(fits.getheader(aligned, 1))
    refs = [
        ReferencePosition(label=str(i), ra_deg=ra, dec_deg=dec)
        for i, (ra, dec) in enumerate(
            w.all_pix2world([[-0.5, 30], [0.5, 30], [60.5, 30]], 0)
        )
    ]
    rows = compare_positions(result, aligned.read_bytes(), refs, 0.1)["rows"]
    assert [r["coverage"] for r in rows] == ["common", "masked", "outside"]
