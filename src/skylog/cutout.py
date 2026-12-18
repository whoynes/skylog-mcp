"""Native detector stamps from bounded ranges of public Roman WFI L2 products."""

import hashlib
import io
import json
import re
import tempfile
import threading
from functools import lru_cache

import asdf
import duckdb
import numpy as np
import requests
from astroquery.mast import MastMissions
from mcp.server.fastmcp import Image
from PIL import Image as Raster

from .catalog import _cache_file
from .compare import _jobs
from .worker import ENDPOINT

_LOCK = threading.Lock()
SIDE = 4088
MISSING_RGB = (255, 0, 178)


def _part(uri, size, start, stop):
    if not 0 <= start < stop <= size or stop - start > 72_000_000:
        raise ValueError("Invalid byte range")
    with requests.get(
        ENDPOINT,
        params={"product_name": uri},
        headers={"Range": f"bytes={start}-{stop - 1}", "Accept-Encoding": "identity"},
        stream=True,
        timeout=(8, 60),
    ) as response:
        if (
            response.status_code != 206
            or response.headers.get("Content-Range")
            != f"bytes {start}-{stop - 1}/{size}"
        ):
            raise ValueError("Expected exact range")
        data = response.raw.read(stop - start + 1)
        if len(data) != stop - start:
            raise ValueError("Incomplete range")
        return data


def _plane(uri, size, read):
    if not 1_000_000 <= size <= 600_000_000:
        raise ValueError("Unsupported product size")
    head = read(uri, size, 0, 262144)
    tail = read(uri, size, size - 4096, size)
    source = re.search(
        rb"\n  data: !core/ndarray-[\d.]+\n    source: (\d+)\n    datatype: float32\n    byteorder: little\n    shape: \[4088, 4088\]\n",
        head,
    )
    index = tail.rpartition(b"#ASDF BLOCK INDEX\n")[2]
    offsets = [int(v) for v in re.findall(rb"^- (\d+)$", index, re.MULTILINE)]
    if not source or int(source[1]) + 1 >= len(offsets):
        raise ValueError("Unsupported ASDF image layout")
    i = int(source[1])
    start, stop = offsets[i : i + 2]
    block = read(uri, size, start, stop)
    if (
        block[:6] != b"\xd3BLK\x00\x30"
        or block[10:14] not in (b"lz4\x00", bytes(4))
        or int.from_bytes(block[30:38], "big") != SIDE * SIDE * 4
        or int.from_bytes(block[22:30], "big") != len(block) - 54
        or hashlib.md5(memoryview(block)[54:], usedforsecurity=False).digest()
        != block[38:54]
    ):
        raise ValueError("Unsupported or damaged science block")
    # Preserve the original ASDF offsets in a sparse file. Only access roman.data.
    with tempfile.TemporaryFile() as f:
        for offset, chunk in [(0, head), (start, block), (size - len(tail), tail)]:
            f.seek(offset)
            f.write(chunk)
        f.seek(0)
        with asdf.open(
            f, lazy_load=True, memmap=False, ignore_unrecognized_tag=True
        ) as af:
            roman = af["roman"]
            if roman["meta"]["filename"] != uri.split("/")[-1]:
                raise ValueError("Image identity mismatch")
            pixels = np.asarray(roman["data"])
            if pixels.shape != (SIDE, SIDE) or pixels.dtype != np.dtype("<f4"):
                raise ValueError("Invalid image")
            return pixels, hashlib.sha256(block).hexdigest()


@lru_cache(maxsize=1)
def _load(key):
    name = f"{key}_cal.asdf"
    uri = f"{key}/{name}"
    products = MastMissions(mission="roman_wfi").get_product_list(key)
    sizes = [
        int(r["size"])
        for r in products
        if r["dataset"] == key
        and r["filename"] == name
        and r["access"] == "PUBLIC"
        and r["uri"] == uri
    ]
    if len(sizes) != 1:
        raise ValueError("No unique public calibrated image")
    return _plane(uri, sizes[0], _part)


