"""Bounded Roman WFI detector and skycell metadata searches. No product downloads."""

import math
import re
from datetime import date

COLUMNS = (
    "fileSetName",
    "detector",
    "productLevel",
    "optical_element",
    "exposure_time",
    "exposure_start_time",
    "exposure_end_time",
    "program",
    "program_title",
    "program_category",
    "visit_id",
    "visit_start_time",
    "pa_aperture",
    "ra",
    "dec",
    "target_ra",
    "target_dec",
    "guide_mode",
    "exposure_truncated",
    "engineering_quality",
    "good_pixel_fraction",
    "calibration_software_version",
    "crds_context",
)


def criteria(
    program: int | None = None,
    *,
    detector=None,
    optical_element=None,
    limit=5,
    dataset_category="detector",
    offset=0,
    ra=None,
    dec=None,
    radius_arcmin=None,
    visit_after=None,
):
    if (program is not None and program <= 0) or not 1 <= limit <= 100:
        raise ValueError("Use a positive program number and a limit of 1–100.")
    if dataset_category not in ("detector", "skycell"):
        raise ValueError("Choose detector or skycell.")
    params = {"dataset_category": dataset_category, "limit": limit}
    if program is not None:
        params["program"] = program
    if visit_after is not None:
        if (
            dataset_category != "detector"
            or date.fromisoformat(visit_after).isoformat() != visit_after
        ):
            raise ValueError("Use a detector visit date in YYYY-MM-DD format.")
        params["visit_start_time"] = ">" + visit_after
    if any(v is not None for v in (ra, dec, radius_arcmin)):
        if (
            ra is None
            or dec is None
            or radius_arcmin is None
            or not (0 <= ra < 360 and -90 <= dec <= 90 and 0 < radius_arcmin <= 30)
        ):
            raise ValueError(
                "Supply ICRS RA and Dec in degrees and a radius up to 30 arcmin."
            )
        params.update(coordinates=f"{ra:.12f} {dec:+.12f}", radius=radius_arcmin)
    if program is None and visit_after is None and ra is None:
        raise ValueError("Supply a program, sky position or visit date.")
    if not 0 <= offset <= 1_000_000:
        raise ValueError("Offset must be between 0 and 1000000.")
    params.update(offset=offset, sort_by="fileSetName")
    if dataset_category == "skycell" and detector is not None:
        raise ValueError("Stacked skycells span detectors. Omit detector.")
    if detector is not None:
        if not re.fullmatch(r"WFI(0[1-9]|1[0-8])", detector.upper()):
            raise ValueError("Detector must be WFI01 through WFI18.")
        params["detector"] = detector.upper()
    if optical_element is not None:
        if not re.fullmatch(r"[A-Z0-9]{1,16}", optical_element.upper()):
            raise ValueError("Use a single optical element, e.g. F146.")
        if dataset_category == "skycell" and optical_element.upper() in {
            "GRISM",
            "PRISM",
        }:
            raise ValueError("Use detector mode for slitless spectroscopy.")
        params["optical_element"] = optical_element.upper()
    return params


def search(params, *, client=None):
    if client is None:
        from astroquery.mast import MastMissions

        client = MastMissions(mission="roman_wfi")
    table = client.query_criteria(select_cols=list(COLUMNS), **params)
    # MAST also returns ArchiveFileID and s_region. Astropy may mask nulls.
    results = []
    for row in table:
        result = {}
        for name, value in dict(row).items():
            if getattr(value, "mask", False):
                value = None
            elif hasattr(value, "item"):
                value = value.item()
            if isinstance(value, float) and not math.isfinite(value):
                value = None
            if hasattr(value, "isoformat"):
                value = value.isoformat()
            result[name] = value
        if not result.get("fileSetName"):
            raise ValueError("MAST returned a row without a fileSetName.")
        if params["dataset_category"] == "skycell":
            result["dataset_category"] = "skycell"
        results.append(result)
    return results
