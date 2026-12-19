"""Synthetic ASDF range and science controls. No live archive or database."""

import hashlib
import io
import json

import asdf
import gwcs
import numpy as np
import pytest
from astropy import coordinates, units
from astropy.modeling import models
from gwcs import coordinate_frames as frames
from PIL import Image

from skylog import cutout, discovery, local_imaging
from skylog.local_cache import Cache

SIDE = 151
MID = SIDE // 2
SIZE = 1_000_000
OFFSET = 300_000


def _wcs(shift=0):
    detector = frames.Frame2D(name="detector")
    world = frames.CelestialFrame(
        reference_frame=coordinates.ICRS(), name="world", unit=(units.deg, units.deg)
    )
    scale = 0.11 / 3600
    transform = (
        (models.Shift(-MID - shift) & models.Shift(-MID))
        | (models.Scale(-scale) & models.Scale(scale))
        | models.Pix2Sky_TAN()
        | models.RotateNative2Celestial(150, 2, 180)
    )
    return gwcs.WCS([(detector, transform), (world, None)])


def _product(name, field, wcs=None, band="F106", *, truncated=False, quality="OK"):
    """Serialize real ASDF metadata and LZ4. Put data after meta at block 1 like WFI."""
    meta = {
        "filename": f"{name}_cal.asdf",
        "instrument": {"optical_element": band, "detector": "WFI01"},
        "exposure": {
            "start_time": "2026-09-01T12:00:00",
            "truncated": truncated,
            "engineering_quality": quality,
        },
        "ref_file": {"crds": {"context": "synthetic"}},
    }
    if wcs is not None:
        meta["wcs"] = wcs
    buf = io.BytesIO()
    with asdf.AsdfFile({"roman": {"meta": meta, "data": field.astype("<f4")}}) as f:
        f.write_to(buf, all_array_compression="lz4")
    body, _ = buf.getvalue().rsplit(b"#ASDF BLOCK INDEX", 1)
    header, block = body[: body.index(b"\xd3BLK")], body[body.index(b"\xd3BLK") :]
    start = header.index(b"\n  data:")
    middle = header.index(b"\n  meta:")
    header = header[:start] + header[middle:-5] + header[start:middle] + b"\n...\n"
    header = header.replace(b"source: 0", b"source: 1")
    tail = f"#ASDF BLOCK INDEX\n%YAML 1.1\n---\n- 270000\n- {OFFSET}\n- {OFFSET + len(block)}\n...\n"
    return {
        (0, 262144): header.ljust(262144),
        (SIZE - 4096, SIZE): tail.encode().rjust(4096),
        (OFFSET, OFFSET + len(block)): block,
    }


@pytest.fixture
def archive(monkeypatch):
    products, reads = {}, []

    def manifest(key, kind):
        assert kind == "image"
        filename = f"{key}_cal.asdf"
        return {
            "file_set": key,
            "uri": f"{key}/{filename}",
            "filename": filename,
            "size": SIZE,
        }

    def read(uri, size, start, stop):
        assert size == SIZE
        reads.append((uri, start, stop))
        return products[uri.split("/")[0]][(start, stop)]

    monkeypatch.setattr(cutout, "SIDE", SIDE)
    monkeypatch.setattr(cutout, "_part", read)
    monkeypatch.setattr(discovery, "public_product", manifest)
    monkeypatch.setattr(
        discovery,
        "observation",
        lambda key: {
            "fileSetName": key,
            "exposure_truncated": False,
            "engineering_quality": "OK",
        },
    )
    monkeypatch.setenv("SKYLOG_CACHE_ONLY", "0")
    monkeypatch.setenv("SKYLOG_CACHE_BYTES", "100000000")
    return products, reads


