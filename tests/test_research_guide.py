"""Run the catalog-counts guide as two independent MCP clients."""

import asyncio
import json
import re

import duckdb
from test_local_protocol import call, client

from skylog.local_cache import Cache

GUIDE = "skill://skylog-research/references/catalog-counts.md"


def _catalog(catalog):
    with duckdb.connect() as db:
        db.execute(
            """COPY (SELECT i AS label,
                CASE WHEN i <= 25 THEN 30 + i * 0.0001 ELSE 31 END::DOUBLE AS ra,
                -10.0::DOUBLE AS dec FROM range(1, 31) AS t(i))
                TO ? (FORMAT PARQUET)""",
            [str(catalog)],
        )
    return {"observation": {"fileSetName": "example-a", "optical_element": "F106"}}


async def _example(session):
    guide = (await session.read_resource(GUIDE)).contents[0].text
    (block,) = re.findall(
        r"^```json\s*\n(.*?)\n```\s*$", guide, re.MULTILINE | re.DOTALL
    )
    return json.loads(block)


def test_default_catalog_guide_replay(tmp_path, monkeypatch):
    """Two sessions share verified input bytes. The host carries the query."""
    monkeypatch.setenv("SKYLOG_CACHE_ONLY", "0")
    monkeypatch.setenv("SKYLOG_CACHE_BYTES", "65536")
    product = Cache(tmp_path).get("catalog", "example-a", 65536, _catalog)

    async def exercise():
        async with client(tmp_path, cached=True) as scout:
            resources = (await scout.list_resources()).resources
            assert GUIDE in {str(resource.uri) for resource in resources}
            args = await _example(scout)
            assert args["limit"] == 1
            result = await call(scout, "query_data", **args)
            assert result["input"]["reused"] and len(result["sample"]) == 1
            assert result["input"]["sha256"] == product.sha256
            assert result["count"] == 25 and result["total_count"] == 30
            assert result["rejection_counts"] == {"cone": 5}

        async with client(tmp_path, cached=True) as reviewer:
            replay = await call(reviewer, "query_data", **(args | {"limit": 20}))
            assert len(replay["sample"]) == 20
            for key in (
                "input",
                "selection",
                "count",
                "total_count",
                "rejection_counts",
            ):
                assert result[key] == replay[key]

    asyncio.run(exercise())
