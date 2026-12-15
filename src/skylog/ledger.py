"""One transaction per successful search, including zero matches."""

from pathlib import Path

from psycopg.rows import dict_row
from psycopg.types.json import Jsonb


def migrate(conn):
    migration = Path(__file__).with_name("migrations") / "001_init.sql"
    with conn.transaction():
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
