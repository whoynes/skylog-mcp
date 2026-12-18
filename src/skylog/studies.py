"""Local, operator-approved FITS studies. No network access or client-supplied paths."""

import hashlib
import json
import os
import re
import shutil
import tempfile
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path

RESERVE = 5_000_000_000
MAX_OUTPUT = 64 << 20
NAME = re.compile(r"[a-z][a-z0-9_-]{0,47}")
DIGEST = re.compile(r"[0-9a-f]{64}")
BANDS = {"F062", "F087", "F106", "F129", "F146", "F158", "F184", "F213"}


class StudyError(ValueError):
    """Safe to show over MCP. Never include local filenames or upstream errors."""


def _json(data):
    return json.dumps(
        data, sort_keys=True, separators=(",", ":"), allow_nan=False
    ).encode()


def _digest(data):
    return hashlib.sha256(data).hexdigest()


def _require(condition, reason):
    if not condition:
        raise StudyError(reason)


def _directory(path):
    _require(not path.is_symlink() and path.is_dir(), "unknown_study")
    return path


def _read(path, limit, digest=None):
    _require(
        not path.is_symlink() and path.is_file() and 0 < path.stat().st_size <= limit,
        "missing_or_invalid_product",
    )
    data = path.read_bytes()
    _require(digest is None or _digest(data) == digest, "product_checksum_mismatch")
    return data


def _space(root, size):
    _require(shutil.disk_usage(root).free >= RESERVE + size, "insufficient_disk_space")


def _time():
    return datetime.now(UTC).isoformat()


@contextmanager
def _publish(root, target):
    """Serialize writers per installation. Only complete directories become visible."""
    root.mkdir(parents=True, exist_ok=True, mode=0o700)
    _directory(root)
    lock = root / ".writing"
    try:
        lock.mkdir(mode=0o700)
    except FileExistsError:
        raise StudyError("study_writer_busy") from None
    try:
        target.parent.mkdir(exist_ok=True, mode=0o700)
        _directory(target.parent)
        _require(not target.exists() and not target.is_symlink(), "already_registered")
        tmp = Path(tempfile.mkdtemp(dir=root, prefix=".partial-"))
        try:
            yield tmp
            tmp.rename(target)
        finally:
            if tmp.exists():
                shutil.rmtree(tmp)
    finally:
        lock.rmdir()


def _paths(folder, bands):
    _require(1 <= len(bands) <= 5 and set(bands) <= BANDS, "invalid_filters")
    files = {b: folder / (b + ".fits") for b in sorted(bands)}
    for p in files.values():
        _require(
            not p.is_symlink() and p.is_file() and 0 < p.stat().st_size <= 128 << 20,
            "invalid_input",
        )
    return files


def register(root, name, images, request, *, objective="", parent_run_id=None):
    """CLI only. Copy trusted, finite local files into private, immutable snapshots."""
    from .science import plan

    _require(NAME.fullmatch(name), "invalid_dataset_id")
    _require(1 <= len(images) <= 5 and set(images) <= BANDS, "invalid_filters")
    _require(len(objective) <= 500, "objective_too_long")
    if parent_run_id:
        status(root, parent_run_id)
    target = root / "datasets" / name
    with _publish(root, target) as temp:
        sizes = []
        for p in images.values():
            _require(not p.is_symlink() and p.is_file(), "invalid_input")
            sizes.append(p.stat().st_size)
        _require(all(0 < n <= 128 << 20 for n in sizes), "invalid_input_size")
        _space(root, sum(sizes) + MAX_OUTPUT + 2**20)
        for (band, path), size in zip(images.items(), sizes, strict=True):
            with path.open("rb") as src, (temp / (band + ".fits")).open("xb") as dst:
                # Bound the copy even if an operator replaces a source during import.
                remaining = size
                while chunk := src.read(min(remaining, 1 << 20)):
                    dst.write(chunk)
                    remaining -= len(chunk)
                _require(
                    remaining == 0 and not src.read(1), "input_changed_during_copy"
                )
        files = _paths(temp, images)
        info = plan(files, **request)
        record = {
            "schema": "skylog.dataset/1",
            "dataset_id": name,
            "registered": _time(),
            "objective": objective,
            "parent_run_id": parent_run_id,
            "bands": list(files),
            "request": request,
            "inputs": {i["band"]: i["sha256"] for i in info["inputs"]},
        }
        (temp / "dataset.json").write_bytes(_json(record))
    return prepare(root, name)


def _dataset(root, name):
    _require(NAME.fullmatch(name), "invalid_dataset_id")
    _directory(root)
    folder = _directory(_directory(root / "datasets") / name)
    data = json.loads(_read(folder / "dataset.json", 16 << 10))
    _require(data["dataset_id"] == name, "dataset_id_mismatch")
    return data, _paths(folder, data["bands"])


