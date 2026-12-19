"""Bounded public Roman WFI discovery without a search history or product writes."""

import json
import re
from datetime import UTC, datetime

import requests

from .footprints import _contains, _vectors, summarize_footprints
from .upstream import IMAGING_FILTERS

_SUFFIX = {"image": "cal.asdf", "catalog": "cat.parquet", "preview": "preview.png"}
_RESOLVER = "https://mastresolver.stsci.edu/Santa-war/query"
_MAX_RESOLUTION = 32768
_MAX_ROWS = 500
_PAGE = 100


class DiscoveryError(ValueError):
    """A discovery failure that is safe to report without raw network details."""


def _now():
    return datetime.now(UTC).isoformat()


def _position(ra, dec):
    if not (
        type(ra) in (int, float)
        and type(dec) in (int, float)
        and 0 <= ra < 360
        and -90 <= dec <= 90
    ):
        raise DiscoveryError(
            "Supply both RA [0, 360) and Dec [-90, 90] in ICRS degrees."
        )
    return {"ra": float(ra), "dec": float(dec), "frame": "ICRS", "units": "deg"}


def resolve_target(target: str | None = None, *, ra=None, dec=None) -> dict:
    """Resolve one name via STScI SANTA/SIMBAD or validate an explicit position."""
    if target is None:
        return {**_position(ra, dec), "target": None, "source": "caller"}
    if ra is not None or dec is not None:
        raise DiscoveryError("Supply either a target name or coordinates.")
    if (
        not isinstance(target, str)
        or len(target) > 128
        or not target.isprintable()
        or not target.strip()
    ):
        raise DiscoveryError(
            "Supply a single target name of 1–128 printable characters."
        )
    name = target.strip()
    try:
        with requests.get(
            _RESOLVER,
            params={"name": name, "resolver": "SIMBAD", "outputFormat": "json"},
            stream=True,
            allow_redirects=False,
            timeout=(5, 15),
        ) as response:
            if response.status_code != 200:
                raise ValueError
            data = response.raw.read(_MAX_RESOLUTION + 1, decode_content=True)
            if len(data) > _MAX_RESOLUTION:
                raise ValueError
            matches = json.loads(data)["resolvedCoordinate"]
            if not isinstance(matches, list):
                raise TypeError
    except Exception:  # noqa: BLE001 - sanitize resolver and transport errors
        raise DiscoveryError(
            "Name resolver unavailable. Supply ICRS coordinates instead."
        ) from None
    if len(matches) != 1:
        raise DiscoveryError(
            "No unique SIMBAD match. Supply a catalog identifier or coordinates."
        )
    row = matches[0]
    if (
        not isinstance(row, dict)
        or row.get("resolver") != "SIMBAD"
        or not isinstance(row.get("searchString"), str)
        or row["searchString"].casefold() != name.casefold()
    ):
        raise DiscoveryError(
            "Unexpected name resolver response. Supply ICRS coordinates."
        )
    return {
        **_position(row.get("ra"), row.get("decl")),
        "target": name,
        "canonical_name": row.get("canonicalName"),
        "source": "STScI SANTA / SIMBAD",
        "checked_at": _now(),
        "resolver_cache_date": row.get("cacheDate"),
    }


def validate_file_set(file_set: str) -> str:
    """Check syntax only. Public product identity comes from the archive manifest."""
    if not isinstance(file_set, str) or not re.fullmatch(
        r"[A-Za-z0-9][A-Za-z0-9_+-]{0,255}", file_set
    ):
        raise DiscoveryError(
            "Supply a single Roman fileSetName without a filename or path."
        )
    return file_set


def _query(params, *, client=None):
    from . import roman

    try:
        rows = roman.search(params, client=client)
        if len(rows) > params["limit"]:
            raise ValueError
        for row in rows:
            validate_file_set(row["fileSetName"])
        return rows
    except Exception:  # noqa: BLE001 - never expose raw Astroquery errors
        raise DiscoveryError(
            "Roman metadata query failed. Coverage is unknown."
        ) from None


def observation(file_set: str) -> dict:
    """Resolve an exact file set without relying on a previous agent's searches."""
    rows = _query({"fileSetName": validate_file_set(file_set), "limit": 2})
    if len(rows) != 1 or rows[0]["fileSetName"] != file_set:
        raise DiscoveryError("MAST did not return a unique matching file set.")
    return rows[0]


