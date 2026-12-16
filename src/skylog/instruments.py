"""Detector and attitude checks for previously recorded exposures."""

import json
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from pathlib import Path

import numpy as np

from .upstream.jeff.image_filter import image_filter_params
from .upstream.wfi.telemetry import CHANNELS, MASTEngDBQuery
from .upstream.wfi.visit import parse_visit_id

WFI_REV = "a27d6c722d5339b756406d270a7b73455e3eb495"
JEFF_REV = "9ade63976b00ddbb4943c714419b9939fec5b5c6"
AREA = json.loads((Path(__file__).parent / "upstream/peak_area.json").read_text())


def exposure(conn, file_set):
    row = conn.execute(
        "SELECT metadata FROM events WHERE observation_id=%s ORDER BY id DESC LIMIT 1",
        (file_set,),
    ).fetchone()
    if not row:
        raise ValueError("Unknown observation")
    if row[0].get("dataset_category") == "skycell":
        raise ValueError("Choose a single detector exposure.")
    return row[0]


def filter_info(row):
    detector = row["detector"]
    band = row["optical_element"]
    if detector not in AREA["detectors"]:
        raise ValueError("Unknown WFI detector")
    reference = AREA["detectors"][detector]
    if band not in reference["peak_m2"]:
        raise ValueError("Expected an imaging filter")
    # JeffTools Example.ipynb uses zero-based SCA indices.
    params = image_filter_params(int(detector[-2:]) - 1)
    index = list(params["name"]).index(band)
    return {
        "file_set": row["fileSetName"],
        "visit": parse_visit_id(row["visit_id"]),
        "detector": detector,
        "filter": band,
        "nominal_blue_um": round(float(params["low"][index]), 6),
        "nominal_red_um": round(float(params["high"][index]), 6),
        "model_peak_area_m2": reference["peak_m2"][band],
        "reference_file": reference["file"],
        "reference_sha256": reference["sha256"],
        "sources": {
            "JeffTools": JEFF_REV,
            "roman-wfi-tools": WFI_REV,
            "roman-technical-information": AREA["revision"],
        },
        "scope": "Instrument model. These are not measured fluxes or an in-flight recalibration.",
    }


def measure(row, query=None):
    start, end = [
        datetime.fromisoformat(row[f"exposure_{k}_time"]) for k in ("start", "end")
    ]
    duration = (end - start).total_seconds()
    if not 3 <= duration <= 300:
        raise ValueError("Exposure outside 3–300 second telemetry window")
    query = query or MASTEngDBQuery()

    def channel(name):
        records = query.query_mnemonic(
            name, start - timedelta(seconds=1), end + timedelta(seconds=1)
        )
        pairs = [(datetime.fromisoformat(t), value) for t, value in records]
        result = {t: value for t, value in pairs if start <= t <= end}
        if len(result) != sum(start <= t <= end for t, _ in pairs):
            raise ValueError("Duplicate telemetry times")
        return result

    with ThreadPoolExecutor(max_workers=3) as pool:
        series = list(pool.map(channel, CHANNELS))
    times = sorted(series[0])
    if len(times) < 8 or any(set(c) != set(times) for c in series):
        raise ValueError("Incomplete or misaligned attitude telemetry")
    gaps = np.diff([(t - start).total_seconds() for t in times])
    if (
        (times[0] - start).total_seconds() > 0.3
        or (end - times[-1]).total_seconds() > 0.3
        or np.max(abs(gaps - 0.25)) > 0.005
    ):
        raise ValueError("Incomplete 4 Hz sampling")
    q = np.array([[float(c[t]) for c in series[:4]] for t in times])
    norms = np.linalg.norm(q, axis=1)
    if not np.isfinite(q).all() or np.max(abs(norms - 1)) > 1e-4:
        raise ValueError("Invalid attitude quaternions")
    q /= norms[:, None]
    q[q @ q[0] < 0] *= -1

    def rms(values):
        return float(
            2
            * np.sqrt(np.mean(np.sum((values - values.mean(0)) ** 2, axis=1)))
            * 180
            * 3600
            / np.pi
        )

    return {
        "file_set": row["fileSetName"],
        "samples": len(times),
        "mode_samples": dict(Counter(series[-1].values())),
        "start": start.isoformat(),
        "end": end.isoformat(),
        "guide_mode": row.get("guide_mode"),
        "truncated": row.get("exposure_truncated"),
        "attitude_rms_arcsec": rms(q),
        "trimmed_2s_rms_arcsec": rms(q[8:-8]) if len(q) > 24 else None,
        "channels": CHANNELS,
        "roman_wfi_tools_revision": WFI_REV,
        "scope": "Small-angle attitude RMS includes roll over the exposure window. It is not a measured image trail length.",
    }
