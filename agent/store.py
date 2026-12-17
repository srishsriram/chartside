"""Drafts and patients for the API, on sync psycopg in worker threads (see checkpoint.py).

Approving or rejecting a draft is a physician action: it is written to audit_log
with the physician as actor, in the same transaction as the status change.
"""

import asyncio
import json
from typing import Any

import psycopg
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

DRAFT_COLUMNS = (
    "id::text AS id, patient_id, thread_id, title, body, citations, status, "
    "created_at, decided_at, decided_by, approved_body, edited, "
    "(SELECT p.name FROM patients p WHERE p.id = drafts.patient_id) AS patient_name"
)
# On approval, approved_body is the physician's edit if there is one, else the draft.
DECIDE_SQL = (
    "UPDATE drafts SET status = %(status)s, decided_at = now(), decided_by = %(physician)s, "
    "approved_body = CASE WHEN %(status)s = 'approved' THEN coalesce(%(body)s, body) END, "
    "edited = CASE WHEN %(status)s = 'approved' THEN coalesce(%(body)s, body) <> body END "
    "WHERE id = %(id)s AND status = 'pending' RETURNING " + DRAFT_COLUMNS
)
AUDIT_SQL = "INSERT INTO audit_log (actor, tool, args, result_hash) VALUES (%s, %s, %s, %s)"
STATUS_BY_DECISION = {"approve": "approved", "reject": "rejected"}


class DraftStore:
    def __init__(self, database_url: str) -> None:
        self.database_url = database_url

    def connect(self) -> psycopg.Connection[Any]:
        return psycopg.connect(self.database_url)

    async def patient_exists(self, patient_id: str) -> bool:
        def run() -> bool:
            with self.connect() as conn:
                found = conn.execute("SELECT 1 FROM patients WHERE id = %s", (patient_id,))
                return found.fetchone() is not None

        return await asyncio.to_thread(run)

    async def get(self, draft_id: str) -> dict[str, Any] | None:
        def run() -> dict[str, Any] | None:
            with self.connect() as conn:
                sql = "SELECT " + DRAFT_COLUMNS + " FROM drafts WHERE id::text = %s"
                return conn.cursor(row_factory=dict_row).execute(sql, (draft_id,)).fetchone()

        return await asyncio.to_thread(run)

    async def list(self, status: str | None) -> list[dict[str, Any]]:
        def run() -> list[dict[str, Any]]:
            with self.connect() as conn:
                sql = (
                    "SELECT " + DRAFT_COLUMNS + " FROM drafts "
                    "WHERE %(status)s::text IS NULL OR status = %(status)s "
                    "ORDER BY created_at DESC LIMIT 100"
                )
                return conn.cursor(row_factory=dict_row).execute(sql, {"status": status}).fetchall()

        return await asyncio.to_thread(run)

    async def decide(
        self, draft_id: str, decision: str, physician: str, body: str | None = None
    ) -> dict[str, Any] | None:
        """Move a pending draft to approved or rejected; None if it was not pending.
        `body` is the physician's edited text, used only on approval."""
        status = STATUS_BY_DECISION[decision]
        params = {"status": status, "physician": physician, "id": draft_id, "body": body}

        def run() -> dict[str, Any] | None:
            with self.connect() as conn, conn.transaction():
                row = conn.cursor(row_factory=dict_row).execute(DECIDE_SQL, params).fetchone()
                if row is not None:
                    args: dict[str, Any] = {"draft_id": draft_id, "decision": decision}
                    if status == "approved":
                        args["edited"] = row["edited"]
                        args["chars_before_after"] = [len(row["body"]), len(row["approved_body"])]
                    digest = json.dumps({"status": status}, sort_keys=True)
                    conn.execute(
                        AUDIT_SQL,
                        (f"physician:{physician}", f"{decision}_draft", Jsonb(args), digest),
                    )
                return row

        return await asyncio.to_thread(run)
