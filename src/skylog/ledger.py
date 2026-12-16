"""One transaction per successful search, including zero matches."""

from pathlib import Path

from psycopg.rows import dict_row
from psycopg.types.json import Jsonb


def migrate(conn):
    folder = Path(__file__).with_name("migrations")
    with conn.transaction():
        for migration in sorted(folder.glob("*.sql")):
            conn.execute(migration.read_text(encoding="utf-8"))


def record_search(conn, *, agent: str, criteria: dict, results: list[dict]) -> int:
    with conn.transaction():
        request_id = conn.execute(
            "INSERT INTO requests (agent, criteria) VALUES (%s, %s) RETURNING id",
            (agent, Jsonb(criteria)),
        ).fetchone()[0]
        seen = set()
        for row in results:
            key = row["fileSetName"]
            if key in seen:
                continue
            seen.add(key)
            conn.execute(
                "INSERT INTO observations (observation_id) VALUES (%s) ON CONFLICT DO NOTHING",
                (key,),
            )
            # Preserve the metadata as returned at the time of this request.
            conn.execute(
                "INSERT INTO events (request_id, observation_id, metadata) VALUES (%s,%s,%s)",
                (request_id, key, Jsonb(row)),
            )
        if not results:
            conn.execute("INSERT INTO events (request_id) VALUES (%s)", (request_id,))
    return request_id


def history(conn, *, limit: int = 20) -> list[dict]:
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            """
            SELECT r.*, COALESCE((
                SELECT jsonb_agg(metadata ORDER BY id) FROM events
                WHERE request_id = r.id AND metadata IS NOT NULL
            ), '[]'::jsonb) AS results
            FROM requests r ORDER BY r.created_at DESC, r.id DESC LIMIT %s
        """,
            (limit,),
        )
        records = cur.fetchall()
    for item in records:
        item["created_at"] = item["created_at"].isoformat()
    return records


def latest(conn, limit=10000, *, detector_only=False):
    """Latest metadata per file set. Reject incomplete analytics rather than silently sampling."""
    rows = conn.execute(
        """
        SELECT DISTINCT ON (observation_id) metadata
        FROM events WHERE observation_id IS NOT NULL
          AND (NOT %s OR metadata->>'dataset_category' IS DISTINCT FROM 'skycell')
        ORDER BY observation_id, id DESC LIMIT %s
    """,
        (detector_only, limit + 1),
    ).fetchall()
    if len(rows) > limit:
        raise ValueError("Collection exceeds the local report limit.")
    return [row[0] for row in rows]


class NoteInputError(ValueError):
    """Controlled guidance safe to return to a local MCP client."""


def _check_id(value):
    if type(value) is not int or not 1 <= value < 2**63:
        raise NoteInputError("Use a positive ledger ID in the signed bigint range.")


def note(conn, agent, text, request_id=None, *, supersedes_id=None):
    if not 1 <= len(text.strip()) <= 4000:
        raise NoteInputError("Supply a note of 1–4000 characters.")
    if request_id is not None:
        _check_id(request_id)
    if supersedes_id is None:
        return conn.execute(
            """INSERT INTO research_notes(agent, note, request_id)
               VALUES (%s,%s,%s) RETURNING id""",
            (agent, text.strip(), request_id),
        ).fetchone()[0]

    _check_id(supersedes_id)
    # The unique index arbitrates concurrent writers, including those that
    # started before a conflicting correction committed. Never retarget a write.
    row = conn.execute(
        """INSERT INTO research_notes(agent, note, request_id, supersedes_id)
           SELECT %s, %s, request_id, id FROM research_notes
           WHERE id = %s AND (%s::bigint IS NULL OR request_id = %s)
           ON CONFLICT (supersedes_id) DO NOTHING RETURNING id""",
        (agent, text.strip(), supersedes_id, request_id, request_id),
    ).fetchone()
    if not row:
        raise NoteInputError(
            "Unknown or superseded note, or conflicting search ID. "
            "Use read_ledger(note_id=...) to review the current note before correcting it."
        )
    return row[0]


def recent_notes(conn, limit, keyword=None):
    if keyword is not None and not 1 <= len(keyword.strip()) <= 100:
        raise NoteInputError("Use a note keyword of 1–100 characters.")
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            """SELECT n.*, child.id AS superseded_by FROM research_notes n
            LEFT JOIN research_notes child ON child.supersedes_id = n.id
            WHERE strpos(lower(n.note), lower(%s)) > 0
            ORDER BY n.id DESC LIMIT %s""",
            ((keyword or "").strip(), limit),
        )
        return cur.fetchall()


def note_history(conn, note_id, limit=3, before_id=None):
    """Resolve a chain from any member, in one database snapshot.

    Follow unique child links to the current note, then walk back through
    parents. Only IDs participate in recursion. A strictly decreasing parent
    ID prevents cycles. Return at most one extra history row to detect more.
    """
    _check_id(note_id)
    if before_id is not None:
        _check_id(before_id)
    if type(limit) is not int or not 1 <= limit <= 20:
        raise NoteInputError("Choose a note history limit of 1–20.")
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            """
            WITH RECURSIVE newer(id) AS (
                SELECT id FROM research_notes WHERE id = %(id)s
                UNION ALL
                SELECT n.id FROM research_notes n JOIN newer p ON n.supersedes_id = p.id
            ), chain(id, parent, child, depth) AS (
                SELECT id, supersedes_id, NULL::bigint, 0 FROM research_notes
                WHERE id = (SELECT max(id) FROM newer)
                UNION ALL
                SELECT n.id, n.supersedes_id, c.id, c.depth + 1
                FROM research_notes n JOIN chain c ON n.id = c.parent
                WHERE %(before)s::bigint IS NOT NULL OR c.depth + 1 < %(fetch)s
            ), page AS (
                SELECT id, child FROM chain
                WHERE child IS NULL OR %(before)s::bigint IS NULL OR id < %(before)s
                ORDER BY id DESC LIMIT %(fetch)s
            )
            SELECT n.*, p.child AS superseded_by FROM page p
            JOIN research_notes n ON n.id = p.id
            WHERE %(before)s::bigint IS NULL OR EXISTS (
                SELECT 1 FROM chain WHERE id = %(before)s
            )
            ORDER BY n.id DESC
            """,
            {"id": note_id, "before": before_id, "fetch": limit + 2},
        )
        current = cur.fetchone()
        if current is None:
            raise NoteInputError(
                "Unknown note or cursor outside this correction history."
            )
        previous = cur.fetchall()
    return {
        "current": current,
        "notes": previous[:limit],
        "next_before_id": previous[limit - 1]["id"] if len(previous) > limit else None,
    }
