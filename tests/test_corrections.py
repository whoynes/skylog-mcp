"""Exercise append-only note corrections in disposable PostgreSQL schemas."""

import os
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Barrier

import psycopg
import pytest
from psycopg import sql

from skylog import ledger


def test_corrections_inherit_request_and_preserve_original_record(conn):
    request = ledger.record_search(conn, agent="searcher", criteria={}, results=[])
    original = ledger.note(conn, "author", "Original annotation", request)
    (saved,) = ledger.recent_notes(conn, 10)

    correction = ledger.note(
        conn, "reviewer", "  Revised annotation  ", supersedes_id=original
    )
    current = ledger.note(
        conn, "author", "Final annotation", request, supersedes_id=correction
    )

    rows = ledger.recent_notes(conn, 10)
    assert [row["id"] for row in rows] == [current, correction, original]
    assert all(row["request_id"] == request for row in rows)
    assert rows[0]["supersedes_id"] == correction
    assert rows[0]["superseded_by"] is None
    assert rows[1]["supersedes_id"] == original
    assert rows[1]["superseded_by"] == current
    assert rows[1]["note"] == "Revised annotation"
    assert rows[2] == {**saved, "superseded_by": correction}
    assert ledger.note_history(conn, original) == {
        "current": rows[0],
        "notes": rows[1:],
        "next_before_id": None,
    }

    for note_id in (original, current):
        with pytest.raises(psycopg.errors.RaiseException, match="append-only"):
            conn.execute(
                "UPDATE research_notes SET note = 'Edited' WHERE id = %s", (note_id,)
            )
        with pytest.raises(psycopg.errors.RaiseException, match="append-only"):
            conn.execute("DELETE FROM research_notes WHERE id = %s", (note_id,))


def test_invalid_corrections_leave_the_chain_unchanged(conn):
    first_search = ledger.record_search(conn, agent="a", criteria={}, results=[])
    second_search = ledger.record_search(conn, agent="b", criteria={}, results=[])
    original = ledger.note(conn, "a", "Linked observation", first_search)
    unlinked = ledger.note(conn, "b", "General observation")
    current = ledger.note(conn, "b", "Corrected observation", supersedes_id=original)
    original_rows = ledger.recent_notes(conn, 10)

    for parent_id, request_id in (
        (original, None),  # stale parent
        (current, second_search),
        (unlinked, first_search),
        (current + 10, None),
        (0, None),
        (True, None),
    ):
        with pytest.raises(ValueError):
            ledger.note(conn, "b", "Rejected", request_id, supersedes_id=parent_id)
    assert ledger.recent_notes(conn, 10) == original_rows

    successor = ledger.note(conn, "b", "Unlinked correction", supersedes_id=unlinked)
    assert ledger.note_history(conn, unlinked)["current"]["id"] == successor
    assert ledger.note_history(conn, unlinked)["current"]["request_id"] is None


def test_concurrent_corrections_have_one_winner(conn):
    root = ledger.note(conn, "author", "Initial record")
    schema = conn.execute("SELECT current_schema()").fetchone()[0]
    start = Barrier(2, timeout=10)

    def correct(agent):
        with psycopg.connect(
            os.environ["SKYLOG_TEST_DATABASE_URL"], autocommit=True
        ) as db:
            db.execute(sql.SQL("SET search_path TO {}").format(sql.Identifier(schema)))
            db.execute("SET statement_timeout = '10s'")
            start.wait()
            try:
                return ledger.note(
                    db, agent, f"Correction by {agent}", supersedes_id=root
                )
            except ValueError:
                return None

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(correct, ["first", "second"]))

    assert results.count(None) == 1
    (winner,) = [note_id for note_id in results if note_id is not None]
    assert ledger.note_history(conn, root)["current"]["id"] == winner
    assert [row["id"] for row in ledger.recent_notes(conn, 10)] == [winner, root]


def test_note_history_pages_only_the_requested_chain(conn):
    initial = ledger.note(conn, "author", "First version")
    chain = [initial]
    with conn.transaction():
        for version in range(1, 121):
            chain.append(
                ledger.note(
                    conn, "author", f"Version {version}", supersedes_id=chain[-1]
                )
            )
            if version == 57:
                unrelated = ledger.note(conn, "author", "Unrelated note")

    before_id = chain[-1]
    seen = []
    while before_id is not None:
        page = ledger.note_history(conn, chain[25], limit=7, before_id=before_id)
        assert page["current"]["id"] == chain[-1]
        ids = [row["id"] for row in page["notes"]]
        assert 1 <= len(ids) <= 7
        assert all(note_id < before_id for note_id in ids)
        before_id = page["next_before_id"]
        if before_id is not None:
            assert before_id == ids[-1]
        seen.extend(ids)
    assert seen == chain[-2::-1]

    for note_id in (unrelated, chain[10]):
        page = ledger.note_history(conn, note_id)
        assert len(page["notes"]) == (0 if note_id == unrelated else 3)
    assert ledger.note_history(conn, initial, before_id=initial)["notes"] == []
    for unknown in (unrelated, chain[-1] + 10):
        with pytest.raises(ValueError):
            ledger.note_history(conn, initial, before_id=unknown)
    with pytest.raises(ValueError):
        ledger.note_history(conn, chain[-1] + 10)
    for limit in (0, 21):
        with pytest.raises(ValueError):
            ledger.note_history(conn, initial, limit=limit)


