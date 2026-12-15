"""Rebuild the CC0 WFI peak-area table from pinned STScI reference files."""

import hashlib
import json
from pathlib import Path

import numpy as np
import requests

REV = "14a9b0c98b0da723d0f2e4c6277956183c1fdd06"
BASE = f"https://raw.githubusercontent.com/RomanSpaceTelescope/roman-technical-information/{REV}/roman_technical_information/data/WideFieldInstrument/Imaging/EffectiveAreas"
OUT = Path(__file__).resolve().parents[1] / "src/skylog/upstream/peak_area.json"


def main():
    tables = {}
    for detector in range(1, 19):
        filename = f"Roman_effarea_v8_SCA{detector:02}_20240301.ecsv"
        response = requests.get(f"{BASE}/{filename}", timeout=30)
        response.raise_for_status()
        lines = [
            line for line in response.text.splitlines() if not line.startswith("#")
        ]
        data = np.genfromtxt(lines, delimiter=",", names=True)
        tables[f"WFI{detector:02}"] = {
            "file": filename,
            "sha256": hashlib.sha256(response.content).hexdigest(),
            "peak_m2": {
                name: float(np.max(data[name]))
                for name in data.dtype.names
                if name.startswith("F")
            },
        }
    OUT.write_text(
        json.dumps({"revision": REV, "detectors": tables}, indent=2, allow_nan=False)
        + "\n"
    )


if __name__ == "__main__":
    main()
