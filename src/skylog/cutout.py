"""Native detector stamps from bounded ranges of public Roman WFI L2 products."""

import hashlib
import re

import numpy as np
import requests
from PIL import Image as Raster

SIDE = 4088
MISSING_RGB = (255, 0, 178)
MAX_IMAGE_BYTES = 73_000_000


class ImageInputError(ValueError):
    """Safe guidance for a known image selection problem."""


class MissingWCS(ValueError):
    """Product cannot supply a reliable sky-to-detector transform."""


def _part(uri, size, start, stop):
    from .roman import ENDPOINT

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


def science_bytes(uri, size, read):
    """Build a compact ASDF subset with the inline metadata and science block.

    The detector header precedes roman.data. Keep its inline coordinate model
    and rewrite only the science array's block index, dropping all other arrays.
    Do not allocate a temporary sparse replica of the full archive file.
    """
    if not 1_000_000 <= size <= 600_000_000:
        raise ValueError("Unsupported product size")
    head = read(uri, size, 0, 262144)
    tail = read(uri, size, size - 4096, size)
    source = re.search(
        rb"\n  data: !core/ndarray-[\d.]+\n    source: (\d+)\n"
        rb"    datatype: float32\n    byteorder: little\n"
        rb"    shape: \[%d, %d\]\n" % (SIDE, SIDE),
        head,
    )
    index = tail.rpartition(b"#ASDF BLOCK INDEX\n")[2]
    offsets = [int(v) for v in re.findall(rb"^- (\d+)$", index, re.MULTILINE)]
    if (
        not source
        or int(source[1]) + 1 >= len(offsets)
        or re.search(rb"(?m)^ +(?:source|\$ref):", head[: source.start()])
    ):
        raise ValueError("Unsupported ASDF image layout")
    i = int(source[1])
    start, stop = offsets[i : i + 2]
    if not source.end() <= start < stop <= size or stop - start > 72_000_000:
        raise ValueError("Invalid science block boundaries")
    block = read(uri, size, start, stop)
    if (
        block[:6] != b"\xd3BLK\x00\x30"
        or block[10:14] not in (b"lz4\x00", bytes(4))
        or int.from_bytes(block[14:22], "big") != len(block) - 54
        or int.from_bytes(block[30:38], "big") != SIDE * SIDE * 4
        or int.from_bytes(block[22:30], "big") != len(block) - 54
        or hashlib.md5(memoryview(block)[54:], usedforsecurity=False).digest()
        != block[38:54]
    ):
        raise ValueError("Unsupported or damaged science block")
    header = (
        head[: source.start(1)] + b"0" + head[source.end(1) : source.end()] + b"...\n"
    )
    return header, block


def decode_plane(subset, filename):
    """Read the verified compact science subset. No DQ array is present."""
    import asdf

    with asdf.open(
        subset,
        lazy_load=True,
        memmap=False,
        ignore_unrecognized_tag=True,
        ignore_missing_extensions=True,
    ) as af:
        roman = af["roman"]
        if roman["meta"]["filename"] != filename:
            raise ValueError("Image identity mismatch")
        pixels = np.asarray(roman["data"])
        if pixels.shape != (SIDE, SIDE) or pixels.dtype != np.dtype("<f4"):
            raise ValueError("Invalid image")
        return pixels, roman["meta"]


class CropError(ValueError):
    """Selected pixels cannot fit within the requested detector crop."""


def crop_origin(shape, positions, width):
    """The crop includes its lower edge and excludes its upper edge."""
    x, y = np.floor(np.mean(positions, axis=0) + 0.5).astype(int)
    left, bottom = x - width // 2, y - width // 2
    if (
        min(left, bottom) < 0
        or left + width > shape[1]
        or bottom + width > shape[0]
        or any(
            not (
                left - 0.5 <= u < left + width - 0.5
                and bottom - 0.5 <= v < bottom + width - 0.5
            )
            for u, v in positions
        )
    ):
        raise CropError("Choose a stamp inside the detector containing both targets")
    return int(left), int(bottom)


def crop(pixels, positions, width):
    left, bottom = crop_origin(pixels.shape, positions, width)
    return pixels[bottom : bottom + width, left : left + width], (left, bottom)


def stretch(patch):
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
    return Raster.fromarray(rgb[::-1])


def render(pixels, positions, width):
    patch, origin = crop(pixels, positions, width)
    return stretch(patch), origin
