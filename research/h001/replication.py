"""Run from repository root with .venv/bin/python research/h001/replication.py."""

import csv
import json
from pathlib import Path

import duckdb
import numpy as np
from h001_inputs import catalog_paths

root = Path(".skylog")
rows = json.loads((Path(__file__).with_name("pointing.json")).read_text())["results"]
paths = catalog_paths(rows)
assert len(rows) == len(paths) == 2
telemetry = root / "h001"


def series(name):
    with (telemetry / f"all-SCF_AC_SDR_{name}.csv").open() as f:
        records = list(csv.DictReader(f))
    return {r["ObsTime"]: r["EUValue"] for r in records}


components = [series(f"QBJ_{i}") for i in range(1, 5)]
mode = series("MODE")
rng = np.random.default_rng(1054)
draw = rng.integers(64, size=(5000, 64))
results = []
catalogs = []
for row, path in zip(rows, paths):
    times = sorted(
        t
        for t in components[0]
        if row["exposure_start_time"] <= t <= row["exposure_end_time"]
    )
    assert all(
        np.isclose(
            np.diff(np.array(times, dtype="datetime64[ms]")) / np.timedelta64(1, "ms"),
            250,
            atol=1,
        )
    )
    q = np.array([[float(c[t]) for c in components] for t in times])
    q /= np.linalg.norm(q, axis=1, keepdims=True)
    q[q @ q[0] < 0] *= -1

    # Small-angle rotation distance in four-dimensional unit quaternion space.
    def rms(v):
        return float(
            2
            * np.sqrt(np.mean(np.sum((v - v.mean(0)) ** 2, axis=1)))
            * 180
            * 3600
            / np.pi
        )

    data = (
        duckdb.read_parquet(str(path))
        .project(
            "x_centroid, y_centroid, det_significance, ellipticity, orientation_pix, fwhm"
        )
        .fetchnumpy()
    )
    x, y, sig, e, angle, width = data.values()
    keep = (x >= 128) & (x < 3968) & (y >= 128) & (y < 3968)
    block = ((x[keep] - 128) // 480 + 8 * ((y[keep] - 128) // 480)).astype(int)
    catalogs.append(
        (block, sig[keep], e[keep] * np.exp(2j * np.deg2rad(angle[keep])), width[keep])
    )
    results.append(
        {
            "exposure": row["fileSetName"],
            "sha256_path": path.name,
            "n": len(x),
            "interior": int(keep.sum()),
            "samples": len(q),
            "mode_counts": {
                m: sum(mode[t] == m for t in times)
                for m in sorted({mode[t] for t in times})
            },
            "attitude_rms_arcsec": rms(q),
            "trimmed_2s_rms_arcsec": rms(q[8:-8]),
        }
    )

tests = {}
for threshold in (0, 5, 7, 10, 12):
    counts, shape = [], []
    for block, sig, z, width in catalogs:
        use = np.isfinite(sig) & (sig >= threshold)
        counts.append(np.bincount(block[use], minlength=64))
        mean = np.nanmean(z[use])
        shape.append(
            {
                "coherent_ellipticity": float(abs(mean)),
                "axis_deg": float(np.angle(mean, deg=True) / 2),
                "median_fwhm": float(np.nanmedian(width[use])),
            }
        )
    a, b = counts
    boot = 1 - a[draw].sum(1) / b[draw].sum(1)
    tests[threshold] = {
        "counts": [int(a.sum()), int(b.sum())],
        "deficit": float(1 - a.sum() / b.sum()),
        "spatial_interval": np.quantile(boot, [0.025, 0.975]).tolist(),
        "fewer_in_first": int((a < b).sum()),
        "morphology": shape,
    }

out = {"exposures": results, "minimum_significance": tests}
Path(__file__).with_suffix(".json").write_text(
    json.dumps(out, indent=2, allow_nan=False) + "\n"
)
