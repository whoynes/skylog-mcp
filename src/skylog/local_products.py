"""Read public Roman products by archive identifier, never a client URL or path."""

import hashlib
import io
import json
import math
from pathlib import Path

import duckdb
import requests
from mcp.server.fastmcp import Image
from PIL import Image as Raster

from . import discovery, roman
from .catalog import CatalogInputError, match_verified, require_distinct_bands
from .local_cache import Cache, Entry, LocalCacheError
from .selection import CatalogSelection, select_sources

LIMITS = {"preview": 10 << 20, "catalog": 32 << 20}


class ProductError(ValueError):
    """Safe product or argument guidance for the client."""


def _download(source: dict, destination: Path, limit: int):
    expected = source["size"]
    if type(expected) is not int or not 0 < expected <= limit:
        raise ProductError(
            "Archive product exceeds the transfer limit or has invalid size."
        )
    with (
        requests.get(
            roman.ENDPOINT,
            params={"product_name": source["uri"]},
            headers={"Accept-Encoding": "identity"},
            stream=True,
            timeout=(10, 60),
        ) as response,
        destination.open("xb") as output,
    ):
        response.raise_for_status()
        size = 0
        for chunk in response.iter_content(chunk_size=256 * 1024):
            size += len(chunk)
            if size > expected:
                raise ProductError("Product exceeds the advertised size. Retry later.")
            output.write(chunk)
        if size != expected:
            raise ProductError("Archive returned an incomplete product. Retry later.")


def _thumbnail(path):
    with Raster.open(path, formats=["PNG"]) as raster:
        if raster.width * raster.height > 25_000_000 or raster.is_animated:
            raise ProductError("Preview exceeds the supported image dimensions.")
        raster.thumbnail((1024, 1024))
        pixels = raster.convert("RGB")
        pixels.info.clear()
        data = io.BytesIO()
        pixels.save(data, format="PNG")
        return Image(data=data.getvalue(), format="png")


def _product(
    cache: Cache, file_set: str, kind: str, refresh: bool, *, observation=None
):
    file_set = discovery.validate_file_set(file_set)
    limit = LIMITS[kind]
    preview = None

    def fetch(path):
        nonlocal preview
        source = discovery.public_product(file_set, kind)
        row = observation or discovery.observation(file_set)
        _download(source, path, limit)
        try:
            if kind == "preview":
                preview = _thumbnail(path)
            else:
                select_sources(path, CatalogSelection(), 0)
        except (ValueError, OSError, SyntaxError, Raster.DecompressionBombError):
            raise ProductError(
                "Unsupported or damaged archive product. Check the file set."
            ) from None
        return {"source": source, "observation": row}

    entry = cache.get(kind, file_set, limit, fetch, refresh=refresh)
    return entry, preview


def _input(entry: Entry):
    row = entry.metadata["observation"]
    return {
        "file_set": row["fileSetName"],
        "optical_element": row.get("optical_element"),
        "sha256": entry.sha256,
        "size_bytes": entry.size,
        "reused": entry.reused,
        "cached_at": entry.cached_at,
        **entry.metadata,
    }


def preview(cache, file_set, refresh=False):
    entry, image = _product(cache, file_set, "preview", refresh)
    image = image or _thumbnail(entry.path)
    metadata = {
        "input": _input(entry),
        "preview_sha256": hashlib.sha256(image.data).hexdigest(),
        "limitations": "Archive thumbnail for orientation only. Use roman_cutout for calibrated pixels. Check exposure quality.",
    }
    return [json.dumps(metadata, allow_nan=False), image]


def query(cache, file_set, selection, limit, refresh=False):
    entry, _ = _product(cache, file_set, "catalog", refresh)
    result = select_sources(entry.path, selection or CatalogSelection(), limit)
    return {"input": _input(entry), **result}


def match(cache, first, second, radius_arcsec, limit, refresh=False):
    first = discovery.validate_file_set(first)
    second = discovery.validate_file_set(second)
    if first == second:
        raise CatalogInputError("Choose file sets in two different imaging filters.")
    keys = (first, second)
    hits = [None if refresh else cache.lookup("catalog", key) for key in keys]
    if cache.cache_only and not all(hits):
        raise LocalCacheError(
            "Both products must be cached without refresh under SKYLOG_CACHE_ONLY."
        )
    rows = [
        hit.metadata["observation"] if hit else discovery.observation(key)
        for hit, key in zip(hits, keys, strict=True)
    ]
    require_distinct_bands(*rows)
    a, b = [
        hit or _product(cache, key, "catalog", refresh, observation=row)[0]
        for hit, key, row in zip(hits, keys, rows, strict=True)
    ]
    return match_verified(a.path, _input(a), b.path, _input(b), radius_arcsec, limit)


def centroids(cache, file_set, labels, refresh=False):
    """Resolve one or two labels only in the catalog of this exposure."""
    if len(set(labels)) != len(labels):
        raise ProductError("Choose distinct source labels.")
    entry, _ = _product(cache, file_set, "catalog", refresh)
    config = {"threads": "1", "memory_limit": "256MB", "max_temp_directory_size": "0B"}
    with duckdb.connect(":memory:", config=config) as db:
        try:
            rows = db.execute(
                """SELECT label, x_centroid::DOUBLE, y_centroid::DOUBLE, image_flags
                   FROM read_parquet(?) WHERE label IN (SELECT unnest(?)) LIMIT 3""",
                [str(entry.path), labels],
            ).fetchall()
        except duckdb.Error:
            raise ProductError(
                "Catalog lacks detector centroids or image flags. Use sky coordinates."
            ) from None
    if len(rows) != len(labels) or {row[0] for row in rows} != set(labels):
        raise ProductError(
            "Missing or ambiguous labels. Check query_data for this exposure."
        )
    rows.sort(key=lambda row: labels.index(row[0]))
    if any(v is None or not math.isfinite(v) for _, x, y, _ in rows for v in (x, y)):
        raise ProductError("Source has no usable centroid. Choose another label.")
    return [(x, y) for _, x, y, _ in rows], {
        "input": _input(entry),
        "sources": [{"label": key, "image_flags": flags} for key, _, _, flags in rows],
        "check_flags": any(flags != 0 for _, _, _, flags in rows),
    }
