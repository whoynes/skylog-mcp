"""Verify the release-specific catalog dictionary through the stdio protocol."""

import asyncio
import hashlib
import re

import duckdb
import test_protocol
from test_protocol import call, client

from skylog import ledger

BOOT = """
import os
import sys
from psycopg.conninfo import conninfo_to_dict
from skylog import server

db_host = conninfo_to_dict(os.environ["SKYLOG_DATABASE_URL"]).get("host")

def offline(event, args):
    if event == "socket.getaddrinfo" and args[0] == db_host:
        return
    if event in {"socket.connect", "socket.getaddrinfo"}:
        raise AssertionError("Unexpected network access while explaining a column")

sys.addaudithook(offline)
server.main()
"""


def test_explain_column_over_stdio(conn, tmp_path, monkeypatch):
    monkeypatch.setattr(test_protocol, "BOOT", BOOT)
    schema = conn.execute("SHOW search_path").fetchone()[0]
    context = {"romancal_version": "1.2.0", "level": "L2"}

    async def exercise():
        async with client("dictionary-reader", schema, tmp_path) as session:
            tools = {t.name: t.inputSchema for t in (await session.list_tools()).tools}
            definition = tools["explain_column"]
            assert set(definition["required"]) == {
                "column",
                "romancal_version",
                "level",
            }
            assert "value" in definition["properties"]
            assert "signed_int32" in definition["properties"]

            async def explain(column, **overrides):
                args = {"column": column, **context, **overrides}
                result = await call(session, "explain_column", **args)
                for key in ("column", "romancal_version", "level"):
                    assert result[key] == args[key]
                assert result["meaning"].strip() and "unit" in result
                assert isinstance(result["caveats"], list)
                assert all(isinstance(item, str) for item in result["caveats"])
                assert result["sources"]
                for source in result["sources"]:
                    assert source["url"].startswith("https://")
                    assert re.fullmatch(r"[0-9a-f]{64}", source["sha256"])
                return result

            ra = await explain("ra")
            assert ra["unit"].lower() in {"deg", "degree", "degrees"}
            modern = await explain("image_flags", value=16512)
            assert [(bit["mask"], bit["name"]) for bit in modern["decoded"]] == [
                (128, "OUTLIER")
            ]
            assert modern["decoded"][0]["meaning"].strip()
            assert modern["unknown_mask"] == 16384
            assert {"dqflags.py", "_utils.py", "source_catalog_step.py"} <= {
                source["url"].rsplit("/", 1)[1] for source in modern["sources"]
            }
            signed = await explain(
                "image_flags", level="L3", value=-(2**31), signed_int32=True
            )
            assert signed["raw_value"] == -(2**31)
            assert signed["value"] == 2**31 and signed["unknown_mask"] == 0
            assert [(bit["mask"], bit["name"]) for bit in signed["decoded"]] == [
                (2**31, "REFERENCE_PIXEL")
            ]
            caveats = " ".join(signed["caveats"]).lower()
            assert "weight" in caveats and "dq" in caveats
            legacy = await explain("image_flags", romancal_version="0.20.2", value=0)
            assert "zero" in " ".join(legacy["caveats"]).lower()
            secondary = await explain("image_flags2", value=2**32 - 1)
            assert secondary["decoded"] == [] and secondary["unknown_mask"] == 2**32 - 1

            exposure = await explain("warning_flags", value=1)
            mosaic = await explain("warning_flags", level="L3", value=1)
            assert exposure["decoded"][0]["name"] == "CENTROID"
            assert "DO_NOT_USE" in exposure["decoded"][0]["meaning"]
            flag = mosaic["decoded"][0]
            description = (
                (flag["name"] + " " + flag["meaning"]).lower().replace("_", " ")
            )
            assert (
                flag["mask"] == 1 and "zero" in description and "weight" in description
            )

            for changes in (
                {"column": "undefined_column"},
                {"romancal_version": "1.2.1"},
                {"level": "L4"},
                {"value": -1},
                {"value": 2**32},
                {"value": True},
                {"value": "1"},
                {"column": "ra", "value": 0},
                {"signed_int32": True, "value": -(2**31) - 1},
                {"signed_int32": True, "value": 2**31},
                {"signed_int32": True, "value": False},
                {"signed_int32": "true", "value": -1},
            ):
                args = {"column": "image_flags", **context, **changes}
                assert (await session.call_tool("explain_column", args)).isError, (
                    changes
                )

    asyncio.run(exercise())
    succeeded, failed = conn.execute(
        """SELECT count(*) FILTER (WHERE succeeded), count(*) FILTER (WHERE NOT succeeded)
           FROM tool_log WHERE agent='dictionary-reader' AND tool='explain_column'"""
    ).fetchone()
    assert succeeded == 7
    # Range errors and the value on ra reach the tool after schema validation.
    assert failed >= 2


def test_signed_flag_selection_over_stdio(conn, tmp_path, monkeypatch):
    monkeypatch.setattr(test_protocol, "BOOT", BOOT)
    schema = conn.execute("SHOW search_path").fetchone()[0]
    rows = [(1, 0), (2, 1), (3, -(2**31)), (4, -(2**31) + 1), (5, None)]
    parquet = tmp_path / "signed.parquet"
    with duckdb.connect() as db:
        db.execute("CREATE TABLE detections(label INTEGER, image_flags INTEGER)")
        db.executemany("INSERT INTO detections VALUES (?, ?)", rows)
        db.execute("COPY detections TO ? (FORMAT PARQUET)", [str(parquet)])
    digest = hashlib.sha256(parquet.read_bytes()).hexdigest()
    cache_path = tmp_path / "sha256" / digest
    cache_path.parent.mkdir()
    parquet.rename(cache_path)
    ledger.record_search(
        conn,
        agent="fixture",
        criteria={},
        results=[{"fileSetName": "signed", "optical_element": "F106"}],
    )
    conn.execute(
        """INSERT INTO retrieval_jobs(file_set,status,uri,sha256,size_bytes)
           VALUES ('signed','staged',%s,%s,%s)""",
        (cache_path.as_uri(), digest, cache_path.stat().st_size),
    )

    async def exercise():
        async with client("flag-reader", schema, tmp_path) as session:
            for mask, signed, expected in (
                (1, False, [rows[0]]),
                (1, True, [rows[0], rows[2]]),
                (2**31, True, rows[:2]),
            ):
                selection = {
                    "flag_masks": {"image_flags": mask},
                    "columns": ["label", "image_flags"],
                }
                if signed:
                    selection["signed_int32_flags"] = ["image_flags"]
                result = await call(
                    session,
                    "query_data",
                    report="catalog",
                    file_set="signed",
                    selection=selection,
                    limit=5,
                )
                assert result["sample"] == [
                    {"label": label, "image_flags": raw} for label, raw in expected
                ]
                assert result["count"] == len(expected) and result["total_count"] == 5
                assert result["rejection_counts"] == {
                    "flags:image_flags": 5 - len(expected)
                }

    asyncio.run(exercise())
    assert conn.execute(
        """SELECT count(*) FROM tool_log
           WHERE agent='flag-reader' AND tool='query_data' AND succeeded"""
    ).fetchone() == (3,)