def test_gwcs_cache_reuse_and_refresh(archive, tmp_path, monkeypatch):
    products, reads = archive
    field = np.zeros((SIDE, SIDE))
    field[MID + 1, MID] = 4
    field[MID - 1, MID] = np.nan
    products["one"] = _product("one", field, _wcs())
    cache = Cache(tmp_path)
    text, png = local_imaging.image(cache, "one", width=17, ra=150, dec=2)
    info = json.loads(text)
    assert info["preview_sha256"] == hashlib.sha256(png.data).hexdigest()
    assert not info["reused"] and info["center"] == "icrs_wcs"
    assert info["nonfinite_pixels"] == 1 and "missing_quality_mask" in info["warnings"]
    assert info["crds_context"] == "synthetic"
    (target,) = info["targets"]
    assert target["x"] == pytest.approx(MID)
    assert target["y"] == pytest.approx(MID)
    assert target["wcs_roundtrip_arcsec"] < 1e-5
    image = Image.open(io.BytesIO(png.data))
    assert image.getpixel((240, 210)) == (255, 255, 255)
    assert image.getpixel((240, 270)) == cutout.MISSING_RGB
    assert len(reads) == 3 and reads[-1][1] == OFFSET
    block = products["one"][reads[-1][1:]]
    assert info["science_block_sha256"] == hashlib.sha256(block).hexdigest()
    entry = cache.lookup("image", "one")
    assert entry.sha256 == info["cache_sha256"]
    assert entry.metadata["source"]["filename"] == info["product"]
    assert entry.metadata["observation"]["fileSetName"] == "one"
    assert entry.size < SIZE

    with monkeypatch.context() as patch:
        patch.setenv("SKYLOG_CACHE_ONLY", "1")
        patch.setattr(
            discovery, "public_product", lambda *args: pytest.fail("cold manifest")
        )
        patch.setattr(
            discovery, "observation", lambda *args: pytest.fail("cold observation")
        )
        again, same_png = local_imaging.image(
            Cache(tmp_path), "one", width=17, ra=150, dec=2
        )
        assert json.loads(again)["reused"]
        assert len(reads) == 3 and png.data == same_png.data

    text, _ = local_imaging.image(cache, "one", width=17, refresh=True)
    assert len(reads) == 6 and not json.loads(text)["reused"]


def test_fractional_centroid_and_nonfinite_display(archive, tmp_path):
    products, _ = archive
    field = np.zeros((SIDE, SIDE))
    field[31, 20] = 50
    field[30, 19] = np.nan
    products["one"] = _product("one", field)
    text, png = local_imaging.image(
        Cache(tmp_path), "one", width=17, positions=[(20.25, 30.125)]
    )
    info = json.loads(text)
    assert info["detector_origin_lower_left"] == [12, 22]
    assert info["targets"][0]["display_x"] == 262.0
    assert info["targets"][0]["display_y"] == 250.75
    assert info["nonfinite_pixels"] == 1
    assert "nonfinite_pixels" in info["warnings"]
    image = Image.open(io.BytesIO(png.data))
    assert image.size == (510, 510)
    assert image.getpixel((8 * 30, 7 * 30)) == (255, 255, 255)
    assert image.getpixel((8 * 30, 9 * 30)) == (0, 0, 0)
    assert image.getpixel((7 * 30, 8 * 30)) == tuple(info["nonfinite_rgb"])
    assert np.sum(np.all(np.asarray(image) == info["nonfinite_rgb"], axis=2)) == 30**2


def test_quality_flags_survive_archive_header_disagreement(
    archive, tmp_path, monkeypatch
):
    products, _ = archive
    field = np.zeros((SIDE, SIDE))
    products["one"] = _product("one", field)
    products["two"] = _product("two", field, truncated=True, quality="BAD")
    monkeypatch.setattr(
        discovery,
        "observation",
        lambda key: {
            "fileSetName": key,
            "exposure_truncated": key == "one",
            "engineering_quality": "BAD" if key == "one" else "OK",
        },
    )
    cache = Cache(tmp_path)
    for key in products:
        text, _ = local_imaging.image(cache, key)
        info = json.loads(text)
        assert (
            info["header_quality"]["truncated"]
            != info["observation"]["exposure_truncated"]
        )
        assert set(info["warnings"]) == {
            "truncated_exposure",
            "archive_header_truncation_disagreement",
            "archive_header_engineering_disagreement",
            "check_engineering_quality",
            "missing_quality_mask",
        }
    assert local_imaging._quality_warnings(
        {"truncated": False, "engineering_quality": "OK"}, {}
    ) == ["archive_quality_unknown"]
    assert local_imaging._quality_warnings(
        {}, {"exposure_truncated": "false", "engineering_quality": "OK"}
    ) == ["header_quality_unknown"]


