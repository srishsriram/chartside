"""Read-only chart views for the UI: the patient list, a patient's overview, and the
source behind a citation. No model is involved.

Every query that touches patient data is filtered by patient_id in SQL. The overview
reuses the MCP server's fixed queries, so the UI and the agent read the same rows. The
patient's name is the one addition: it is for the screen, and no model tool returns it.
Notes are served de-identified (document_references.text_deid), never the raw text.
"""

import asyncio
import re
from typing import Any, LiteralString

import psycopg
from psycopg.rows import dict_row

from mcp_server.db import connect
from mcp_server.fhir_queries import run_fhir_query

TIMELINE_VISITS = 20

PATIENTS_SQL: LiteralString = """
SELECT p.id, p.name, p.gender,
       date_part('year', age(coalesce(p.deceased_at::date, current_date), p.birth_date))::int
           AS age_years,
       (SELECT count(*) FROM conditions c
         WHERE c.patient_id = p.id AND c.clinical_status = 'active')::int AS active_problems,
       (SELECT to_char(max(e.start_at), 'YYYY-MM-DD') FROM encounters e
         WHERE e.patient_id = p.id) AS last_visit
FROM patients p
ORDER BY last_visit DESC NULLS LAST, p.id
"""

NAME_SQL: LiteralString = "SELECT name FROM patients WHERE id = %(patient_id)s"

# One lookup per FHIR table, each scoped to the patient. Observations can have several
# rows per id (blood pressure components), so every lookup returns a list of rows.
FHIR_SOURCES: dict[str, LiteralString] = {
    "observation": """
        SELECT id, display, code, value_num, value_text, unit, category,
               to_char(effective_at, 'YYYY-MM-DD HH24:MI') AS effective
        FROM observations WHERE id = %(id)s AND patient_id = %(patient_id)s
        ORDER BY component_idx""",
    "condition": """
        SELECT id, display, code, clinical_status,
               to_char(onset_at, 'YYYY-MM-DD') AS onset, to_char(abated_at, 'YYYY-MM-DD') AS abated
        FROM conditions WHERE id = %(id)s AND patient_id = %(patient_id)s""",
    "medication": """
        SELECT id, display, code, status, to_char(authored_at, 'YYYY-MM-DD') AS prescribed_on
        FROM medication_requests WHERE id = %(id)s AND patient_id = %(patient_id)s""",
    "encounter": """
        SELECT id, type_display, class_code, reason_display,
               to_char(start_at, 'YYYY-MM-DD HH24:MI') AS start,
               to_char(end_at, 'YYYY-MM-DD HH24:MI') AS end
        FROM encounters WHERE id = %(id)s AND patient_id = %(patient_id)s""",
    "patient": """
        SELECT id, gender, to_char(birth_date, 'YYYY-MM-DD') AS birth_date
        FROM patients WHERE id = %(id)s AND id = %(patient_id)s""",
}

NOTE_CHUNK_SQL: LiteralString = """
SELECT c.id, c.text, c.metadata, d.id AS note_id, d.type_display,
       to_char(d.note_date, 'YYYY-MM-DD') AS note_date, d.text_deid AS note_text
FROM chunks c JOIN document_references d ON d.id = c.source_ref AND d.patient_id = c.patient_id
WHERE c.id = %(id)s AND c.source_type = 'note' AND c.patient_id = %(patient_id)s
"""

GUIDELINE_CHUNK_SQL: LiteralString = """
SELECT id, text, metadata FROM chunks WHERE id = %(id)s AND source_type = 'guideline'
"""

NOTE_CHUNK_ID = re.compile(r"^[0-9a-f-]{36}:\d+$")


class ChartReader:
    def __init__(self, database_url: str) -> None:
        self.database_url = database_url

    def connect(self) -> psycopg.Connection[Any]:
        return connect(self.database_url)

    async def patients(self) -> list[dict[str, Any]]:
        def run() -> list[dict[str, Any]]:
            with self.connect() as conn:
                return conn.cursor(row_factory=dict_row).execute(PATIENTS_SQL).fetchall()

        return await asyncio.to_thread(run)

    async def overview(self, patient_id: str) -> dict[str, Any] | None:
        def run() -> dict[str, Any] | None:
            with self.connect() as conn:
                demographics = run_fhir_query(conn, patient_id, "demographics")
                if not demographics:
                    return None
                params = {"patient_id": patient_id}
                name = conn.cursor(row_factory=dict_row).execute(NAME_SQL, params).fetchone()
                return {
                    "patient": {**demographics[0], **(name or {})},
                    "problems": run_fhir_query(conn, patient_id, "problem_list"),
                    "medications": run_fhir_query(conn, patient_id, "active_medications"),
                    "encounters": run_fhir_query(
                        conn, patient_id, "encounters", limit=TIMELINE_VISITS
                    ),
                }

        return await asyncio.to_thread(run)

    async def source(self, patient_id: str, source_id: str) -> dict[str, Any] | None:
        """What a citation points to, or None if it isn't this patient's (or a guideline)."""

        def run() -> dict[str, Any] | None:
            params = {"id": source_id, "patient_id": patient_id}
            with self.connect() as conn:
                cursor = conn.cursor(row_factory=dict_row)
                if source_id.startswith("guideline:"):
                    row = cursor.execute(GUIDELINE_CHUNK_SQL, params).fetchone()
                    return {"kind": "guideline", **row} if row else None
                if NOTE_CHUNK_ID.match(source_id):
                    row = cursor.execute(NOTE_CHUNK_SQL, params).fetchone()
                    return {"kind": "note", **row} if row else None
                for kind, sql in FHIR_SOURCES.items():
                    rows = cursor.execute(sql, params).fetchall()
                    if rows:
                        return {"kind": kind, "id": source_id, "rows": rows}
                return None

        return await asyncio.to_thread(run)
