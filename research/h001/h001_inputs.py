"""Resolve only the exact local catalogs recorded for H-001."""

from skylog.local_cache import Cache


def catalog_paths(rows):
    cache = Cache()
    paths = []
    for row in rows:
        key = row["fileSetName"]
        entry = cache.lookup("catalog", key)
        if entry is None:
            raise ValueError(f"Use query_data to cache {key} before running H-001.")
        if entry.sha256 != row["catalog_sha256"]:
            raise ValueError(
                f"Catalog {key} differs from the H-001 input. Check calibration."
            )
        paths.append(entry.path)
    return paths