def test_unsupported_wcs_never_substitutes_detector_center(archive, tmp_path):
    products, _ = archive
    field = np.zeros((SIDE, SIDE))
    products["one"] = _product("one", field)
    cache = Cache(tmp_path)
    with pytest.raises(local_imaging.MissingWCS):
        local_imaging.image(cache, "one", ra=150, dec=2)
    text, _ = local_imaging.image(
        cache, "one", width=17, positions=[(72.5, 74.0), (77.5, 76.0)], analyze=True
    )
    info = json.loads(text)
    assert info["center"] == "detector_pixels" and info["reused"]
    assert [p["x"] for p in info["targets"]] == [72.5, 77.5]
    assert info["analysis"]["status"] == "insufficient_evidence"
    assert "zero_contrast_mad" in info["warnings"]
    products["two"] = _product("two", field, _wcs())
    with pytest.raises(ValueError, match="outside"):
        local_imaging.image(cache, "two", ra=151, dec=2)


def test_bad_checksum_and_identity_do_not_publish(archive, tmp_path):
    products, _ = archive
    products["one"] = _product("wrong", np.zeros((SIDE, SIDE)))
    cache = Cache(tmp_path)
    with pytest.raises(ValueError, match="identity"):
        local_imaging.image(cache, "one")
    assert cache.lookup("image", "one") is None
    block = next(key for key in products["one"] if key[0] == OFFSET)
    bad = bytearray(products["one"][block])
    bad[-1] ^= 1
    products["one"][block] = bytes(bad)
    with pytest.raises(ValueError, match="damaged"):
        local_imaging.image(cache, "one")
    assert cache.status()["product_count"] == 0


def test_detector_chain_and_overlay_are_independent_of_stretch(archive, tmp_path):
    products, reads = archive
    y, x = np.mgrid[-60:61, -60:61]
    knots = 1 + 0.5 * np.cos(np.pi * x / 6)
    taper = np.maximum(abs(x) - 37, 0) / 2
    trail = knots * np.exp(-0.5 * (((y - 0.008 * x**2) / 1.1) ** 2 + taper**2))
    trail += np.random.default_rng(3).normal(0, 0.02, x.shape)
    products["arc"] = _product("arc", np.pad(trail, 15))
    cache = Cache(tmp_path)
    analyses = []
    for mode, color in (
        ("none", None),
        ("ridges", (255, 215, 0)),
        ("peaks", (0, 255, 255)),
    ):
        text, png = local_imaging.image(
            cache, "arc", width=121, markers=mode, analyze=True
        )
        analyses.append(json.loads(text)["analysis"])
        rgb = np.asarray(Image.open(io.BytesIO(png.data)))
        if color:
            assert np.any(np.all(rgb == color, axis=2))
        else:
            assert np.all(rgb[:, :, 0] == rgb[:, :, 1])
        for key in ("ra_deg", "pa_east_of_north_deg", "flux_njy", "length_arcsec"):
            assert key not in text
    assert len(reads) == 3 and analyses[0] == analyses[1] == analyses[2]
    (group,) = analyses[0]["ridges"]
    assert 70 < group["length_px"] < 80
    assert len(group["members"]) == 7
    assert group["members"][3]["x"] == MID
    assert "peak_sky_positions_unavailable" in json.loads(text)["warnings"]

    products["with_wcs"] = _product("with_wcs", np.pad(trail, 15), _wcs())
    text, _ = local_imaging.image(cache, "with_wcs", width=121, analyze=True)
    screen = json.loads(text)["analysis"]
    center = screen["ridges"][0]["members"][3]
    assert center["ra_deg"] == pytest.approx(150, abs=1e-8)
    assert center["dec_deg"] == pytest.approx(2, abs=1e-8)
    assert all(p["wcs_roundtrip_px"] < 1e-4 for p in screen["peaks"])
    assert all("length_arcsec" not in group for group in screen["ridges"])