def prepare(root, name):
    from .science import plan

    data, files = _dataset(root, name)
    info = plan(files, **data["request"])
    _require(
        {i["band"]: i["sha256"] for i in info["inputs"]} == data["inputs"],
        "input_checksum_mismatch",
    )
    if data["parent_run_id"]:
        status(root, data["parent_run_id"])
    result = {
        "dataset": data,
        "analysis": info,
        "network_bytes": 0,
        "reserve_bytes": RESERVE,
    }
    digest = _digest(_json(result))
    target = root / "runs" / digest
    return {
        **result,
        "plan_sha256": digest,
        "reusable": target.is_dir() and not target.is_symlink(),
        "free_bytes": shutil.disk_usage(root).free,
    }


def _index(snapshot, plan_sha256, record, digest, start, finish):
    data = snapshot["dataset"]
    plan = snapshot["analysis"]
    _require(
        record["method"] == plan["method"]
        and record["synthetic"] == plan["synthetic"]
        and record["request"] == plan["request"]
        and {i["band"]: i["sha256"] for i in record["inputs"]} == data["inputs"],
        "record_does_not_match_plan",
    )
    return {
        "schema": "skylog.study/1",
        "dataset_id": data["dataset_id"],
        "objective": data["objective"],
        "parent_run_id": data["parent_run_id"],
        "started": start,
        "finished": finish,
        "run_id": plan_sha256,
        "record_sha256": digest,
        "method": record["method"],
        "synthetic": record["synthetic"],
        "request": data["request"],
        "status": record["status"],
        "flags": record["flags"],
        "candidate_count": len(record["candidates"]),
        "artifacts": [a["id"] for a in record["artifacts"]],
    }


def _run(root, run_id):
    _require(DIGEST.fullmatch(run_id), "invalid_run_id")
    _directory(root)
    folder = _directory(_directory(root / "runs") / run_id)
    index = json.loads(_read(folder / "index.json", 16 << 10))
    _require(index["run_id"] == run_id, "run_id_mismatch")
    record = json.loads(
        _read(folder / "record.json", MAX_OUTPUT, index["record_sha256"])
    )
    snapshot = json.loads(_read(folder / "plan.json", 64 << 10, run_id))
    expected = _index(
        snapshot,
        run_id,
        record,
        index["record_sha256"],
        index["started"],
        index["finished"],
    )
    _require(_json(index) == _json(expected), "invalid_run_index")
    return folder, expected, record


def execute(root, name, plan_sha256):
    from .science import analyze

    info = prepare(root, name)
    _require(plan_sha256 == info["plan_sha256"], "stale_plan")
    target = root / "runs" / plan_sha256
    if info["reusable"]:
        folder, index, record = _run(root, plan_sha256)
        for artifact in record["artifacts"]:
            _artifact(folder, artifact)
        return {**index, "reused": True}
    with _publish(root, target) as tmp:
        _space(root, MAX_OUTPUT + (2 << 20))
        data, files = _dataset(root, name)
        _require(data == info["dataset"], "stale_plan")
        start = _time()
        analyze(files, **data["request"], output=tmp)
        _require(prepare(root, name)["plan_sha256"] == plan_sha256, "stale_plan")
        raw = _read(tmp / "record.json", MAX_OUTPUT)
        record = json.loads(raw)
        _require(
            sum(f.stat().st_size for f in tmp.iterdir()) <= MAX_OUTPUT,
            "output_too_large",
        )
        _require(
            {i["band"]: i["sha256"] for i in record["inputs"]} == data["inputs"],
            "stale_plan",
        )
        for artifact in record["artifacts"]:
            _artifact(tmp, artifact)
        snapshot = {
            key: info[key]
            for key in ("dataset", "analysis", "network_bytes", "reserve_bytes")
        }
        (tmp / "plan.json").write_bytes(_json(snapshot))
        index = _index(snapshot, plan_sha256, record, _digest(raw), start, _time())
        (tmp / "index.json").write_bytes(_json(index))
    return {**index, "reused": False}


def inventory(root):
    """Only return opaque run and dataset names, including on first use."""
    if not root.exists():
        return {"datasets": [], "runs": []}
    _directory(root)
    result = {}
    for key, pattern in [("datasets", NAME), ("runs", DIGEST)]:
        folder = root / key
        paths = (
            []
            if not folder.exists()
            else [
                p
                for p in _directory(folder).iterdir()
                if pattern.fullmatch(p.name) and not p.is_symlink() and p.is_dir()
            ]
        )
        result[key] = [
            p.name
            for p in sorted(paths, key=lambda p: p.stat().st_mtime, reverse=True)[:20]
        ]
        result[key + "_total"] = len(paths)
    return result


