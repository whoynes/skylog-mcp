"""Bounded Roman WFI detector metadata searches. No product downloads."""

import math
import re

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


def criteria(program: int, *, detector=None, optical_element=None, limit=5):
    if program <= 0 or not 1 <= limit <= 100:
        raise ValueError("Use a positive program number and a limit of 1–100.")
    params = {"program": program, "dataset_category": "detector", "limit": limit}
    if detector is not None:
        if not re.fullmatch(r"WFI(0[1-9]|1[0-8])", detector.upper()):
            raise ValueError("Detector must be WFI01 through WFI18.")
        params["detector"] = detector.upper()
    if optical_element is not None:
        if not re.fullmatch(r"[A-Z0-9]{1,16}", optical_element.upper()):
            raise ValueError("Use a single optical element, e.g. F146.")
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
        results.append(result)
    return results
