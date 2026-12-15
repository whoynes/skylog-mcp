"""Position-only matching of two verified, local Roman source catalogs."""

import math
from collections import defaultdict
from itertools import product
from pathlib import Path

import duckdb

from .catalog import CatalogInputError

_MAX_ROWS = 100_000
_MAX_COMPARISONS = 1_000_000
_NEIGHBORS = tuple(product((-1, 0, 1), repeat=3))
_PHOTOMETRY = (
    "aper04_flux",
    "aper04_flux_err",
    "kron_flux",
    "kron_flux_err",
    "kron_abmag",
    "kron_abmag_err",
)


def _load(db, path):
    columns = {
        row[0]: row[1]
        for row in db.execute(
            "DESCRIBE SELECT * FROM read_parquet(?)", [str(path)]
        ).fetchall()
    }
    if not {"label", "ra", "dec"} <= columns.keys():
        raise ValueError("each catalog requires label, ra and dec columns")
    photometry = [key for key in _PHOTOMETRY if key in columns]
    if columns["label"] == "VARCHAR":
        label = "left(label, 129)"
    elif columns["label"] in {
        "TINYINT",
        "SMALLINT",
        "INTEGER",
        "BIGINT",
        "UTINYINT",
        "USMALLINT",
        "UINTEGER",
        "UBIGINT",
        "HUGEINT",
        "UHUGEINT",
    }:
        label = "label"
    else:
        raise ValueError("catalog labels must be integers or strings")
    # Only fixed column names enter SQL. File row numbers disambiguate repeated labels.
    fields = ", ".join(
        f"TRY_CAST({key} AS DOUBLE)" for key in ["ra", "dec", *photometry]
    )
    db.execute(
        f"SELECT file_row_number, {label}, {fields} "
        "FROM read_parquet(?, file_row_number=true) LIMIT ?",
        [str(path), _MAX_ROWS + 1],
    )
    rows = db.fetchall()
    if len(rows) > _MAX_ROWS:
        raise CatalogInputError(
            f"matching supports at most {_MAX_ROWS} rows per catalog"
        )
    sources = []
    vectors = []
    for row_id, label, ra, dec, *values in sorted(rows, key=lambda row: row[0]):
        if isinstance(label, str) and len(label) > 128:
            raise ValueError("catalog text labels must be at most 128 characters")
        if ra is None or dec is None or not (0 <= ra < 360 and -90 <= dec <= 90):
            continue
        ra_rad, dec_rad = math.radians(ra), math.radians(dec)
        cos_dec = 0.0 if abs(dec) == 90 else math.cos(dec_rad)
        vectors.append(
            (cos_dec * math.cos(ra_rad), cos_dec * math.sin(ra_rad), math.sin(dec_rad))
        )
        source = {"row_index": row_id, "label": label, "ra": ra, "dec": dec}
        for key, value in zip(photometry, values):
            source[key] = value if value is not None and math.isfinite(value) else None
        sources.append(source)
    return len(rows), sources, vectors


def _cell(vector, width):
    return tuple(math.floor(component / width) for component in vector)


class _Candidates:
    """Per-source count and nearest neighbor, with exact ties broken by row order."""

    def __init__(self, size):
        self.counts = [0] * size
        self.nearest = [-1] * size
        self.distances = [math.inf] * size

    def record(self, index, neighbor, distance):
        self.counts[index] += 1
        if (distance, neighbor) < (self.distances[index], self.nearest[index]):
            self.nearest[index] = neighbor
            self.distances[index] = distance


def match_sources(first: Path, second: Path, radius_arcsec: float, limit: int) -> dict:
    """Report unique pairs and competing or missing counterparts in each direction."""
    if (
        isinstance(radius_arcsec, bool)
        or not isinstance(radius_arcsec, (int, float))
        or not 0 < radius_arcsec <= 60
    ):
        raise ValueError("radius_arcsec must be positive and at most 60")
    if isinstance(limit, bool) or not isinstance(limit, int) or not 0 <= limit <= 100:
        raise ValueError("limit must be between 0 and 100")
    with duckdb.connect(
        config={
            "threads": "1",
            "memory_limit": "256MB",
            "max_temp_directory_size": "0B",
        }
    ) as db:
        n_first, first_rows, first_vectors = _load(db, first)
        n_second, second_rows, second_vectors = _load(db, second)

    chord = 2 * math.sin(math.radians(radius_arcsec / 3600) / 2)
    # Rounding in the two sky-to-vector conversions can move an exact
    # boundary pair by a few ulps. Use the same tolerance for cell lookup.
    chord += 8 * math.ulp(1.0)
    width = max(chord, 1e-12) * (1 + 1e-12)
    cells = defaultdict(list)
    for j, vector in enumerate(second_vectors):
        cells[_cell(vector, width)].append(j)
    left, right = _Candidates(len(first_rows)), _Candidates(len(second_rows))
    comparisons = 0
    for i, vector in enumerate(first_vectors):
        x, y, z = _cell(vector, width)
        for dx, dy, dz in _NEIGHBORS:
            neighbors = cells.get((x + dx, y + dy, z + dz), ())
            comparisons += len(neighbors)
            if comparisons > _MAX_COMPARISONS:
                raise CatalogInputError(
                    f"matching exceeds {_MAX_COMPARISONS} nearby comparisons"
                )
            for j in neighbors:
                distance = math.dist(vector, second_vectors[j])
                if distance <= chord:
                    left.record(i, j, distance)
                    right.record(j, i, distance)

    counts = {"candidate_pairs": sum(left.counts)}
    samples = {
        "matched": [],
        "unmatched_first": [],
        "unmatched_second": [],
        "ambiguous_first": [],
        "ambiguous_second": [],
    }
    for side, total, sources, others, own, opposite in (
        ("first", n_first, first_rows, second_rows, left, right),
        ("second", n_second, second_rows, first_rows, right, left),
    ):
        tally = {
            "total": total,
            "invalid": total - len(sources),
            "matched": 0,
            "unmatched": 0,
            "ambiguous": 0,
        }
        counts[side] = tally
        for i, candidates in enumerate(own.counts):
            if candidates == 0:
                tally["unmatched"] += 1
                group = samples[f"unmatched_{side}"]
                if len(group) < limit:
                    group.append(sources[i])
                continue
            j = own.nearest[i]
            unique = candidates == 1 and opposite.counts[j] == 1
            tally["matched" if unique else "ambiguous"] += 1
            group = samples["matched"] if unique else samples[f"ambiguous_{side}"]
            if len(group) >= limit or (unique and side == "second"):
                continue
            separation = math.degrees(2 * math.asin(own.distances[i] / 2)) * 3600
            if unique:
                group.append(
                    {
                        "first": sources[i],
                        "second": others[j],
                        "separation_arcsec": separation,
                    }
                )
            else:
                group.append(
                    {
                        "source": sources[i],
                        "nearest": others[j],
                        "candidate_count": candidates,
                        "nearest_candidate_count": opposite.counts[j],
                        "separation_arcsec": separation,
                    }
                )
    counts["matched_pairs"] = counts["first"]["matched"]
    return {
        "radius_arcsec": radius_arcsec,
        "limit": limit,
        "counts": counts,
        "samples": samples,
    }
