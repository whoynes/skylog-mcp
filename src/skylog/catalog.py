"""Input checks and matching for verified Roman catalogs."""

from pathlib import Path


class CatalogInputError(ValueError):
    """Safe client guidance. Use only controlled text and allowlisted fields."""


def require_distinct_bands(left: dict, right: dict):
    """Reject unknown or identical bands even before a cold download."""
    from .instruments import AREA

    bands = [item.get("optical_element") for item in (left, right)]
    known = {
        band for detector in AREA["detectors"].values() for band in detector["peak_m2"]
    }
    if len(set(bands)) != 2 or not known.issuperset(bands):
        raise CatalogInputError(
            "Two distinct recorded WFI imaging filters are required."
        )


def match_verified(
    a: Path, left: dict, b: Path, right: dict, radius_arcsec: float, limit: int
):
    """Compare verified products using their recorded imaging filters."""
    from .matching import match_sources

    require_distinct_bands(left, right)
    if left["sha256"].lower() == right["sha256"].lower():
        raise CatalogInputError("Both inputs refer to the same catalog.")
    return {
        "inputs": {"first": left, "second": right},
        "coordinates": "Catalog ra, dec assumed ICRS degrees",
        "photometry": "Unconverted catalog values. Verify flux units, AB magnitudes and errors against the product schema.",
        "limitations": (
            "Positional candidates only. No epoch propagation, astrometric correction, "
            "quality cuts or depth and footprint matching. Check flags and uncertainties."
        ),
        **match_sources(a, b, radius_arcsec, limit),
    }
