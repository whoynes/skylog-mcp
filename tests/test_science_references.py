"""Independent numerical controls. All inputs are synthetic, with no network."""

from datetime import datetime, timedelta

import astropy.units as u
import duckdb
import erfa
import numpy as np
import pytest
from astropy.coordinates import SkyCoord
from astropy.stats import circmoment
from astropy.wcs import WCS

from skylog import compare, footprints, instruments
from skylog.selection import CatalogSelection, select_sources


@pytest.mark.parametrize(("ra", "dec"), [(359.999, -30), (12, 89.97), (72, -89.98)])
def test_spherical_polygon_against_astropy_tan_wcs(ra, dec):
    # A rotated, offset TAN image has straight edges in its tangent plane
    # and great-circle edges on the sky. Use WCSLIB's inverse for the oracle.
    wcs = WCS(naxis=2)
    wcs.wcs.ctype = ["RA---TAN", "DEC--TAN"]
    wcs.wcs.crpix = [34.5, 29.5]
    wcs.wcs.crval = [ra, dec]
    wcs.wcs.cd = [[-0.001, 0.0004], [0.0004, 0.001]]
    wcs.pixel_shape = (100, 80)
    corners = wcs.calc_footprint(center=False)
    region = "POLYGON ICRS " + " ".join(map(str, corners.ravel()))
    points = footprints._samples(ra, dec, 5)
    sky = SkyCoord(
        x=points[:, 0], y=points[:, 1], z=points[:, 2], representation_type="cartesian"
    )
    sky.representation_type = "spherical"
    # calc_footprint(center=False) uses the outer pixel edges in FITS
    # coordinates. In zero-based pixels those edges are -0.5 and n-0.5.
    # SkyCoord.contained_by uses (0, n), shifted half a pixel from this box.
    x, y = wcs.world_to_pixel(sky)
    expected = (x >= -0.5) & (x <= 99.5) & (y >= -0.5) & (y <= 79.5)
    assert expected.any() and not expected.all()
    assert np.array_equal(footprints._contains(region, points), expected)
    distance = SkyCoord(ra * u.deg, dec * u.deg).separation(sky).arcmin
    assert np.array_equal(
        footprints._contains(f"CIRCLE ICRS {ra} {dec} 0.04", points), distance <= 2.4
    )
    assert distance.max() < 5
    # Independent area control for a centered cap.
    assert np.mean(distance[1:] <= 2.5) == pytest.approx(0.25, abs=0.001)


def test_duckdb_cone_against_astropy_separation(tmp_path):
    center = SkyCoord(359.999 * u.deg, 89.98 * u.deg)
    distances = np.array([0, 0.01, 0.99, 1.001, 1.1, 30])
    stars = center.directional_offset_by(
        np.arange(6) * 61 * u.deg, distances * u.arcmin
    )
    path = tmp_path / "sky.parquet"
    with duckdb.connect() as db:
        db.execute("CREATE TABLE sources(label INTEGER,ra DOUBLE,dec DOUBLE)")
        db.executemany(
            "INSERT INTO sources VALUES (?,?,?)",
            [(i, float(c.ra.deg), float(c.dec.deg)) for i, c in enumerate(stars)],
        )
        db.execute("COPY sources TO ? (FORMAT PARQUET)", [str(path)])
    result = select_sources(
        path,
        CatalogSelection(cone={"ra": 359.999, "dec": 89.98, "radius_arcmin": 1}),
        10,
    )
    assert [row["label"] for row in result["sample"]] == np.flatnonzero(
        center.separation(stars).arcmin <= 1
    ).tolist()


def test_spin_two_morphology_against_astropy_circular_moment(tmp_path):
    angles = np.array([1.0, 25.0, 91.0, 179.0, 205.0])
    weights = np.array([0.55, 0.15, 0.3, 0.8, 0.2])
    path = tmp_path / "shapes.parquet"
    with duckdb.connect() as db:
        db.execute(
            "CREATE TABLE cat(x_centroid DOUBLE,y_centroid DOUBLE,det_significance DOUBLE,ellipticity DOUBLE,orientation_pix DOUBLE)"
        )
        db.executemany(
            "INSERT INTO cat VALUES (500,500,10,?,?)",
            list(zip(weights.tolist(), angles.tolist(), strict=True)),
        )
        db.execute("COPY cat TO ? (FORMAT PARQUET)", [str(path)])
    _, _, _, morphology = compare._catalog_stats(path)
    measured = compare._morphology(morphology[10])
    # Astropy normalizes by total weight. Skylog averages over detections.
    _, length = circmoment(np.deg2rad(angles), p=2, weights=weights)
    assert measured["coherent_ellipticity"] == pytest.approx(
        length * weights.mean(), abs=1e-12
    )
    assert measured["median_ellipticity"] == pytest.approx(np.median(weights))


def test_small_angle_scatter_against_erfa_rotation_vectors():
    # Symmetric excursions about a known center. Use exact relative rotations
    # to check the small-angle approximation, including its arcsecond scale.
    start = datetime(2026, 1, 1)
    amplitudes = np.linspace(-30, 30, 41)
    axis = np.array([2.0, -1.0, 3.0]) / np.sqrt(14.0)
    radians = np.deg2rad(amplitudes / 3600)
    matrices = erfa.rv2m(radians[:, None] * axis)
    vectors = erfa.rm2v(matrices)
    exact = np.rad2deg(np.linalg.norm(vectors, axis=1)) * 3600
    q = np.column_stack((np.sin(radians[:, None] / 2) * axis, np.cos(radians / 2)))
    q[::3] *= -1

    class Attitude:
        def query_mnemonic(self, name, *_):
            index = instruments.CHANNELS.index(name)
            return [
                (
                    (start + timedelta(seconds=i / 4)).isoformat(),
                    "ENG" if index == 4 else float(row[index]),
                )
                for i, row in enumerate(q)
            ]

    row = {
        "fileSetName": "fixture",
        "exposure_start_time": start.isoformat(),
        "exposure_end_time": (start + timedelta(seconds=10)).isoformat(),
    }
    result = instruments.measure(row, Attitude())
    for key, values in (
        ("attitude_rms_arcsec", exact),
        ("trimmed_2s_rms_arcsec", exact[8:-8]),
    ):
        assert result[key] == pytest.approx(np.sqrt(np.mean(values**2)), rel=1e-8)
