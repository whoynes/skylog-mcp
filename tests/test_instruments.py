from datetime import datetime, timedelta

import pytest

from skylog.instruments import filter_info, measure


def test_detector_tables():
    for i in range(1, 19):
        row = filter_info(
            {
                "fileSetName": "sample",
                "visit_id": "0105401002001001001",
                "detector": f"WFI{i:02}",
                "optical_element": "F146",
            }
        )
        assert row["visit"]["program"] == 1054
        assert 0 < row["nominal_blue_um"] < row["nominal_red_um"]
        assert row["model_peak_area_m2"] > 0
        if i == 1:
            assert row["nominal_blue_um"] == pytest.approx(0.92768)
            assert row["model_peak_area_m2"] == pytest.approx(2.5797)


class Samples:
    def __init__(self, omit=False):
        self.omit = omit

    def query_mnemonic(self, name, start_time, end_time):
        out = []
        for i in range(49):
            if self.omit and name.endswith("1") and i == 20:
                continue
            time = start_time + timedelta(seconds=i / 4)
            value = (
                "ENG"
                if name.endswith("MODE")
                else str((-1) ** i if name.endswith("4") else 0)
            )
            out.append((time.isoformat(), value))
        return out


def test_quaternion_sign_and_gap():
    start = datetime(2026, 9, 15)
    row = {
        "fileSetName": "sample",
        "exposure_start_time": start.isoformat(),
        "exposure_end_time": (start + timedelta(seconds=10)).isoformat(),
    }
    result = measure(row, Samples())
    assert result["attitude_rms_arcsec"] == 0
    assert result["samples"] == 41
    with pytest.raises(ValueError, match="misaligned"):
        measure(row, Samples(True))
    with pytest.raises(ValueError, match="window"):
        measure(
            dict(row, exposure_end_time=(start + timedelta(seconds=600)).isoformat()),
            Samples(),
        )
