"""Input checks and matching for verified Roman catalogs."""

from pathlib import Path

from .upstream import IMAGING_FILTERS


class CatalogInputError(ValueError):
    """Safe client guidance. Use only controlled text and allowlisted fields."""


def catalog_connection():
    """Use the same bounded in-memory DuckDB session policy for all catalogs."""
    import duckdb

    return duckdb.connect(
        ":memory:",
        config={
            "threads": "1",
            "memory_limit": "256MB",
            "max_temp_directory_size": "0B",
        },
    )


def require_distinct_bands(left: dict, right: dict):
    """Reject unknown or identical bands even before a cold download."""
    bands = [item.get("optical_element") for item in (left, right)]
    if bands[0] == bands[1] or any(band not in IMAGING_FILTERS for band in bands):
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
