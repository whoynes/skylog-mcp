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


def note(conn, agent, text, request_id=None):
    if not 1 <= len(text.strip()) <= 4000:
        raise ValueError("Supply a note of 1–4000 characters.")
    return conn.execute(
        """
        INSERT INTO research_notes(agent, note, request_id) VALUES (%s,%s,%s) RETURNING id
    """,
        (agent, text.strip(), request_id),
    ).fetchone()[0]


def recent_notes(conn, limit, keyword=None):
    if keyword is not None and not 1 <= len(keyword.strip()) <= 100:
        raise ValueError("Use a note keyword of 1–100 characters.")
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            """SELECT * FROM research_notes
            WHERE strpos(lower(note), lower(%s)) > 0
            ORDER BY id DESC LIMIT %s""",
            ((keyword or "").strip(), limit),
        )
        return cur.fetchall()
