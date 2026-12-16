"""A correction survives independent MCP sessions and has only one successor."""

import asyncio

from test_protocol import call, client


def test_correction_history_across_clients(conn, tmp_path):
    schema = conn.execute("SHOW search_path").fetchone()[0]

    async def write(session, text, **links):
        result = await call(session, "write_ledger", note=text, **links)
        assert set(result) == {"note_id"}
        return result["note_id"]

    async def exercise():
        async with client("scout", schema, tmp_path) as scout:
            tools = {t.name: t.inputSchema for t in (await scout.list_tools()).tools}
            for name in ("read_ledger", "write_ledger"):
                assert tools[name]["additionalProperties"] is False
            assert set(tools["write_ledger"]["required"]) == {"note"}
            assert {"note", "supersedes_id", "search_id"} <= set(
                tools["write_ledger"]["properties"]
            )
            assert {"note_id", "before_id", "keyword", "limit"} <= set(
                tools["read_ledger"]["properties"]
            )
            search = (await call(scout, "search_archive", program=1054))["search_id"]
            other = (await call(scout, "search_archive", program=1054))["search_id"]
            original = await write(scout, "Initial count", search_id=search)
            unrelated = await write(scout, "Unrelated field", search_id=other)
            async with client("reviewer", schema, tmp_path) as reviewer:
                for links in (
                    {"supersedes_id": 999999},
                    {"supersedes": original},
                    {"supersedes_id": True},
                    {"search_id": True},
                    {"search_id": str(search)},
                    {"search_id": 999999},
                    {"search_id": other, "supersedes_id": original},
                ):
                    assert (
                        await reviewer.call_tool(
                            "write_ledger", {"note": "invalid", **links}
                        )
                    ).isError
                middle = await write(
                    reviewer, "Recounted sources", supersedes_id=original
                )
                # Both processes ask to correct the same current note.
                contenders = [("scout", scout), ("reviewer", reviewer)]
                results = await asyncio.gather(
                    *(
                        session.call_tool(
                            "write_ledger",
                            {
                                "note": f"Final count by {agent}",
                                "supersedes_id": middle,
                            },
                        )
                        for agent, session in contenders
                    )
                )
                winners = [
                    (agent, r.structuredContent["note_id"])
                    for (agent, _), r in zip(contenders, results, strict=True)
                    if not r.isError
                ]
                assert len(winners) == 1
                author, latest = winners[0]

        async with client("scout", schema, tmp_path) as restarted:
            for args in (
                {"note_id": 999999},
                {"note_id": True},
                {"note_id": original, "limit": True},
                {"note_id": original, "before": middle},
                {"before_id": middle},
                {"note_id": original, "keyword": "count"},
            ):
                assert (await restarted.call_tool("read_ledger", args)).isError
            assert (
                await restarted.call_tool(
                    "write_ledger", {"note": "stale", "supersedes_id": original}
                )
            ).isError

            recent = await call(restarted, "read_ledger", limit=20)
            assert {item["id"] for item in recent["searches"]} == {search, other}
            records = {r["id"]: r for r in recent["notes"]}
            assert set(records) == {original, unrelated, middle, latest}
            expected = [
                (original, "scout", "Initial count", search, None, middle),
                (middle, "reviewer", "Recounted sources", search, original, latest),
                (latest, author, f"Final count by {author}", search, middle, None),
                (unrelated, "scout", "Unrelated field", other, None, None),
            ]
            for key, agent, note, request, parent, child in expected:
                row = records[key]
                assert row["created_at"]
                assert (
                    row["agent"],
                    row["note"],
                    row["request_id"],
                    row["supersedes_id"],
                    row["superseded_by"],
                ) == (agent, note, request, parent, child)

            page = await call(restarted, "read_ledger", note_id=original, limit=1)
            assert page["searches"] == [] and page["current"] == records[latest]
            assert page["notes"] == [records[middle]]
            assert type(page["next_before_id"]) is int
            last = await call(
                restarted,
                "read_ledger",
                note_id=original,
                limit=1,
                before_id=page["next_before_id"],
            )
            assert last["current"] == records[latest] and last["searches"] == []
            assert (
                last["notes"] == [records[original]] and last["next_before_id"] is None
            )

    asyncio.run(exercise())
