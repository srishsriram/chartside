"""Postgres connection from DATABASE_URL (set in .env, never hard-coded)."""

from __future__ import annotations

import os

import psycopg
from pgvector.psycopg import register_vector


def connect() -> psycopg.Connection:
    url = os.environ.get("DATABASE_URL")
    if not url:
        raise RuntimeError("DATABASE_URL is not set. Run with `uv run --env-file .env ...`.")
    conn = psycopg.connect(url)
    register_vector(conn)
    return conn
