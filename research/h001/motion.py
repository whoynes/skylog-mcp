"""Compare simultaneous attitude estimates with WFI catalog yields by paired visit."""

import csv
import json
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent
CACHE = ROOT.parents[1] / ".skylog" / "h001"
AS = 180 * 3600 / np.pi


def attitude():
    times = None
    data = []
    for channel in ("QBJ_1", "QBJ_2", "QBJ_3", "QBJ_4", "MODE"):
        with (CACHE / f"all-SCF_AC_SDR_{channel}.csv").open() as stream:
            rows = list(csv.DictReader(stream))
        t = np.array([r["ObsTime"] for r in rows], dtype="datetime64[ms]")
        if data:
            assert np.array_equal(t, times)
        times = t
        data.append([r["EUValue"] for r in rows])
    q = np.array(data[:4], dtype=float).T
    assert np.max(abs(np.linalg.norm(q, axis=1) - 1)) < 1e-5
    # Scalar-last quaternion; transform the body X axis into sky coordinates.
    # Check against the archive's V1 coordinates to catch convention errors.
    x, y, z, w = q.T
    v = np.column_stack(
        [1 - 2 * (y * y + z * z), 2 * (x * y + z * w), 2 * (x * z - y * w)]
    )
    return times, q, v, np.array(data[4])


def measure(row, att):
    times, q, v, modes = att
    start, end = [
        np.datetime64(row[f"exposure_{which}_time"]) for which in ("start", "end")
    ]
    use = (times >= start) & (times <= end)
    t = (times[use] - start) / np.timedelta64(1, "s")
    assert len(t) > 250 and np.max(np.diff(t)) < 0.3
    u = v[use]
    a, b = np.radians([row["ra"], row["dec"]])
    basis = np.array(
        [
            [-np.sin(a), np.cos(a), 0],
            [-np.sin(b) * np.cos(a), -np.sin(b) * np.sin(a), np.cos(b)],
        ]
    )
    xy = (u - u.mean(axis=0)) @ basis.T * AS
    _, axes = np.linalg.eigh(xy.T @ xy)
    axis = axes[:, -1]

    def rms(arr):
        return float(np.sqrt(((arr - arr.mean(axis=0)) ** 2).sum(axis=1).mean()))

    # Full 3D attitude span independent of quaternion component convention.
    subset = q[use]
    rot = 2 * np.arccos(np.clip(np.abs(subset @ subset.T).min(), 0, 1)) * AS
    center = u.mean(axis=0)
    ra = float(np.degrees(np.arctan2(center[1], center[0])) % 360)
    dec = float(np.degrees(np.arcsin(center[2])))
    assert abs(ra - row["ra"]) < 1 and abs(dec - row["dec"]) < 1
    return {
        "visit": int(row["visit_id"][-3:]),
        "file_set": row["fileSetName"],
        "count": row["count"],
        "mode_slew_samples": int((modes[use] == "SLEW").sum()),
        "samples": len(t),
        "ra_v1": ra,
        "dec_v1": dec,
        "rotation_span": float(rot),
        "axis_deg": float(np.degrees(np.arctan2(*axis)) % 180),
        "span": float(np.ptp(xy @ axis)),
        "rms": rms(xy),
        "trimmed": rms(xy[(t >= 4) & (t <= end_minus(start, end) - 4)]),
    }


def end_minus(start, end):
    return float((end - start) / np.timedelta64(1, "s"))


def summary(pairs, metric):
    relative = []
    for a, b in pairs:
        high, low = sorted([a, b], key=lambda x: x[metric], reverse=True)
        relative.append(100 * (1 - high["count"] / low["count"]))
    return {
        "pairs": len(pairs),
        "lower": int(np.sum(np.array(relative) > 0)),
        "median_deficit_pct": float(np.median(relative)),
        "range_pct": [float(min(relative)), float(max(relative))],
    }


def main():
    rows = json.loads((ROOT / "visits.json").read_text())
    att = attitude()
    m = [measure(r, att) for r in rows]
    assert [r["count"] for r in m[:2]] == [19158, 26172]
    with (ROOT / "motion.csv").open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(m[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(m)
    pairs = []
    fields = []
    for i in range(0, len(m), 2):
        a, b = rows[i : i + 2]
        assert a["visit_id"] == b["visit_id"] and all(
            a[k] == b[k]
            for k in [
                "detector",
                "optical_element",
                "guide_mode",
                "exposure_time",
                "crds_context",
                "exposure_truncated",
            ]
        )
        assert abs(a["ra"] - b["ra"]) < 0.003 and abs(a["dec"] - b["dec"]) < 0.003
        if i and a["count"] and b["count"]:
            pairs.append(m[i : i + 2])
            field = np.argmin(
                [np.hypot(a["ra"] - r["ra"], a["dec"] - r["dec"]) for r in rows[:12:2]]
            )
            fields.append(int(field))

    # Within each field and exposure order, remove field means before
    # correlating count and relative pointing scatter across repeat visits.
    def centered(values):
        return [
            v - np.mean([w for w, g in zip(values, fields, strict=True) if g == f])
            for v, f in zip(values, fields, strict=True)
        ]

    fixed_order = [
        float(
            np.corrcoef(
                centered([p[k]["rms"] for p in pairs]),
                centered([p[k]["count"] for p in pairs]),
            )[0, 1]
        )
        for k in (0, 1)
    ]
    assert len(pairs) == 29 and len(set(fields)) == 6
    report = {
        "within_field_fixed_order_r": fixed_order,
        "original": m[:2],
        "replication": {
            k: summary(pairs, k) for k in ["rms", "trimmed", "rotation_span"]
        },
        "by_field": [
            summary([p for p, f in zip(pairs, fields, strict=True) if f == i], "rms")
            for i in range(6)
        ],
        "higher_motion_first": sum(a["rms"] > b["rms"] for a, b in pairs),
    }
    (ROOT / "motion.json").write_text(json.dumps(report, indent=2) + "\n")
    print(report)


if __name__ == "__main__":
    main()
