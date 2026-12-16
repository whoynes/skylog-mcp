"""Run the catalog-counts guide as two independent MCP clients."""

import asyncio
import hashlib
import json
import re

import duckdb
from test_protocol import call, client

from skylog import ledger

GUIDE = "skill://skylog-research/references/catalog-counts.md"


def test_catalog_count_guide_over_stdio(conn, tmp_path):
    schema = conn.execute("SHOW search_path").fetchone()[0]
    catalog = tmp_path / "fixture.parquet"
    with duckdb.connect() as db:
        db.execute(
            """COPY (SELECT i AS label,
                CASE WHEN i <= 25 THEN 30 + i * 0.0001 ELSE 31 END::DOUBLE AS ra,
                -10.0::DOUBLE AS dec FROM range(1, 31) AS t(i))
                TO ? (FORMAT PARQUET)""",
            [str(catalog)],
        )
    digest = hashlib.sha256(catalog.read_bytes()).hexdigest()
    staged = tmp_path / "sha256" / digest
    staged.parent.mkdir()
    catalog.rename(staged)
    search_id = ledger.record_search(
        conn,
        agent="fixture",
        criteria={},
        results=[{"fileSetName": "example-a", "optical_element": "F106"}],
    )
    conn.execute(
        """INSERT INTO retrieval_jobs(file_set,status,uri,sha256,size_bytes)
           VALUES ('example-a','staged',%s,%s,%s)""",
        (staged.as_uri(), digest, staged.stat().st_size),
    )
    keyword = "catalog-cone-replay"

    async def exercise():
        async with client("scout", schema, tmp_path) as scout:
            resources = (await scout.list_resources()).resources
            assert GUIDE in {str(resource.uri) for resource in resources}
            guide = (await scout.read_resource(GUIDE)).contents[0].text
            (block,) = re.findall(
                r"^```json\s*\n(.*?)\n```\s*$", guide, re.MULTILINE | re.DOTALL
            )
            args = json.loads(block)
            assert args["limit"] == 1
            result = await call(scout, "query_data", **args)
            assert len(result["sample"]) == 1
            assert result["count"] == 25 and result["total_count"] == 30
            assert result["input"]["sha256"] == digest
            assert result["input"]["search_id"] == search_id
            evidence = {
                "query": args,
                "selection": result["selection"],
                "sha256": result["input"]["sha256"],
                "count": result["count"],
                "total_count": result["total_count"],
                "rejection_counts": result["rejection_counts"],
            }
            saved = await call(
                scout,
                "write_ledger",
                search_id=result["input"]["search_id"],
                note=f"{keyword}: detections within the cone\n"
                + json.dumps(evidence, separators=(",", ":")),
            )

        async with client("reviewer", schema, tmp_path) as reviewer:
            ledger_result = await call(reviewer, "read_ledger", keyword=keyword)
            (note,) = ledger_result["notes"]
            assert note["id"] == saved["note_id"]
            assert note["agent"] == "scout" and note["request_id"] == search_id
            evidence = json.loads(note["note"].split("\n", 1)[1])
            assert evidence["query"] == args
            replay = await call(
                reviewer,
                "query_data",
                **(evidence["query"] | {"limit": 20}),
            )
            assert replay["input"]["sha256"] == evidence["sha256"]
            assert replay["selection"] == evidence["selection"]
            assert replay["count"] == evidence["count"] == 25
            assert replay["total_count"] == evidence["total_count"] == 30
            assert (
                replay["rejection_counts"]
                == evidence["rejection_counts"]
                == {"cone": 5}
            )
            assert len(replay["sample"]) == 20

    asyncio.run(exercise())
    assert conn.execute("SELECT file_set,status FROM retrieval_jobs").fetchall() == [
        ("example-a", "staged")
    ]
    assert conn.execute("SELECT count(*) FROM retrieval_requests").fetchone() == (0,)
