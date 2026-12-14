"""Draft notes. The tool can only create a pending draft; deciding is the API's job."""

from typing import Any

import psycopg
from psycopg.types.json import Jsonb

INSERT_DRAFT_SQL = """
INSERT INTO drafts (patient_id, thread_id, title, body, citations)
VALUES (%s, %s, %s, %s, %s)
RETURNING id::text, status
"""


def create_pending_draft(
    conn: psycopg.Connection[Any],
    patient_id: str,
    thread_id: str,
    title: str,
    body: str,
    citations: list[str],
) -> dict[str, Any]:
    row = conn.execute(
        INSERT_DRAFT_SQL, (patient_id, thread_id, title, body, Jsonb(citations))
    ).fetchone()
    if row is None:
        raise RuntimeError("draft insert returned no row")
    return {"id": row[0], "status": row[1]}
