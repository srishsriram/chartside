"""Postgres connection for the MCP server.

Synthea wrote every timestamp in US Central time (-05:00/-06:00 offsets) and
Postgres stores them in UTC. The session uses the same zone, so a date taken
from a timestamp is the chart's local date: an evening visit at 20:35 -06:00
stays on its day instead of moving to the next one in UTC.
"""

import os
from typing import Any

import psycopg
from pgvector.psycopg import register_vector

CHART_TIME_ZONE = "America/Chicago"


def connect(database_url: str | None = None) -> psycopg.Connection[Any]:
    url = database_url or os.environ.get("DATABASE_URL")
    if not url:
        raise RuntimeError("DATABASE_URL is not set. Run with `uv run --env-file .env ...`.")
    conn: psycopg.Connection[Any] = psycopg.connect(url, autocommit=True)
    conn.execute("SELECT set_config('TimeZone', %s, false)", (CHART_TIME_ZONE,))
    register_vector(conn)
    return conn