def public_product(file_set: str, kind: str) -> dict:
    """Resolve one fixed, public WFI product without returning archive URLs."""
    from . import roman

    validate_file_set(file_set)
    if kind not in _SUFFIX:
        raise DiscoveryError("Choose image, preview or catalog.")
    filename = f"{file_set}_{_SUFFIX[kind]}"
    uri = f"{file_set}/{filename}"
    try:
        products = roman.RomanArchive().get_product_list(file_set)
        matches = [
            dict(row)
            for row in products
            if row["dataset"] == file_set
            and row["filename"] == filename
            and row["uri"] == uri
            and row["access"] == "PUBLIC"
        ]
        if len(matches) != 1:
            raise DiscoveryError(
                "No unique public product of this kind in the MAST manifest."
            )
        row = matches[0]
        size = int(str(row["size"]))
        if size <= 0:
            raise ValueError
    except DiscoveryError:
        raise
    except Exception:  # noqa: BLE001 - omit any signed URLs in upstream errors
        raise DiscoveryError("MAST product manifest unavailable or invalid.") from None
    result = {"file_set": file_set, "uri": uri, "filename": filename, "size": size}
    for field in (
        "calibration_software_version",
        "crds_context_used",
        "crds_software_version",
    ):
        value = row.get(field)
        if (
            value is not None
            and not getattr(value, "mask", False)
            and str(value).strip()
        ):
            result[field] = str(value)
    return result


def _center(row, position):
    try:
        point = _vectors(position["ra"], position["dec"])
        return bool(_contains(row.get("s_region"), point[None, :])[0])
    except ValueError:
        return None


def _criteria(**kwargs):
    from . import roman

    try:
        return roman.criteria(**kwargs)
    except (TypeError, ValueError, AttributeError):
        raise DiscoveryError(
            "Check the program, detector, filter, visit date and cone (0–30 arcmin). "
            "Supply a target, program, coordinates or visit date."
        ) from None


def _page(*, target, ra, dec, radius_arcmin, order_by, limit, offset=0, **scope):
    if type(limit) is not int or not 1 <= limit <= 20:
        raise DiscoveryError("Choose a page size from 1 to 20.")
    band = scope.get("optical_element")
    if band is not None and (
        not isinstance(band, str)
        or band.upper() not in (*IMAGING_FILTERS, "GRISM", "PRISM")
    ):
        raise DiscoveryError("Choose a WFI imaging filter, GRISM or PRISM.")
    position = None
    if any(v is not None for v in (target, ra, dec)):
        position = resolve_target(target, ra=ra, dec=dec)
        ra, dec = position["ra"], position["dec"]
        if radius_arcmin is None:
            radius_arcmin = 3.0
    params = _criteria(
        ra=ra,
        dec=dec,
        radius_arcmin=radius_arcmin,
        offset=offset,
        limit=limit + 1,
        **scope,
    )
    if "optical_element" not in params:
        params["optical_element"] = list(IMAGING_FILTERS)
    if order_by:
        params.update(sort_by=[order_by, "fileSetName"], sort_desc=[True, False])
    rows = _query(params)
    results = rows[:limit]
    if position:
        for row in results:
            row["covers_center"] = _center(row, position)
    truncated = len(rows) > limit
    return {
        "source": "MAST / roman_wfi",
        "checked_at": _now(),
        "target": position,
        "criteria": {**params, "limit": limit},
        "results": results,
        "row_count": len(results),
        "truncated": truncated,
        "next_offset": offset + limit
        if truncated and offset + limit <= 1_000_000
        else None,
        "scope": "Metadata only. Center coverage is geometric and can be unknown. "
        "Visit start and file creation times do not establish public release time.",
    }


def search_archive(
    *,
    target=None,
    ra=None,
    dec=None,
    radius_arcmin=None,
    program=None,
    detector=None,
    optical_element=None,
    limit=5,
    offset=0,
    dataset_category="detector",
    visit_after=None,
) -> dict:
    """Search public Roman metadata in file-set order, probing one extra row."""
    return _page(
        target=target,
        ra=ra,
        dec=dec,
        radius_arcmin=radius_arcmin,
        program=program,
        detector=detector,
        optical_element=optical_element,
        limit=limit,
        offset=offset,
        dataset_category=dataset_category,
        visit_after=visit_after,
        order_by=None,
    )


