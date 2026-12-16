"""Regional WFI coverage from recorded, bounded MAST metadata pages."""

from . import ledger, roman
from .footprints import summarize_footprints
from .instruments import AREA
from .planning import admit_catalogs, plan_catalogs

_FILTERS = {name for det in AREA["detectors"].values() for name in det["peak_m2"]}
_PAGE = 100
_MAX_ROWS = 500


def _collect(conn, agent, band, **criteria):
    seen = {}
    ids = []
    offset = duplicates = 0
    problems = set()
    while offset <= _MAX_ROWS:
        # An exactly full final page needs a one-row probe to detect truncation.
        limit = min(_PAGE, _MAX_ROWS - offset) or 1
        params = roman.criteria(
            optical_element=band, limit=limit, offset=offset, **criteria
        )
        rows = roman.search(params)
        if len(rows) > limit:
            raise ValueError("Archive page exceeded requested size")
        ids.append(
            ledger.record_search(
                conn,
                agent=agent,
                criteria={"mission": "roman_wfi", **params},
                results=rows,
            )
        )
        if offset == _MAX_ROWS:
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
                != criteria["dataset_category"]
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
    coverage = summarize_footprints(
        list(seen.values()), criteria["ra"], criteria["dec"], criteria["radius_arcmin"]
    )
    return {
        "search_ids": ids,
        "duplicates": duplicates,
        "issues": sorted(problems),
        "complete": not problems,
        "file_set_sample": list(seen)[:20],
        "coverage": coverage,
    }, list(seen)


def region_report(
    conn,
    agent,
    *,
    ra,
    dec,
    radius_arcmin,
    filters,
    program=None,
    dataset_category="skycell",
    budget_bytes=None,
    purpose=None,
):
    """Keep category and band separate and never plan a truncated region."""
    if purpose is not None and (
        budget_bytes is None or not 1 <= len(purpose.strip()) <= 500
    ):
        raise ValueError("Regional admission requires a budget and a purpose")
    if not 1 <= len(filters) <= 5 or any(len(item) > 16 for item in filters):
        raise ValueError("Supply one to five WFI imaging filters")
    bands = list(dict.fromkeys(item.upper() for item in filters))
    if not _FILTERS.issuperset(bands):
        raise ValueError("Expected WFI imaging filters")
    if budget_bytes is not None and (
        dataset_category != "skycell" or not 0 <= budget_bytes <= 2**63 - 1
    ):
        raise ValueError("Supply a nonnegative skycell catalog budget")
    criteria = {
        "ra": ra,
        "dec": dec,
        "radius_arcmin": radius_arcmin,
        "program": program,
        "dataset_category": dataset_category,
    }
    summaries = {}
    names = []
    # Concurrent searches acquire observation keys in the same filter order.
    for band in sorted(bands):
        summaries[band], selected = _collect(conn, agent, band, **criteria)
        names.extend(selected)
    complete = all(item["complete"] for item in summaries.values())
    result = {
        "criteria": criteria,
        "filters": summaries,
        "complete": complete,
        "unique_file_sets": len(set(names)),
        "scope": "ICRS degrees. Complete means pagination finished, not full sky coverage. "
        "MAST pages are not a frozen snapshot. Depth counts distinct file sets, not independent visits. "
        "Fractions describe usable footprints only. No products are downloaded.",
    }
    if budget_bytes is not None:
        blockers = []
        if not complete:
            blockers.append("incomplete_region")
        if len(set(names)) != len(names):
            blockers.append("conflicting_filters")
        if not names:
            blockers.append("empty_region")
        if len(names) > 150:
            blockers.append("catalog_limit")
        if blockers:
            result["plan"] = {
                "dry_run": purpose is None,
                "eligible": False,
                "blockers": blockers,
            }
            if purpose is not None:
                result["plan"]["admitted"] = False
        elif purpose is not None:
            result["plan"] = admit_catalogs(
                conn, names, budget_bytes, agent=agent, purpose=purpose
            )
        else:
            result["plan"] = plan_catalogs(conn, names, budget_bytes)
    return result
