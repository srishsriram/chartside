"""Fixed, parameterized queries over the FHIR tables.

The model chooses a query and fills its parameters; it never writes SQL.
Every query is filtered by patient_id in SQL. Every row carries the FHIR
resource id, which is what an answer cites.
"""

import re
from datetime import date
from typing import Any, Literal, LiteralString

import psycopg
from psycopg.rows import dict_row

FhirQuery = Literal["labs", "active_medications", "problem_list", "encounters", "demographics"]
MAX_ROWS = 20
# Problem and medication lists come back whole: a truncated list reads as complete,
# so a missing item looks like a "no". The largest synthetic chart has 34 active
# conditions; the cap only guards against runaway rows.
LIST_ROWS = 200

# Common names and abbreviations for the LOINC codes in the synthetic charts.
# Anything else falls back to a substring match on the observation display.
LAB_ALIASES: dict[str, tuple[str, ...]] = {
    "hba1c": ("4548-4",),
    "a1c": ("4548-4",),
    "hemoglobin a1c": ("4548-4",),
    "creatinine": ("2160-0", "38483-4"),
    "egfr": ("33914-3",),
    "gfr": ("33914-3",),
    "ldl": ("18262-6",),
    "ldl cholesterol": ("18262-6",),
    "bmi": ("39156-5",),
    "body mass index": ("39156-5",),
    "blood pressure": ("8480-6", "8462-4"),
    "bp": ("8480-6", "8462-4"),
    "systolic blood pressure": ("8480-6",),
    "diastolic blood pressure": ("8462-4",),
    "weight": ("29463-7",),
    "body weight": ("29463-7",),
    "height": ("8302-2",),
    "body height": ("8302-2",),
    "potassium": ("2823-3", "6298-4"),
}

# `limit` counts observations, not rows: a blood pressure is one observation stored
# as two component rows (systolic, diastolic) that share its id.
LABS_SQL: LiteralString = """
WITH matched AS (
    SELECT id, component_idx, code, display, value_num, value_text, unit, effective_at
    FROM observations
    WHERE patient_id = %(patient_id)s
      AND (code = ANY(%(codes)s) OR display ILIKE %(pattern)s)
      AND (%(since)s::date IS NULL OR effective_at >= %(since)s::date)
      AND (%(until)s::date IS NULL OR effective_at < %(until)s::date + 1)
), latest AS (
    SELECT id FROM matched GROUP BY id ORDER BY max(effective_at) DESC, id LIMIT %(limit)s
)
SELECT m.id, m.code, m.display, m.value_num AS value, m.value_text, m.unit,
       to_char(m.effective_at, 'YYYY-MM-DD') AS date
FROM matched m JOIN latest USING (id)
ORDER BY m.effective_at DESC, m.id, m.component_idx
"""

ACTIVE_MEDICATIONS_SQL: LiteralString = """
SELECT id, display, to_char(authored_at, 'YYYY-MM-DD') AS prescribed_on
FROM medication_requests
WHERE patient_id = %(patient_id)s AND status = 'active'
ORDER BY authored_at DESC, id
LIMIT %(limit)s
"""

PROBLEM_LIST_SQL: LiteralString = """
SELECT id, display, to_char(onset_at, 'YYYY-MM-DD') AS onset
FROM conditions
WHERE patient_id = %(patient_id)s AND clinical_status = 'active'
ORDER BY onset_at DESC, id
LIMIT %(limit)s
"""

ENCOUNTERS_SQL: LiteralString = """
SELECT id, to_char(start_at, 'YYYY-MM-DD') AS date, class_code, type_display, reason_display
FROM encounters
WHERE patient_id = %(patient_id)s
ORDER BY start_at DESC, id
LIMIT %(limit)s
"""

# age_years is computed here so the model never subtracts dates (it got ages wrong
# by one to two years in hand checks). current_date is the session's local date.
DEMOGRAPHICS_SQL: LiteralString = """
SELECT id, to_char(birth_date, 'YYYY-MM-DD') AS birth_date, gender,
       date_part('year', age(coalesce(deceased_at::date, current_date), birth_date))::int
           AS age_years,
       to_char(deceased_at, 'YYYY-MM-DD') AS deceased_on
FROM patients
WHERE id = %(patient_id)s
"""


def like_pattern(text: str) -> str:
    escaped = text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped}%"


LOINC_SHAPE = re.compile(r"^\d{1,7}-\d$")


def lab_filter(name: str | None, code: str | None) -> tuple[list[str], str | None]:
    """LOINC codes and an optional display pattern for a lab query.

    A `code` that is not shaped like a LOINC code (e.g. "BMI") is treated as a name:
    models put test names in the code field.
    """
    if code and LOINC_SHAPE.match(code.strip()):
        return [code.strip()], None
    name = name or code
    if not name:
        raise ValueError("labs needs a test name or a LOINC code")
    aliased = LAB_ALIASES.get(name.strip().lower())
    if aliased:
        return list(aliased), None
    return [], like_pattern(name.strip())


def fetch(
    conn: psycopg.Connection[Any], sql: LiteralString, params: dict[str, Any]
) -> list[dict[str, Any]]:
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(sql, params)
        return cur.fetchall()


def clamp_limit(limit: int | None, default: int) -> int:
    return max(1, min(limit or default, MAX_ROWS))


def run_fhir_query(
    conn: psycopg.Connection[Any],
    patient_id: str,
    query: FhirQuery,
    name: str | None = None,
    code: str | None = None,
    since: date | None = None,
    until: date | None = None,
    limit: int | None = None,
) -> list[dict[str, Any]]:
    """Run one of the fixed queries for one patient."""
    base: dict[str, Any] = {"patient_id": patient_id}
    if query == "labs":
        codes, pattern = lab_filter(name, code)
        params = {
            **base,
            "codes": codes,
            "pattern": pattern,
            "since": since,
            "until": until,
            "limit": clamp_limit(limit, 10),
        }
        return fetch(conn, LABS_SQL, params)
    if query == "active_medications":
        return fetch(conn, ACTIVE_MEDICATIONS_SQL, {**base, "limit": LIST_ROWS})
    if query == "problem_list":
        return fetch(conn, PROBLEM_LIST_SQL, {**base, "limit": LIST_ROWS})
    if query == "encounters":
        return fetch(conn, ENCOUNTERS_SQL, {**base, "limit": clamp_limit(limit, 5)})
    return fetch(conn, DEMOGRAPHICS_SQL, base)
