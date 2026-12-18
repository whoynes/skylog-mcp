"""Check source coordinates, crop registration and display-only marks."""

import pytest
from PIL import Image, ImageColor

from skylog.science import views


@pytest.fixture
def field():
    return {
        "shape": [201, 201],
        "scale_arcsec": 0.1,
        "candidates": [
            {"id": "P001", "x": 50, "y": 165},
            {"id": "P002", "x": 90, "y": 130},
            {"id": "P003", "x": 115, "y": 130},
            {"id": "P004", "x": 130, "y": 100},
        ],
        "ridges": [{"id": "R001", "member_ids": ["P002", "P003", "P004"]}],
    }


def colors(image, x, y, radius=7):
    box = x - radius, y - radius, x + radius + 1, y + radius + 1
    return {color for count, color in image.crop(box).getcolors()}


def test_markers_preserve_input_and_do_not_connect_gaps(field):
    base = Image.new("RGB", (201, 201))
    base.putpixel((90, 70), (255, 0, 255))
    original = base.tobytes()
    result = views.annotate(base, field, markers="both")
    assert base.tobytes() == original
    assert base.size == result.size
    assert result.getpixel((90, 70)) == (255, 0, 255)
    assert ImageColor.getrgb(views.PEAK) in colors(result, 50, 35)
    assert ImageColor.getrgb(views.RIDGE) in colors(result, 90, 70)
    assert result.getpixel((102, 70)) == (0, 0, 0)
    assert colors(result, 50, 165) == {(0, 0, 0)}
    # The scale and compass appear even in a field with no detections.
    no_peaks = views.annotate(base, dict(field, candidates=[]), markers="peaks")
    assert no_peaks.crop((0, 170, 60, 201)).getbbox()
    assert no_peaks.crop((140, 170, 201, 201)).getbbox()


def test_focus_in_offset_crop(field):
    crop = (40, 15, 160, 125)
    base = Image.new("RGB", (120, 110))
    group = views.annotate(base, field, markers="ridges", focus="R001", crop=crop)
    assert colors(group, 10, 20) == {(0, 0, 0)}
    for x, y in [(50, 55), (75, 55), (90, 85)]:
        assert ImageColor.getrgb(views.FOCUS) in colors(group, x, y)
    peak = views.annotate(base, field, markers="both", focus="P002", crop=crop)
    assert ImageColor.getrgb(views.FOCUS) in colors(peak, 50, 55)
    assert ImageColor.getrgb(views.RIDGE) in colors(peak, 75, 55)


def test_small_image_and_prior_record():
    record = {
        "shape": [15, 15],
        "scale_arcsec": 0.05,
        "candidates": [{"id": "P001", "x": 0, "y": 0}],
    }
    base = Image.new("RGB", (15, 15))
    result = views.annotate(base, record, markers="both", focus="P001")
    assert result.size == base.size
    assert result.getbbox() and result.getpixel((14, 0)) == (0, 0, 0)


@pytest.mark.parametrize(
    "markers,focus",
    [("bad", None), ("peaks", "R001"), ("ridges", "P001"), ("both", "P999")],
)
def test_invalid_markers(field, markers, focus):
    with pytest.raises(ValueError):
        views.annotate(
            Image.new("RGB", (201, 201)), field, markers=markers, focus=focus
        )


@pytest.mark.parametrize(
    "size,crop",
    [((200, 201), None), ((80, 80), (1, 1, 1, 1)), ((80, 80), (2, 2, 202, 202))],
)
def test_invalid_crop_size(field, size, crop):
    with pytest.raises(ValueError, match="dimensions"):
        views.annotate(Image.new("RGB", size), field, markers="both", crop=crop)


@pytest.mark.parametrize("side,center", [(500, (252, 252)), (50, (25, 25))])
def test_marks_follow_resized_pixel_centers(field, side, center, monkeypatch):
    # P002 lies at (50,50) in the native 100 px crop. At 5x magnification
    # its center moves to (252,252), two pixels past the top left of its block.
    scales = []
    monkeypatch.setattr(
        views, "_guide", lambda draw, size, scale, font, pen: scales.append(scale)
    )
    picture = Image.new("RGB", (side, side))
    result = views.annotate(
        picture, field, markers="ridges", focus="R001", crop=(40, 20, 140, 120)
    )
    x, y = center
    assert result.getpixel(center) == (0, 0, 0)
    # The white marker is hollow and symmetric around the projected center.
    focus = ImageColor.getrgb(views.FOCUS)
    offsets = [dx for dx in range(-6, 7) if result.getpixel((x + dx, y)) == focus]
    assert offsets and offsets == [-v for v in reversed(offsets)]
    assert scales == ([0.02] if side == 500 else [])