def test_inconsistent_wcs_omits_coordinates():
    wcs = _wcs()
    wcs.world_to_pixel = _wcs(1).world_to_pixel
    points = {"P001": {"x": MID, "y": MID}}
    warnings = []
    local_imaging._sky_positions(wcs, points, warnings)
    assert "ra_deg" not in points["P001"] and "dec_deg" not in points["P001"]
    assert "peak_sky_positions_incomplete" in warnings
    with pytest.raises(local_imaging.MissingWCS):
        local_imaging._project(wcs, 150, 2)


def test_max_width_is_legible_without_resampling_science(
    archive, tmp_path, monkeypatch
):
    products, _ = archive
    monkeypatch.setattr(cutout, "SIDE", 301)
    products["one"] = _product("one", np.zeros((301, 301)))
    text, png = local_imaging.image(Cache(tmp_path), "one", width=257, analyze=True)
    info = json.loads(text)
    assert info["display_zoom"] == 2
    assert Image.open(io.BytesIO(png.data)).size == (514, 514)
    assert info["analysis"]["counts"]["total_pixels"] == 257**2


def test_compare_shared_stretch_and_panel_coordinates(archive, tmp_path):
    products, reads = archive
    field = np.zeros((SIDE, SIDE))
    field[MID - 1 : MID + 2, MID - 1 : MID + 2] = 1
    products["one"] = _product("one", field, _wcs())
    products["two"] = _product("two", np.roll(2 * field, 2, axis=1), _wcs(2), "F158")
    cache = Cache(tmp_path)
    text, png = local_imaging.compare_epochs(
        cache, "one", "two", ra=150, dec=2, width=17
    )
    info = json.loads(text)
    left, right = info["panels"]
    assert left["targets"][0]["x"] == pytest.approx(MID)
    assert right["targets"][0]["x"] == pytest.approx(MID + 2)
    assert right["targets"][0]["display_x"] == pytest.approx(510 + 254.5)
    assert {"different_filters", "same_epoch", "unregistered_detector_grids"} <= set(
        info["warnings"]
    )
    image = Image.open(io.BytesIO(png.data))
    assert image.size == (1020, 510)
    assert 0 < image.getpixel((254, 254))[0] < image.getpixel((764, 254))[0] == 255
    text, _ = local_imaging.compare_epochs(
        cache,
        "one",
        "two",
        first_positions=[(MID, MID)],
        second_positions=[(MID + 2, MID)],
    )
    assert "sky_match_unverified" in json.loads(text)["warnings"]
    assert len(reads) == 6


@pytest.mark.parametrize(
    "kwargs",
    [
        {"width": 18},
        {"width": 259},
        {"ra": 10},
        {"dec": 90},
        {"ra": -1, "dec": 0},
        {"ra": 10, "dec": 1, "positions": [(75, 75)]},
        {"positions": []},
        {"positions": [(float("nan"), 30)]},
        {"positions": [(1, 20)]},
        {"markers": "mass"},
    ],
)
def test_invalid_requests_before_transfer(archive, tmp_path, kwargs):
    _, reads = archive
    cache = Cache(tmp_path)
    with pytest.raises(ValueError):
        local_imaging.image(cache, "one", **kwargs)
    assert not reads


def test_compare_requires_two_targets(archive, tmp_path):
    _, reads = archive
    cache = Cache(tmp_path)
    with pytest.raises(ValueError):
        local_imaging.compare_epochs(cache, "one", "one", ra=150, dec=2)
    with pytest.raises(ValueError):
        local_imaging.compare_epochs(cache, "one", "two", first_positions=[(MID, MID)])
    assert not reads
