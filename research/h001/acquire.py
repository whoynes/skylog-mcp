"""Fetch 100 metadata rows, five engineering channels and bounded Parquet footers."""

import csv
import hashlib
import json
import re
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import duckdb
import requests

from skylog import roman
from skylog.worker import ENDPOINT

ROOT = Path(__file__).resolve().parent
CACHE = ROOT.parents[1] / ".skylog" / "h001"
CHANNELS = [f"QBJ_{i}" for i in range(1, 5)] + ["MODE"]
EDP = "https://mast.stsci.edu/edp/api/v0.1/mnemonics/spa/roman/data"


def footer(key):
    product = f"{key}/{key}_cat.parquet"
    cached = CACHE / f"{key}.json"
    if cached.exists():
        return json.loads(cached.read_text())
    for length in (65536, 262144):
        with requests.get(
            ENDPOINT,
            params={"product_name": product},
            headers={"Range": f"bytes=-{length}"},
            stream=True,
            timeout=35,
        ) as r:
            r.raise_for_status()
            bounds = re.fullmatch(
                r"bytes (\d+)-(\d+)/(\d+)", r.headers.get("Content-Range", "")
            )
            if r.status_code != 206 or not bounds:
                raise ValueError("Server did not return a byte range")
            start, end, size = map(int, bounds.groups())
            b = r.raw.read(length + 1)
            if (
                end != size - 1
                or start != size - length
                or len(b) != length
                or b[-4:] != b"PAR1"
            ):
                raise ValueError("Invalid Parquet tail")
            n = int.from_bytes(b[-8:-4], "little") + 8
            if n > length:
                continue
            # Read only footer metadata in a temporary sparse file.
            with tempfile.NamedTemporaryFile(suffix=".parquet") as f:
                f.write(b"PAR1")
                f.seek(start)
                f.write(b)
                f.flush()
                with duckdb.connect(config={"threads": 1}) as db:
                    count = db.execute(
                        "SELECT num_rows FROM parquet_file_metadata(?)", [f.name]
                    ).fetchone()[0]
                    filename = (
                        db.execute(
                            "SELECT value FROM parquet_kv_metadata(?) WHERE key='roman.meta.filename'",
                            [f.name],
                        )
                        .fetchone()[0]
                        .decode()
                    )
            if filename != product.split("/")[1]:
                raise ValueError("Wrong file")
            row = {
                "file_set": key,
                "count": count,
                "product_bytes": size,
                "footer_bytes": n,
                "footer_sha256": hashlib.sha256(b[-n:]).hexdigest(),
            }
            cached.write_text(json.dumps(row))
            return row
    raise ValueError("Footer exceeds limit")


def collect(key):
    try:
        return footer(key)
    except (requests.RequestException, ValueError, duckdb.Error) as error:
        print(key, type(error).__name__, flush=True)
        return {"file_set": key, "count": None}


def fetch_channel(channel):
    name = "SCF_AC_SDR_" + channel
    path = CACHE / f"all-{name}.csv"
    if not path.exists():
        r = requests.get(
            EDP,
            params={
                "mnemonic": name,
                "s_time": "2026-09-15T22:08:30",
                "e_time": "2026-09-15T23:47:10",
                "result_format": "csv",
            },
            timeout=80,
        )
        r.raise_for_status()
        path.write_bytes(r.content)
    with path.open() as handle:
        rows = list(csv.DictReader(handle))
    print(name, len(rows), rows[-1]["ObsTime"], flush=True)


if __name__ == "__main__":
    CACHE.mkdir(parents=True, exist_ok=True)
    path = CACHE / "fields.json"
    if not path.exists():
        path.write_text(
            json.dumps(
                roman.search(
                    roman.criteria(
                        1054, detector="WFI01", optical_element="F146", limit=100
                    )
                )
            )
        )
    fields = sorted(
        (
            r
            for r in json.loads(path.read_text())
            if r["guide_mode"] == "NONE"
            and r["exposure_start_time"].startswith("2026-09-15")
            and r["exposure_time"] == 66.41188
        ),
        key=lambda r: r["fileSetName"],
    )
    if len(fields) != 60:
        raise ValueError(
            "Expected 30 unguided pairs. Review selection before rerunning."
        )
    with ThreadPoolExecutor(max_workers=3) as pool:
        list(pool.map(fetch_channel, CHANNELS))
        records = list(pool.map(collect, [r["fileSetName"] for r in fields]))
    for row, record in zip(fields, records, strict=True):
        row.update(record)
    (ROOT / "visits.json").write_text(json.dumps(fields, indent=2) + "\n")
    print("Valid counts", sum(r["count"] is not None for r in records))