def status(root, run_id):
    from .science.ridges import criteria

    _, index, record = _run(root, run_id)
    return {
        **index,
        "assumptions": record.get("assumptions", []),
        "next_tests": record.get("next_tests", []),
        "inputs": record["inputs"],
        "counts": record["counts"],
        "parameters": record["parameters"],
        "shape": record["shape"],
        "scale_arcsec": record["scale_arcsec"],
        "ridges": [_ridge_summary(run_id, group) for group in record.get("ridges", [])],
        "ridge_screened": "ridges" in record,
        "ridge_criteria": criteria() if record["method"] == "wfi-cutout/1.1" else None,
    }


def _ridge_summary(run_id, group):
    return {
        **{k: v for k, v in group.items() if k != "member_ids"},
        "id": run_id + "." + group["id"],
        "label": group["id"],
        "member_count": len(group["member_ids"]),
    }


def _peak_summary(run_id, record, row):
    return {
        **{
            k: row[k]
            for k in ("ra_deg", "dec_deg", "score", "flags", "shape", "x", "y")
        },
        "label": row["id"],
        "id": run_id + "." + row["id"],
        "png_xy": [row["x"], record["shape"][0] - 1 - row["y"]],
    }


def candidates(root, run_id, offset, limit):
    _require(0 <= offset and 1 <= limit <= 20, "invalid_page")
    _, index, record = _run(root, run_id)
    rows = record["candidates"]
    return {
        "run_id": run_id,
        "status": index["status"],
        "synthetic": index["synthetic"],
        "total": len(rows),
        "study_flags": index["flags"],
        "counts": record["counts"],
        "offset": offset,
        "next_offset": offset + limit if offset + limit < len(rows) else None,
        "candidates": [
            _peak_summary(run_id, record, row) for row in rows[offset : offset + limit]
        ],
    }


def local_id(run_id, key, record):
    """Accept a local display label or an ID with this exact run prefix."""
    for item in record["candidates"] + record.get("ridges", []):
        if key in (item["id"], run_id + "." + item["id"]):
            return item["id"]
    raise StudyError("unknown_candidate_or_ridge")


def inspect(root, run_id, candidate_id):
    from .science import inspect as inspect_source

    _, index, record = _run(root, run_id)
    label = local_id(run_id, candidate_id, record)
    for group in record.get("ridges", []):
        if label == group["id"]:
            peaks = {p["id"]: p for p in record["candidates"]}
            return {
                "run_id": run_id,
                "synthetic": index["synthetic"],
                "ridge": _ridge_summary(run_id, group),
                "member_labels": group["member_ids"],
                "members": [
                    _peak_summary(run_id, record, peaks[k])
                    for k in group["member_ids"][:20]
                ],
                "study_flags": record["flags"],
                "assumptions": record["assumptions"],
                "next_tests": record["next_tests"],
            }
    peak = inspect_source(record, label)
    return {
        "run_id": run_id,
        "synthetic": index["synthetic"],
        "candidate": peak | _peak_summary(run_id, record, peak),
    }


def _artifact(folder, item):
    allowed = {
        "observed": "observed.png",
        "roman_rgb": "roman_rgb.png",
        "residual": "residual.png",
        "aligned": "aligned.fits",
    }
    filename = allowed.get(item["id"])
    _require(filename and item["filename"] == filename, "invalid_artifact")
    raw = _read(folder / filename, MAX_OUTPUT, item["sha256"])
    _require(len(raw) == item["bytes"], "invalid_artifact")
    return raw


def product(root, run_id, artifact_id):
    folder, index, record = _run(root, run_id)
    for item in record["artifacts"]:
        if item["id"] == artifact_id:
            return (
                {
                    **item,
                    "run_id": run_id,
                    "synthetic": index["synthetic"],
                    "study_flags": index["flags"],
                },
                _artifact(folder, item),
                record,
            )
    raise StudyError("unknown_artifact")


def artifact(root, run_id, artifact_id):
    info, raw, _ = product(root, run_id, artifact_id)
    return info, raw


def compare(root, run_id, references, radius):
    from .science.review import compare_positions

    info, raw, record = product(root, run_id, "aligned")
    return {
        "run_id": run_id,
        "method": record["method"],
        "synthetic": info["synthetic"],
        "study_flags": record["flags"],
        "counts": record["counts"],
        **compare_positions(record, raw, references, radius),
    }


def configured_root(desktop=False):
    override = os.getenv("SKYLOG_STUDIES_DIR")
    if override:
        path = Path(override)
        _require(path.is_absolute(), "SKYLOG_STUDIES_DIR must be absolute")
        return path
    if desktop:
        return Path.home() / ".local/share/skylog/desktop/studies"
    module = Path(__file__).resolve()
    if module.parent.parent.name == "src":
        return module.parents[2] / ".skylog/quickstart/studies"
    return Path.home() / ".local/share/skylog/studies"
