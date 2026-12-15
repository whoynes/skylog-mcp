"""Compare two neighboring Roman F146 catalogs. Run from any directory."""

import json
from pathlib import Path

import duckdb
import numpy as np

out = Path(__file__).resolve().parent
cache = out.parents[1] / ".skylog"
pointings = json.loads((out / "pointing.json").read_text())["results"]
files = [cache / "sha256" / p["catalog_sha256"] for p in pointings]
cats = [duckdb.read_parquet(str(f)).fetchnumpy() for f in files]
center = np.mean([[p["ra"], p["dec"]] for p in pointings], axis=0)
scale = np.array([np.cos(np.radians(center[1])), 1]) * 3600
xy = [(np.column_stack((c["ra"], c["dec"])) - center) * scale for c in cats]
# Inscribed square in sky coordinates, split into 36 equal-area blocks.
for p in pointings:
    vertices = np.array(p["s_region"].split()[2:], float).reshape(-1, 2)
    v = (vertices - center) * scale
    edges = np.roll(v, -1, axis=0) - v
    for corner in ([144, 144], [144, -144], [-144, 144], [-144, -144]):
        cross = edges[:, 0] * (corner[1] - v[:, 1]) - edges[:, 1] * (
            corner[0] - v[:, 0]
        )
        assert np.all(cross > 0) or np.all(cross < 0)


def shape(c, mask):
    z = np.mean(np.exp(2j * np.radians(c["orientation_sky"][mask].astype(float))))
    return dict(
        n=int(mask.sum()),
        axis_deg=float(np.degrees(np.angle(z)) / 2),
        resultant=float(abs(z)),
        **{
            k: float(np.nanmedian(c[k][mask]))
            for k in (
                "ellipticity",
                "semimajor",
                "semiminor",
                "kron_abmag",
                "aper04_flux",
            )
        },
    )


def compare(masks):
    blocks = np.array(
        [
            np.histogram2d(*z[m].T, bins=6, range=[[-144, 144]] * 2)[0].ravel()
            for z, m in zip(xy, masks)
        ]
    )
    draws = blocks[:, np.random.default_rng(1054).integers(36, size=(5000, 36))].sum(
        axis=2
    )
    return {
        "shapes": [shape(c, m) for c, m in zip(cats, masks)],
        "deficit": float(1 - blocks[0].sum() / blocks[1].sum()),
        "spatial_interval": np.percentile(
            1 - draws[0] / draws[1], [2.5, 97.5]
        ).tolist(),
        "fewer_in_first": int(sum(blocks[0] < blocks[1])),
    }


core = [np.max(abs(z), axis=1) < 144 for z in xy]
result = {
    "files": [f.name for f in files],
    "exposures": [p["fileSetName"] for p in pointings],
    "full": [shape(c, np.ones(len(z), bool)) for c, z in zip(cats, xy)],
    "core": compare(core),
}
for name, cut in {
    "warning_free": lambda c: c["warning_flags"] == 0,
    "isolated": lambda c: c["nn_distance"] > 1,
    "high_significance": lambda c: c["det_significance"] >= 10,
    "mag_16_17": lambda c: (c["kron_abmag"] >= 16) & (c["kron_abmag"] < 17),
    "template_zero": lambda c: c["det_template"] == 0,
}.items():
    result[name] = compare([m & cut(c) for c, m in zip(cats, core)])


def correlation(a, b):
    # Zero-pad the core. Only small lags are inspected.
    def fft(z):
        return np.fft.rfft2(np.histogram2d(*z.T, bins=1536, range=[[-192, 192]] * 2)[0])

    fa = fft(a)
    corr = np.fft.irfft2(fa * (fa if a is b else fft(b)).conj())
    lags = np.arange(-32, 33)
    cut = corr[np.ix_(lags, lags)]
    east, north = np.meshgrid(lags / 4, lags / 4, indexing="ij")
    controls = {
        "near_axis": round(float(cut[33, 42])),
        "perpendicular": round(float(cut[42, 31])),
    }
    peaks = []
    for _ in range(5):
        i, j = np.unravel_index(cut.argmax(), cut.shape)
        x, y = east[i, j], north[i, j]
        peaks.append([float(x), float(y), round(float(cut[i, j]))])
        cut[np.hypot(east - x, north - y) < 1.25] = -1
    return {"peaks": peaks, "controls": controls}


a, b = [z[m] for z, m in zip(xy, core)]
result["lag_peaks"] = [correlation(a, a), correlation(b, b), correlation(a, b)]
(out / "catalogs.json").write_text(json.dumps(result, indent=2) + "\n")
