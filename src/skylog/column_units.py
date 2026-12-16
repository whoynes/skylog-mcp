"""Scalar definitions for the pinned Roman L2/L3 single-band source catalogs."""

from __future__ import annotations

from typing import NamedTuple, TypedDict


class ScalarDescription(TypedDict):
    meaning: str
    unit: str | None
    caveats: list[str]


class _Column(NamedTuple):
    meaning: str
    unit: str | None = None
    caveats: tuple[str, ...] = ()


_ZERO_INDEXED = ("Pixel coordinate 0 is the center of the first pixel.",)
_ONE_SIGMA = ("The uncertainty is reported at one sigma.",)

_COMMON = {
    "label": _Column(
        "Integer identifier of the source segment in the segmentation image.",
        caveats=("The label is local to the product's segmentation image.",),
    ),
    "ra": _Column("Right ascension of the source centroid in ICRS.", "deg"),
    "dec": _Column("Declination of the source centroid in ICRS.", "deg"),
    "x_centroid": _Column(
        "Column coordinate of the centroid from detection-image moments.",
        "pix",
        _ZERO_INDEXED,
    ),
    "y_centroid": _Column(
        "Row coordinate of the centroid from detection-image moments.",
        "pix",
        _ZERO_INDEXED,
    ),
    "ellipticity": _Column(
        "Departure from circularity in pixel-frame second moments. The reviewed Photutils code uses 1 - semiminor / semimajor.",
        caveats=(
            "The Roman column description reverses this ratio. Check the actual Photutils version and axis values before use.",
            "Pixel geometry and the PSF affect this quantity. It is not a calibrated shear.",
        ),
    ),
    "orientation_pix": _Column(
        "Angle counterclockwise from the positive image X axis to the source major axis.",
        "deg",
    ),
    "semimajor": _Column("Source semimajor axis length from image moments.", "arcsec"),
    "semiminor": _Column("Source semiminor axis length from image moments.", "arcsec"),
    "fwhm": _Column(
        "Circularized full width at half maximum derived from the two moment axes.",
        "arcsec",
    ),
    "nn_distance": _Column(
        "Projected centroid distance to the nearest neighbor within the catalog.",
        "arcsec",
        (
            "Neighbors are searched in the image pixel plane and distances use the pixel scale.",
        ),
    ),
    "sharpness": _Column(
        "DAOFind sharpness statistic evaluated at the source position."
    ),
    "roundness1": _Column(
        "DAOFind symmetry-based roundness statistic at the source position."
    ),
    "kron_flux": _Column(
        "Flux density measured in the elliptical Kron aperture.", "nJy"
    ),
    "kron_flux_err": _Column(
        "Uncertainty in the Kron aperture flux density.", "nJy", _ONE_SIGMA
    ),
    "kron_abmag": _Column(
        "AB magnitude derived from the elliptical Kron aperture flux.", "mag(AB)"
    ),
    "kron_abmag_err": _Column(
        "Uncertainty in the Kron AB magnitude.", "mag(AB)", _ONE_SIGMA
    ),
    "aper04_flux": _Column(
        "Flux density in a circular aperture of radius 0.4 arcsec.", "nJy"
    ),
    "aper04_flux_err": _Column(
        "Uncertainty in the flux density in a circular aperture of radius 0.4 arcsec.",
        "nJy",
        _ONE_SIGMA,
    ),
}

_RELEASE_COLUMNS = {
    "0.20.2": {
        **_COMMON,
        "orientation_sky": _Column(
            "Position angle of the source major axis east of celestial north.",
            "deg",
            (
                "The WCS angle is evaluated at the image center and the result is unwrapped.",
            ),
        ),
        "is_extended": _Column(
            "Boolean indicator that the source appears extended relative to a point source.",
            caveats=(
                "Uses the 0.4-to-0.2 arcsec aperture flux ratio and a fixed F213 placeholder.",
            ),
        ),
    },
    "1.2.0": {
        **_COMMON,
        "orientation_sky": _Column(
            "Position angle of the source major axis east of celestial north.",
            "deg",
            ("The local WCS transformation yields angles in the interval (-90, 90].",),
        ),
        "det_template": _Column(
            "Zero-based index of the matched-filter template that detected the source.",
            caveats=(
                "Prompt catalogs only. The index refers to the templates used for detection.",
            ),
        ),
        "det_significance": _Column(
            "Peak matched-filter detection significance for the source.",
            "sigma",
            (
                "Prompt catalogs only. The template signal-to-noise is normalized by its empirical noise.",
            ),
        ),
        "is_extended": _Column(
            "Boolean indicator that the source appears extended relative to a point source.",
            caveats=(
                "Uses the 0.4-to-0.2 arcsec aperture flux ratio and a point-source encircled-energy model.",
                "If that model is unavailable, the flag is false for all sources.",
            ),
        ),
    },
}


def describe_scalar(column: str, romancal_version: str) -> ScalarDescription | None:
    """Return the definition for an exact column name and romancal release."""
    definition = _RELEASE_COLUMNS.get(romancal_version, {}).get(column)
    if definition is None:
        return None
    return ScalarDescription(
        meaning=definition.meaning,
        unit=definition.unit,
        caveats=list(definition.caveats),
    )
