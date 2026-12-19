"""Bounded Roman WFI detector and skycell metadata searches. No product downloads."""

import math
import re
from datetime import date

from astropy.coordinates import SkyCoord
from astropy.table import Table
from astroquery.mast import MastMissionsClass
from requests.adapters import HTTPAdapter

ENDPOINT = "https://mast.stsci.edu/search/roman_wfi/api/v0.1/retrieve_product"
_COLUMNS_URL = "https://mast.stsci.edu/search/util/api/v0.1/column_list"

COLUMNS = (
    "fileSetName",
    "dataset_category",
    "filedate",
    "data_release_id",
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


class _TimeoutAdapter(HTTPAdapter):
    """Astroquery's MAST transport checks elapsed time only after a POST returns."""

    def __init__(self, read_timeout):
        super().__init__()
        self.read_timeout = read_timeout

    def send(self, request, **kwargs):
        if kwargs.get("timeout") is None:
            kwargs["timeout"] = (5, self.read_timeout)
        return super().send(request, **kwargs)


class RomanArchive(MastMissionsClass):
    """Apply finite connect and read timeouts to this Roman session only."""

    def __init__(self, *, read_timeout=30):
        super().__init__(mission="roman_wfi")
        self._session.mount("https://", _TimeoutAdapter(read_timeout))
        self._session.max_redirects = 0

    def get_column_list(self):
        # Astroquery 0.4.12 bypasses the mission session for this separate GET.
        if self.mission not in self.columns:
            response = self._session.get(
                _COLUMNS_URL, params={"mission": self.mission}, timeout=(5, 30)
            )
            response.raise_for_status()
            self.columns[self.mission] = Table(
                rows=[
                    (row["column_name"], row["qual_type"], row["description"])
                    for row in response.json()
                ],
                names=("name", "data_type", "description"),
            )
        return self.columns[self.mission]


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
        # Descending date sorts across a program can take over 30 s at MAST.
        client = RomanArchive(read_timeout=75 if params.get("sort_desc") else 30)
    if "coordinates" in params:
        position = SkyCoord(params["coordinates"], unit="deg", frame="icrs")
        params = {**params, "coordinates": position}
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
        if params.get("dataset_category") == "skycell":
            result.setdefault("dataset_category", "skycell")
        results.append(result)
    return results


def collect_band(search_page, band, *, page_size, max_rows, **criteria_args):
    """Read bounded pages for one imaging band, independent of any storage model."""
    seen = {}
    offset = duplicates = 0
    problems = set()
    while offset <= max_rows:
        # Probe for one more row when the last allowed page is exactly full.
        limit = min(page_size, max_rows - offset) or 1
        params = criteria(
            optical_element=band, limit=limit, offset=offset, **criteria_args
        )
        rows = search_page(params)
        if len(rows) > limit:
            raise ValueError("Archive page exceeded requested size")
        if offset == max_rows:
            if rows:
                problems.add("page_limit")
            break
        previous_count = len(seen)
        for row in rows:
            name = row["fileSetName"]
            if (
                not isinstance(name, str)
                or len(name) > 512
                or not name.strip()
                or name != name.strip()
                or row.get("optical_element") != band
                or row.get("dataset_category", "detector")
                != criteria_args["dataset_category"]
            ):
                raise ValueError("Unexpected archive identity or filter")
            if name in seen:
                duplicates += 1
                if row.get("s_region") != seen[name].get("s_region"):
                    problems.add("conflicting_footprints")
                continue
            seen[name] = row
        if rows and len(seen) == previous_count:
            problems.add("repeated_page")
            break
        if len(rows) < limit:
            break
        offset += limit
    return list(seen.values()), duplicates, sorted(problems)