def test_recent_notes_keyword_matches_historical_versions_and_honors_limit(conn):
    original = ledger.note(conn, "author", "A 100%_review annotation")
    middle = ledger.note(conn, "author", "100%_REVIEW revision", supersedes_id=original)
    current = ledger.note(conn, "author", "Annotation closed", supersedes_id=middle)
    other = ledger.note(conn, "other", "A 100Xreview annotation")

    assert [row["id"] for row in ledger.recent_notes(conn, 3)] == [
        other,
        current,
        middle,
    ]
    matches = ledger.recent_notes(conn, 3, keyword=" 100%_review ")
    assert [row["id"] for row in matches] == [middle, original]
    assert [row["superseded_by"] for row in matches] == [current, middle]
    assert ledger.recent_notes(conn, 1, keyword="100%_review") == matches[:1]


def test_database_rejects_forks_forward_edges_self_links_and_missing_parents(conn):
    root = ledger.note(conn, "author", "Initial record")
    head = ledger.note(conn, "author", "Updated record", supersedes_id=root)
    insert = "INSERT INTO research_notes(id, agent, note, supersedes_id) VALUES (%s, 'x', 'x', %s)"
    later = head + 10
    conn.execute(insert, (later, None))

    with pytest.raises(psycopg.errors.UniqueViolation):
        conn.execute(insert, (head + 1, root))
    with pytest.raises(psycopg.errors.CheckViolation):
        conn.execute(insert, (later - 1, later))
    with pytest.raises(psycopg.errors.CheckViolation):
        conn.execute(insert, (head + 1, head + 1))
    with pytest.raises(psycopg.errors.ForeignKeyViolation):
        conn.execute(insert, (head + 2, head + 1))
    assert conn.execute("SELECT count(*) FROM research_notes").fetchone()[0] == 3


def test_correction_migration_is_repeatable_with_legacy_and_corrected_notes(conn):
    # A separate schema built from the original SQL exercises a real upgrade.
    schema = conn.execute("SELECT current_schema()").fetchone()[0]
    legacy_schema = sql.Identifier(f"{schema}_legacy")
    with conn.transaction(force_rollback=True):
        conn.execute(sql.SQL("CREATE SCHEMA {}").format(legacy_schema))
        conn.execute(sql.SQL("SET LOCAL search_path TO {}").format(legacy_schema))
        migrations = Path(ledger.__file__).with_name("migrations")
        for name in ("001_init.sql", "002_retrieval.sql", "003_research.sql"):
            conn.execute((migrations / name).read_text(encoding="utf-8"))
        request = ledger.record_search(conn, agent="searcher", criteria={}, results=[])
        original = conn.execute(
            "INSERT INTO research_notes(agent, note, request_id) VALUES (%s, %s, %s) RETURNING *",
            ("legacy author", "Legacy observation", request),
        ).fetchone()

        ledger.migrate(conn)
        old_id = original[0]
        new_id = ledger.note(
            conn, "reviewer", "Corrected observation", supersedes_id=old_id
        )
        first_upgrade = ledger.recent_notes(conn, 10)
        ledger.migrate(conn)

        assert ledger.recent_notes(conn, 10) == first_upgrade
        assert first_upgrade[0]["id"] == new_id
        assert first_upgrade[0]["request_id"] == request
        assert (
            conn.execute(
                "SELECT id, agent, request_id, note, created_at FROM research_notes WHERE id = %s",
                (old_id,),
            ).fetchone()
            == original
        )


def test_older_cursor_stays_exclusive_when_another_agent_appends(conn):
    root = ledger.note(conn, "first", "Initial")
    issue = ledger.note(conn, "second", "First correction", supersedes_id=root)
    head = ledger.note(conn, "first", "Next correction", supersedes_id=issue)
    page = ledger.note_history(conn, root, limit=1)
    assert page["current"]["id"] == head and page["next_before_id"] == issue

    latest = ledger.note(conn, "second", "Further evidence", supersedes_id=head)
    older = ledger.note_history(conn, root, limit=1, before_id=page["next_before_id"])
    assert older["current"]["id"] == latest
    assert [row["id"] for row in older["notes"]] == [root]
    assert older["next_before_id"] is None
    refreshed = ledger.note_history(conn, root)
    assert [row["id"] for row in refreshed["notes"]] == [head, issue, root]


def test_rolled_back_correction_leaves_the_parent_available(conn):
    root = ledger.note(conn, "first", "Initial")
    with conn.transaction(force_rollback=True):
        ledger.note(conn, "second", "Aborted", supersedes_id=root)
    assert ledger.note_history(conn, root)["current"]["id"] == root
    committed = ledger.note(conn, "third", "Committed", supersedes_id=root)
    assert ledger.note_history(conn, root)["current"]["id"] == committed
