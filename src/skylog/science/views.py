"""Optional marks on a copy of the final, resized north-up study preview."""

import math

from PIL import ImageDraw, ImageFont

PEAK = "#65e5ff"
RIDGE = "#ffc75a"
FOCUS = "#ffffff"
INK = "#0b1422"


def _guide(draw, size, scale, font, pen):
    """North and east follow the output TAN grid. The bar uses the grid scale."""
    w, h = size
    side = min(w, h)
    margin = max(6, side // 40)
    length = max(14, side // 22)
    y = h - margin - 5 * pen
    x = margin + font.size + length
    text = {"font": font, "fill": FOCUS, "stroke_width": pen, "stroke_fill": INK}
    draw.text((x, y - length - 3), "N", anchor="mb", **text)
    draw.text((x - length - 3, y), "E", anchor="rm", **text)

    # Pick a round angular distance close to a sixth of the field width.
    target = w * scale / 6
    decade = 10 ** math.floor(math.log10(target))
    arcsec = min((k * decade for k in (1, 2, 5, 10)), key=lambda v: abs(v - target))
    right = w - margin
    left = right - round(arcsec / scale)
    draw.text(((left + right) / 2, y - 5 * pen), f'{arcsec:g}"', anchor="mb", **text)
    for color, width in ((INK, pen + 2), (FOCUS, pen)):
        draw.line([(x, y - length), (x, y), (x - length, y)], color, width)
        draw.line([(left, y), (right, y)], color, width)
        for end in (left, right):
            draw.line([(end, y - 3 * pen), (end, y + 3 * pen)], color, width)


def annotate(picture, record, *, markers, focus=None, crop=None):
    """The caller crops and resizes the PNG. Crop bounds are in native pixels."""
    if markers not in {"peaks", "ridges", "both"}:
        raise ValueError("Unknown marker set")
    height, width = record["shape"]
    left, top, right, bottom = crop if crop is not None else (0, 0, width, height)
    w, h = picture.size
    if not (
        0 <= left < right <= width
        and 0 <= top < bottom <= height
        and min(w, h) > 0
        and w * (bottom - top) == h * (right - left)
    ):
        raise ValueError("Invalid crop or preview dimensions")
    resize = w / (right - left)

    # FITS pixel centers are zero-based with +Y up. PNG +Y points down.
    # A native center maps to (u + 0.5) * resize - 0.5 on the display.
    # Round only at the last step so resize and crop do not shift the marks.
    peaks = {
        point["id"]: (
            math.floor((point["x"] - left + 0.5) * resize),
            math.floor((height - point["y"] - top - 0.5) * resize),
        )
        for point in record["candidates"]
    }
    ridges = (
        {row["id"]: row["member_ids"] for row in record.get("ridges", [])}
        if markers != "peaks"
        else {}
    )
    grouped = {key for members in ridges.values() for key in members}
    peak_focus = markers != "ridges" and focus in peaks
    if focus is not None and not peak_focus and focus not in ridges:
        raise ValueError("Focus does not belong to this marker set")

    result = picture.convert("RGB")
    draw = ImageDraw.Draw(result)
    side = min(w, h)
    pen = max(1, round(side / 600))
    radius = max(2, round(side / 170))
    if side >= 128:
        font = ImageFont.load_default(size=max(11, round(side / 40)))
        _guide(draw, result.size, record["scale_arcsec"] / resize, font, pen)

    # Mark individual positions. A line through a gap could imply measured light.
    focused = {focus} if peak_focus else set(ridges.get(focus, []))
    for key, (x, y) in sorted(peaks.items(), key=lambda p: p[0] in focused):
        if not (0 <= x < w and 0 <= y < h):
            continue
        diamond = key in grouped and key != focus
        if markers == "ridges" and not diamond:
            continue
        color = RIDGE if diamond else PEAK
        r = radius + int(diamond)
        if key in focused:
            color, r = FOCUS, r + (3 * pen if peak_focus else 0)
        for ink, line in ((INK, pen + 2), (color, pen)):
            if diamond:
                draw.line(
                    [(x, y - r), (x + r, y), (x, y + r), (x - r, y), (x, y - r)],
                    ink,
                    line,
                )
            else:
                edge = r + int(ink == INK)
                draw.ellipse(
                    (x - edge, y - edge, x + edge, y + edge), outline=ink, width=line
                )
    if focused and side >= 128:
        # A single ID identifies the highlighted position or group without a
        # wall of text covering faint features in a crowded field.
        draw.text(
            (w // 2, 4 * pen),
            focus,
            font=font,
            fill=FOCUS,
            anchor="mt",
            stroke_width=pen,
            stroke_fill=INK,
        )
    return result
