"""A second stdio client observes the first client's regional reservations."""

import asyncio

import pytest
import test_protocol
from test_protocol import call, client

BOOT = """
import os
import sys
from psycopg.conninfo import conninfo_to_dict
from skylog import roman, server, worker

database_host = conninfo_to_dict(os.environ["SKYLOG_DATABASE_URL"]).get("host")

def offline(event, args):
    # psycopg resolves named hosts in Python before libpq connects.
    if event == "socket.getaddrinfo" and args[0] == database_host:
        return
    if event in {"socket.connect", "socket.getaddrinfo"}:
        raise AssertionError("Archive network access in offline admission test")

sys.addaudithook(offline)

def search(params):
    assert params["dataset_category"] == "skycell"
    assert params["optical_element"] == "F106"
    return [
        {"fileSetName": name, "optical_element": "F106", "dataset_category": "skycell",
         "s_region": "CIRCLE ICRS 12 0 1"}
        for name in ("east", "west")
    ]

class Manifest:
    def get_product_list(self, names, batch_size):
        sizes = {"east": 8, "west": 13}
        return [{"dataset": name, "filename": name + "_cat.parquet", "access": "PUBLIC",
                 "uri": name + "/" + name + "_cat.parquet", "size": sizes[name]}
                for name in names]

roman.search = search
worker.MastMissions = lambda mission: Manifest()
server.main()
"""


def test_admission_across_stdio_clients(conn, tmp_path, monkeypatch):
    monkeypatch.setattr(test_protocol, "BOOT", BOOT)
    schema = conn.execute("SHOW search_path").fetchone()[0]
    args = {
        "ra": 12,
        "dec": 0,
        "radius_arcmin": 1,
        "filters": ["F106"],
        "budget_bytes": 21,
        "purpose": "compare synthetic tiles",
    }

    async def exercise():
        async with client("scout", schema, tmp_path) as scout:
            tools = {t.name: t.inputSchema for t in (await scout.list_tools()).tools}
            assert set(tools["request_region"]["required"]) == set(args)
            for invalid in (
                {"budget_bytes": -1},
                {"filters": ["GRISM"]},
                {"purpose": " "},
            ):
                assert (await scout.call_tool("request_region", args | invalid)).isError
            denied = await call(
                scout, "request_region", **(args | {"budget_bytes": 20})
            )
            assert denied["plan"]["eligible"] is False
            assert denied["plan"]["admitted"] is False
            assert "caller_budget_exceeded" in denied["plan"]["blockers"]
            assert (await call(scout, "list_requests"))["requests"] == []
            status = await call(scout, "cache_status")
            assert status["queued_jobs"] == status["reserved_bytes"] == 0

            accepted = await call(scout, "request_region", **args)
            assert accepted["plan"]["eligible"] is True
            assert accepted["plan"]["admitted"] is True
            assert accepted["plan"]["blockers"] == []

        async with client("reviewer", schema, tmp_path) as reviewer:
            status = await call(reviewer, "cache_status")
            assert status["reserved_bytes"] == 21
            assert status["queued_jobs"] == 2
            assert status["staged_bytes"] == 0
            assert status["remaining_bytes"] == status["quota_bytes"] - 21
            second = await call(reviewer, "request_region", **args)
            assert second["plan"]["admitted"] is True
            assert await call(reviewer, "cache_status") == status
            requests = (await call(reviewer, "list_requests"))["requests"]
            assert {(r["file_set"], r["agent"]) for r in requests} == {
                (name, agent)
                for name in ("east", "west")
                for agent in ("scout", "reviewer")
            }
            assert len(requests) == 4
            assert len({r["id"] for r in requests}) == 2

    asyncio.run(exercise())


@pytest.mark.parametrize(
    ("region_limit", "minimum_free", "blocker"),
    [(20, 0, "operator_budget_exceeded"), (21, 80, "insufficient_disk")],
)
def test_server_limits_over_stdio(
    conn, tmp_path, monkeypatch, region_limit, minimum_free, blocker
):
    # A 21-byte selection with 100 bytes free violates each limit by one byte.
    limits = f"""
import os
from skylog import planning
os.environ["SKYLOG_MAX_REGION_BYTES"] = "{region_limit}"
os.environ["SKYLOG_MIN_FREE_BYTES"] = "{minimum_free}"
planning._cache_free_bytes = lambda: 100
"""
    monkeypatch.setattr(test_protocol, "BOOT", limits + BOOT)
    schema = conn.execute("SHOW search_path").fetchone()[0]

    async def exercise():
        async with client("scout", schema, tmp_path) as scout:
            result = await call(
                scout,
                "request_region",
                ra=12,
                dec=0,
                radius_arcmin=1,
                filters=["F106"],
                budget_bytes=1_000_000,
                purpose="check operator limits",
            )
            plan = result["plan"]
            assert plan["eligible"] is False and plan["admitted"] is False
            assert plan["blockers"] == [blocker]
            assert plan["bytes"]["known_transfer"] == 21
            assert plan["bytes"]["operator_region_limit"] == region_limit
            assert plan["bytes"]["minimum_free"] == minimum_free
            assert (await call(scout, "list_requests"))["requests"] == []
            status = await call(scout, "cache_status")
            assert status["queued_jobs"] == status["reserved_bytes"] == 0

    asyncio.run(exercise())
