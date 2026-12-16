from typing import get_args

import pytest

from skylog.column_units import describe_scalar
from skylog.selection import NumericColumn


@pytest.mark.parametrize(
    ("version", "absent"),
    [("0.20.2", {"det_template", "det_significance"}), ("1.2.0", set())],
)
def test_all_selection_scalars_are_accounted_for(version, absent):
    for column in (*get_args(NumericColumn), "label"):
        definition = describe_scalar(column, version)
        if column in absent:
            assert definition is None
        else:
            assert definition is not None
            assert definition.keys() == {"meaning", "unit", "caveats"}
            assert definition["meaning"]
            assert isinstance(definition["caveats"], list)


@pytest.mark.parametrize("version", ["0.20.2", "1.2.0"])
@pytest.mark.parametrize(
    ("column", "unit"),
    [
        ("ra", "deg"),
        ("dec", "deg"),
        ("x_centroid", "pix"),
        ("y_centroid", "pix"),
        ("semimajor", "arcsec"),
        ("semiminor", "arcsec"),
        ("fwhm", "arcsec"),
        ("nn_distance", "arcsec"),
        ("orientation_pix", "deg"),
        ("orientation_sky", "deg"),
        ("ellipticity", None),
        ("label", None),
        ("is_extended", None),
        ("aper04_flux", "nJy"),
        ("aper04_flux_err", "nJy"),
        ("kron_flux", "nJy"),
        ("kron_flux_err", "nJy"),
        ("kron_abmag", "mag(AB)"),
        ("kron_abmag_err", "mag(AB)"),
    ],
)
def test_pinned_units(column, unit, version):
    assert describe_scalar(column, version)["unit"] == unit


@pytest.mark.parametrize("version", ["0.20.2", "1.2.0"])
def test_aperture_errors_refer_to_the_same_angular_radius(version):
    for column in ("aper04_flux", "aper04_flux_err"):
        assert "radius 0.4 arcsec" in describe_scalar(column, version)["meaning"]


def test_matched_filter_definitions_are_local_to_the_template_bank():
    template = describe_scalar("det_template", "1.2.0")
    significance = describe_scalar("det_significance", "1.2.0")
    assert template["unit"] is None
    assert "Zero-based index" in template["meaning"]
    assert significance["unit"] == "sigma"
    assert "empirical noise" in significance["caveats"][0]


def test_sky_orientation_records_release_specific_geometry():
    legacy = describe_scalar("orientation_sky", "0.20.2")
    current = describe_scalar("orientation_sky", "1.2.0")
    assert "image center" in legacy["caveats"][0]
    assert "(-90, 90]" in current["caveats"][0]


@pytest.mark.parametrize("version", ["0.20.2", "1.2.0"])
@pytest.mark.parametrize(
    "column", ["RA", "aper_04_flux", "aper04_f184_flux", "xcentroid"]
)
def test_unknown_names_remain_unknown(column, version):
    assert describe_scalar(column, version) is None


@pytest.mark.parametrize("version", ["1.2", "1.2.0rc1", "1.2.1", "unspecified"])
def test_unknown_releases_remain_unknown(version):
    assert describe_scalar("ra", version) is None


def test_caveats_are_independent_between_calls():
    first = describe_scalar("x_centroid", "1.2.0")
    first["caveats"].clear()
    assert describe_scalar("x_centroid", "1.2.0")["caveats"]
