"""Offline reference for single-band Roman WFI source catalogs."""

from typing import Literal, get_args

from .catalog import CatalogInputError
from .column_units import describe_scalar
from .dictionary_sources import references
from .selection import FlagColumn

Release = Literal["0.20.2", "1.2.0"]
Level = Literal["L2", "L3"]

# Reference transcriptions only. See upstream/NOTICE.md for licenses and pins.
_PIXEL = {
    0: ("DO_NOT_USE", "Pixel marked unusable"),
    1: ("SATURATED", "Saturation during exposure"),
    2: ("JUMP_DET", "Jump detected during exposure"),
    3: ("DROPOUT", "Transmission loss"),
    4: ("GW_AFFECTED_DATA", "Guide window read affected the data"),
    5: ("PERSISTENCE", "High persistence"),
    6: ("AD_FLOOR", "Signal below the digitizer floor"),
    7: ("OUTLIER", "Outlier detection flagged the pixel"),
    8: ("UNRELIABLE_ERROR", "Reported uncertainty may be too small"),
    9: ("NON_SCIENCE", "Outside the science area"),
    10: ("DEAD", "Dead pixel"),
    11: ("HOT", "Hot pixel"),
    12: ("WARM", "Warm pixel"),
    13: ("LOW_QE", "Low quantum efficiency"),
    15: ("TELEGRAPH", "Telegraph noise"),
    16: ("NONLINEAR", "Strong nonlinearity"),
    17: ("BAD_REF_PIXEL", "Unusable reference pixel"),
    18: ("NO_FLAT_FIELD", "No flat-field measurement"),
    19: ("NO_GAIN_VALUE", "No gain measurement"),
    20: ("NO_LIN_CORR", "No linearity correction"),
    21: ("NO_SAT_CHECK", "No saturation check"),
    22: ("UNRELIABLE_BIAS", "High bias variance"),
    23: ("UNRELIABLE_DARK", "High dark variance"),
    24: ("UNRELIABLE_SLOPE", "High slope variance"),
    25: ("UNRELIABLE_FLAT", "High flat-field variance"),
    28: ("UNRELIABLE_RESET", "Reset anomaly sensitivity"),
    30: ("OTHER_BAD_PIXEL", "Other pixel defect"),
    31: ("REFERENCE_PIXEL", "Reference pixel"),
}
_PSF = {
    0: ("MASKED_PIXELS", "Fit window includes masked pixels"),
    1: ("OUTSIDE_IMAGE", "Fitted position falls outside the image"),
    2: ("NONPOSITIVE_FLUX", "Fitted flux is zero or negative"),
    3: ("CONVERGENCE", "Fit might not have converged"),
    4: ("NO_COVARIANCE", "No covariance matrix for parameter errors"),
    5: ("NEAR_BOUND", "A fitted parameter is close to a limit"),
    6: ("NO_OVERLAP", "Fit region misses valid pixels"),
    7: ("ALL_MASKED", "Entire fit region is masked"),
    8: ("TOO_FEW_PIXELS", "Too few unmasked pixels for a reliable fit"),
    9: ("NONFINITE_POSITION", "Nonfinite fitted position"),
    10: ("NONFINITE_FLUX", "Nonfinite fitted flux"),
    11: ("NONFINITE_BACKGROUND", "Nonfinite local background was not subtracted"),
}


def _flags(column, version, level):
    legacy = version == "0.20.2"
    if column == "warning_flags":
        issue = "L2 DO_NOT_USE" if level == "L2" else "L3 zero weight"
        return (
            "Quality at the rounded source centroid.",
            {
                0: (
                    "CENTROID",
                    f"Nonfinite centroid coordinate or {issue} at that pixel",
                )
            },
            ["This check does not test every science pixel in the segment."],
        )
    if column == "psf_flags":
        bits = _PSF.copy()
        if legacy:
            bits = {i: v for i, v in bits.items() if i < 6}
            bits[5] = ("AT_BOUND", "Fitted x or y reached its bound")
        return (
            "Point-spread function fit diagnostics.",
            bits,
            ["Confirm that PSF fitting was enabled and applicable to this source."],
        )
    if legacy:
        if column == "image_flags2":
            raise CatalogInputError("No image_flags2 definition in romancal 0.20.2.")
        return (
            "Legacy segment flag. The documented mask conflicts with the implementation.",
            {0: ("FLAGGED_SEGMENT", "Documentation only. A segment pixel was flagged")},
            [
                (
                    "The pinned implementation always returns zero. Zero cannot establish "
                    "pixel quality. Verify the release and origin of any nonzero value."
                )
            ],
        )
    if column == "image_flags2":
        return (
            "Bitwise OR across segment pixels of extra DQ2 bits propagated from reference files.",
            {},
            [
                "The reviewed references supply no DQ2 bit names. All set bits remain unknown.",
                "Missing DQ2 produces zero, which cannot establish pixel quality.",
            ],
        )
    return (
        "Bitwise OR of pixel DQ across the source segment.",
        _PIXEL,
        [
            "Missing DQ produces zero, which cannot establish pixel quality.",
            "Prompt segmentation excludes DO_NOT_USE pixels. Forced segments can retain masked pixels in the measured image.",
            "Reserved bits 26, 27 and 29 and undefined bit 14 remain unknown.",
        ],
    )


def explain(
    column: str,
    romancal_version: Release,
    level: Level,
    value: int | None = None,
    *,
    signed_int32: bool = False,
):
    if romancal_version not in get_args(Release) or level not in get_args(Level):
        raise CatalogInputError(
            "Choose a supported romancal version and product level."
        )
    result = {
        "column": column,
        "romancal_version": romancal_version,
        "level": level,
        "scope": "Single-band Roman WFI source catalog. Caller supplies version and level.",
        "sources": references(column, romancal_version),
    }
    segment_dq = romancal_version == "1.2.0" and column in {
        "image_flags",
        "image_flags2",
    }
    if signed_int32:
        if not segment_dq or type(value) is not int or not -(2**31) <= value < 2**31:
            raise CatalogInputError(
                "Signed mode requires a 1.2.0 image_flags or image_flags2 int32 value."
            )
        result["raw_value"] = value
        value &= 0xFFFFFFFF
    if column not in get_args(FlagColumn):
        scalar = describe_scalar(column, romancal_version)
        if scalar is None:
            raise CatalogInputError("No pinned definition for this column and release.")
        if value is not None:
            raise CatalogInputError("Only flag columns accept a value to decode.")
        return result | scalar

    meaning, bits, caveats = _flags(column, romancal_version, level)
    if segment_dq and level == "L3":
        caveats.append(
            "The standard L3 mosaic path copies weight without DQ or DQ2. "
            "Expect zero-filled segment flags. Verify provenance for nonzero values."
        )
    result.update(meaning=meaning, unit=None, caveats=caveats)
    entries = [
        {"mask": 1 << i, "name": name, "meaning": description}
        for i, (name, description) in bits.items()
    ]
    if value is None:
        return result | {"definitions": entries}
    if type(value) is not int or not 0 <= value < 2**32:
        raise CatalogInputError("Supply an unsigned 32-bit flag integer.")
    decoded = [entry for entry in entries if entry["mask"] & value]
    unknown = value & ~sum(entry["mask"] for entry in decoded)
    if unknown:
        caveats.append(
            "Uninterpreted bits remain. Preserve them in the analysis record."
        )
    return result | {"value": value, "decoded": decoded, "unknown_mask": unknown}
