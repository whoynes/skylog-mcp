"""Versioned, offline citations for catalog dictionary responses."""

import json
from importlib.resources import files

_SOURCES = json.loads(
    files("skylog.upstream")
    .joinpath("catalog_sources.json")
    .read_text(encoding="utf-8")
)


def references(column, version):
    prefix = "old" if version == "0.20.2" else "new"
    keys = [prefix + "doc", prefix + "impl"]
    if column in {
        "semimajor",
        "semiminor",
        "fwhm",
        "orientation_pix",
        "orientation_sky",
        "ellipticity",
    }:
        keys.append(prefix + "segment")
    if column == "ellipticity":
        keys.append(prefix + "photo")
    if column == "nn_distance":
        keys.append(prefix + "neighbors")
    if column in {"sharpness", "roundness1"}:
        keys.append(prefix + "daofind")
    if prefix == "new":
        if column == "image_flags":
            keys.extend(["flags", "forced", "utils"])
        elif column == "image_flags2":
            keys.extend(["ref", "utils"])
        elif column in {"det_significance", "det_template"}:
            keys.extend(["newcolumn_schema", "newtemplate_detection"])
        else:
            keys.append("rad")
            if column == "is_extended":
                keys.append("newaperture")
    return [_SOURCES[key].copy() for key in keys]
