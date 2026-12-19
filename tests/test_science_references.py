"""Independent numerical controls. All inputs are synthetic, with no network."""

import astropy.units as u
import duckdb
import numpy as np
import pytest
from astropy.coordinates import SkyCoord
from astropy.wcs import WCS

from skylog import footprints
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
