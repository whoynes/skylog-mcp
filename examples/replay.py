"""Replay the two measured Roman exposures with only the Python standard library."""

import json
from pathlib import Path

INPUT = Path(__file__).resolve().parents[1] / "research/h001/mcp-results.json"


def main():
    data = json.loads(INPUT.read_text())
    pair = data["compare_catalogs"][0]
    attitude = {row["file_set"]: row for row in data["measure_motion"]}
    print("Skylog  /  Recorded Roman observations  /  Program 1054 · WFI01 · F146")
    for cat in pair["catalogs"]:
        key = cat["file_set"]
        print(
            f"{key}   {cat['rows']:6,} rows   {attitude[key]['attitude_rms_arcsec']:.3f} arcsec RMS"
        )
    print("\nDetector interior     Exposure 1   Exposure 2   Change vs 2")
    for cut, row in pair["minimum_significance"].items():
        a, b = row["counts"]
        delta = f"{a / b - 1:+.1%}" if b else "undefined"
        print(f"Significance >= {cut:<3}   {a:10,}   {b:10,}   {delta:>11}")
    print(
        "\nThe difference reverses at higher significance. Row counts alone cannot measure lost stars."
    )


if __name__ == "__main__":
    main()