def latest_observations(
    *,
    target=None,
    ra=None,
    dec=None,
    radius_arcmin=None,
    program=None,
    detector=None,
    optical_element=None,
    limit=5,
    visit_after=None,
    order_by="visit",
    offset=0,
) -> dict:
    """Search detector products by descending visit start or file creation time."""
    if order_by not in ("visit", "file"):
        raise DiscoveryError("Choose order_by='visit' or 'file'.")
    return _page(
        target=target,
        ra=ra,
        dec=dec,
        radius_arcmin=radius_arcmin,
        program=program,
        detector=detector,
        optical_element=optical_element,
        limit=limit,
        offset=offset,
        visit_after=visit_after,
        order_by="visit_start_time" if order_by == "visit" else "filedate",
    )


def survey_region(
    *,
    target=None,
    ra=None,
    dec=None,
    radius_arcmin=3.0,
    filters=None,
    program=None,
    dataset_category="detector",
) -> dict:
    """Survey imaging footprints, reporting failed bands separately from empty ones."""
    from . import roman

    if filters is None:
        filters = IMAGING_FILTERS
    if (
        not isinstance(filters, (list, tuple))
        or not 1 <= len(filters) <= len(IMAGING_FILTERS)
        or any(
            not isinstance(f, str) or f.upper() not in IMAGING_FILTERS for f in filters
        )
    ):
        raise DiscoveryError("Supply 1–8 WFI imaging filters.")
    position = resolve_target(target, ra=ra, dec=dec)
    criteria = {
        "ra": position["ra"],
        "dec": position["dec"],
        "radius_arcmin": radius_arcmin,
        "program": program,
        "dataset_category": dataset_category,
    }
    _criteria(**criteria)
    summaries = {}
    names = set()
    client = roman.RomanArchive()
    for band in dict.fromkeys(f.upper() for f in filters):
        try:
            rows, duplicates, issues = roman.collect_band(
                lambda params: _query(params, client=client),
                band,
                page_size=_PAGE,
                max_rows=_MAX_ROWS,
                **criteria,
            )
        except (ValueError, KeyError):
            summaries[band] = {
                "complete": False,
                "issues": ["archive_query_failed"],
                "coverage": None,
                "center_file_sets": None,
            }
            continue
        names.update(r["fileSetName"] for r in rows)
        centered = [r["fileSetName"] for r in rows if _center(r, position)]
        summaries[band] = {
            "complete": not issues,
            "issues": issues,
            "duplicates": duplicates,
            "coverage": summarize_footprints(
                rows, position["ra"], position["dec"], radius_arcmin
            ),
            "center_file_sets": centered[:20],
            "center_list_truncated": len(centered) > 20,
            "file_set_sample": [r["fileSetName"] for r in rows[:5]],
        }
    return {
        "source": "MAST / roman_wfi",
        "checked_at": _now(),
        "target": position,
        "criteria": criteria,
        "filters": summaries,
        "complete": all(r["complete"] for r in summaries.values()),
        "unique_file_sets": len(names),
        "scope": "Pagination completeness is separate from usable sky coverage. "
        "MAST may change between pages. Depth counts file sets, which can share a visit. "
        "Footprints cannot establish image quality. Failed bands have unknown coverage.",
    }


def check_updates(cache, file_set: str, kind: str = "image") -> dict:
    """Compare cached and current metadata only. No download, refresh or journal."""
    validate_file_set(file_set)
    if kind not in _SUFFIX:
        raise DiscoveryError("Choose image, preview or catalog.")
    entry = cache.lookup(kind, file_set)
    source = public_product(file_set, kind)
    metadata = entry.metadata if entry else {}
    saved = metadata.get("source", {})
    changes = {}
    compared = []

    def compare(prefix, previous, current, fields):
        for field in fields:
            before, now = previous.get(field), current.get(field)
            if before is None or now is None:
                continue
            key = f"{prefix}.{field}"
            compared.append(key)
            if before != now:
                changes[key] = {"cached": before, "archive": now}

    if isinstance(saved, dict):
        compare(
            "source",
            saved,
            source,
            (
                "size",
                "calibration_software_version",
                "crds_context_used",
                "crds_software_version",
            ),
        )
    prior = metadata.get("observation")
    if isinstance(prior, dict):
        compare(
            "observation",
            prior,
            observation(file_set),
            (
                "filedate",
                "data_release_id",
                "calibration_software_version",
                "crds_context",
            ),
        )
    return {
        "file_set": file_set,
        "kind": kind,
        "checked_at": _now(),
        "source": source,
        "cached_sha256": entry.sha256 if entry else None,
        "status": "metadata_changed"
        if changes
        else ("unknown" if entry else "not_cached"),
        "compared_fields": compared,
        "changes": changes,
        "scope": "MAST can replace prompt products. Matching metadata cannot verify "
        "identical bytes. Refresh explicitly to retrieve the latest available copy.",
    }
