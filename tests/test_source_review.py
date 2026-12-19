"""Verify the bundled WFI filter catalog and its source revision offline."""

import json
import re
from importlib.resources import files

from skylog.upstream import IMAGING_FILTERS


def test_detector_filters_and_source_pins():
    upstream = files("skylog.upstream")
    table = json.loads(upstream.joinpath("peak_area.json").read_bytes())
    notice = upstream.joinpath("NOTICE.md").read_text(encoding="utf-8")
    assert re.fullmatch(r"[0-9a-f]{40}", table["revision"])
    assert table["revision"] in notice
    assert IMAGING_FILTERS == (
        "F062",
        "F087",
        "F106",
        "F129",
        "F146",
        "F158",
        "F184",
        "F213",
    )
    assert set(table["detectors"]) == {f"WFI{i:02}" for i in range(1, 19)}
    for detector in table["detectors"].values():
        assert tuple(sorted(detector["peak_m2"])) == IMAGING_FILTERS
        assert re.fullmatch(r"[0-9a-f]{64}", detector["sha256"])