def render(pixels, positions, width):
    # The crop includes its lower edge and excludes its upper edge.
    x, y = np.floor(np.mean(positions, axis=0) + 0.5).astype(int)
    left, bottom = x - width // 2, y - width // 2
    if (
        min(left, bottom) < 0
        or max(left, bottom) + width > SIDE
        or any(
            not (
                left - 0.5 <= u < left + width - 0.5
                and bottom - 0.5 <= v < bottom + width - 0.5
            )
            for u, v in positions
        )
    ):
        raise ValueError("Choose a stamp inside the detector containing both targets")
    patch = pixels[bottom : bottom + width, left : left + width]
    finite = np.isfinite(patch)
    valid = patch[finite]
    if not valid.size:
        raise ValueError("No finite pixels")
    low, high = np.percentile(valid, [10, 99.95])
    scale = max(float(high - low), 1e-8)
    values = np.arcsinh(
        30 * np.clip((patch.astype(float) - low) / scale, 0, 1)
    ) / np.arcsinh(30)
    # A black pixel can be a valid measurement below the display floor.
    # Reserve a color outside the grayscale ramp for absent measurements.
    values[~finite] = 0
    rgb = np.repeat((255 * values).astype("uint8")[..., None], 3, axis=2)
    rgb[~finite] = MISSING_RGB
    image = Raster.fromarray(rgb[::-1])
    return image, (int(left), int(bottom))


def cutout(db, key, labels, width):
    if (
        not 1 <= len(labels) <= 2
        or len(set(labels)) != len(labels)
        or not 17 <= width <= 257
        or width % 2 == 0
    ):
        raise ValueError(
            "Use one or two distinct labels and an odd width from 17 to 257"
        )
    job = _jobs(db, key, key)[key]
    with duckdb.connect() as con:
        rows = con.execute(
            "SELECT label,x_centroid::DOUBLE,y_centroid::DOUBLE,image_flags FROM read_parquet(?) WHERE label IN (SELECT unnest(?)) ORDER BY label",
            [str(_cache_file(job)), labels],
        ).fetchall()
    if [r[0] for r in rows] != sorted(labels) or not np.isfinite(
        [r[1:3] for r in rows]
    ).all():
        raise ValueError("Missing or ambiguous labels")
    with _LOCK:
        data, digest = _load(key)
    stamp, (left, bottom) = render(data, [r[1:3] for r in rows], width)
    factor = max(1, 512 // width)
    out = io.BytesIO()
    stamp.resize((width * factor,) * 2, Raster.Resampling.NEAREST).save(
        out, format="PNG"
    )
    missing = int(
        (~np.isfinite(data[bottom : bottom + width, left : left + width])).sum()
    )
    warnings = ["missing_quality_mask"]
    if missing:
        warnings.append("nonfinite_pixels")
    if any(row[3] is None for row in rows):
        warnings.append("image_flags_unavailable")
    if any(row[3] for row in rows):
        warnings.append("image_flags_present")
    metadata = {
        "product": f"{key}_cal.asdf",
        "science_block_sha256": digest,
        "catalog_sha256": job["sha256"],
        "native_width": width,
        "nonfinite_pixels": missing,
        "nonfinite_rgb": MISSING_RGB,
        "warnings": warnings,
        "display_zoom": factor,
        "display_coordinates": "Zero-based PNG pixel centers from top left, +Y down.",
        "detector_origin_lower_left": [left, bottom],
        "targets": [
            {
                "label": label,
                "x": x,
                "y": y,
                "image_flags": flags,
                # Each detector pixel spans a factor × factor block in the PNG.
                "display_x": (x - left + 0.5) * factor - 0.5,
                "display_y": (bottom + width - 0.5 - y) * factor - 0.5,
            }
            for label, x, y, flags in rows
        ],
        "display": (
            "Detector +Y up. Local asinh stretch. Magenta marks nonfinite pixels. "
            "No DQ mask. Inspect flags before interpretation. Unsuitable for photometry."
        ),
    }
    return [
        json.dumps(metadata, allow_nan=False),
        Image(data=out.getvalue(), format="png"),
    ]
