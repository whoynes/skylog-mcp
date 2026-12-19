"""Plot a calibrated WFI field with an enlarged inset of two catalog centroids."""

import argparse
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from skylog.cutout import render
from skylog.local_cache import Cache
from skylog.local_imaging import _load

KEY = "r0105401002001001001_0002_wfi01_f146"
DIGEST = "134c2ca8933e7e64b3e307aa4b877be7f2bad0a8c42c7472eb3937563e20ea2d"
# Zero-based catalog centroids of labels 1771 and 2176 in this exposure.
TARGETS = [(1447.1412, 3798.9490), (1451.0331, 3809.1035)]
OUT = Path(__file__).resolve().parents[1] / "docs/assets/bulge.png"


def plot(pixels, font):
    canvas = Image.new("RGB", (1600, 620), "#08111f")
    draw = ImageDraw.Draw(canvas)
    accent = "#86f1dc"

    def text(x, y, s, n, color="#f4f7fc"):
        draw.text((x, y), s, font=ImageFont.truetype(font, n), fill=color, anchor="lt")

    # One display pixel per detector pixel on the left. East and north depend on WCS.
    x0, y0 = 800, 3520
    field = pixels[y0 : y0 + 490, x0 : x0 + 1040][::-1].astype(float)
    a, b = np.nanpercentile(field, [12, 99.97])
    v = np.nan_to_num(
        np.arcsinh(60 * np.clip((field - a) / (b - a), 0, 1)) / np.arcsinh(60)
    )
    rgb = np.stack([7 + 246 * v**1.2, 16 + 238 * v**1.08, 32 + 223 * v**0.87], axis=-1)
    canvas.paste(Image.fromarray(rgb.astype("uint8")), (24, 76))
    stamp, _ = render(pixels, TARGETS, 35)
    canvas.paste(stamp.resize((490, 490), Image.Resampling.NEAREST), (1086, 76))
    cx = 24 + 1449 - x0
    cy = 76 + 489 - (3804 - y0)
    draw.rectangle((cx - 18, cy - 18, cx + 18, cy + 18), outline=accent, width=2)
    draw.line((cx + 19, cy, 1045, cy, 1085, cy), fill=accent, width=2)
    draw.rectangle((1085, 75, 1576, 566), outline=accent, width=2)
    text(24, 25, "Galactic bulge", 32)
    text(702, 31, "ROMAN    /    WFI01    /    F146", 21, accent)
    text(1086, 28, "1771  +  2176", 28)
    text(1406, 31, "14× zoom", 22, accent)
    text(
        24,
        582,
        "Program 1054    ·    Exposure 0002    ·    15 September 2026",
        21,
        "#adc0d5",
    )
    text(1086, 582, "35 × 35 detector pixels", 21, "#adc0d5")
    canvas.save(OUT)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("font", help="Path to a local sans-serif TrueType font")
    args = parser.parse_args()
    pixels, _, entry = _load(Cache(), KEY, refresh=False)
    if entry.metadata["science_block_sha256"] != DIGEST:
        raise SystemExit("Source changed. Check the new product and catalog positions.")
    plot(pixels, args.font)
