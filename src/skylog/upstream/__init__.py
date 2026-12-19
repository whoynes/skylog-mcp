"""Supported Roman WFI imaging filters from the pinned detector tables."""

import json
from importlib.resources import files


def _imaging_filters() -> tuple[str, ...]:
    reference = json.loads(files(__name__).joinpath("peak_area.json").read_bytes())
    detectors = reference["detectors"].values()
    bands = {band for detector in detectors for band in detector["peak_m2"]}
    return tuple(sorted(bands))


IMAGING_FILTERS = _imaging_filters()
