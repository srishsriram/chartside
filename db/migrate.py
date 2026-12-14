"""Apply numbered SQL migrations that have not run yet.

    uv run --env-file .env python -m db.migrate               # apply pending files
    uv run --env-file .env python -m db.migrate --baseline 003

Applied files are recorded in `schema_migrations`. Each file runs in its own
transaction. `--baseline N` records files up to N as applied without running
them, for a database whose schema was created before this runner existed.
"""

from __future__ import annotations

import argparse
import os
from pathlib import Path

import psycopg

MIGRATIONS_DIR = Path(__file__).parent / "migrations"

CREATE_TRACKING_SQL = """
CREATE TABLE IF NOT EXISTS schema_migrations (
    version    text PRIMARY KEY,
    applied_at timestamptz NOT NULL DEFAULT now()
)
"""


def migration_files() -> list[Path]:
    return sorted(MIGRATIONS_DIR.glob("[0-9][0-9][0-9]_*.sql"))


def version_of(path: Path) -> str:
    return path.name.split("_", 1)[0]


def applied_versions(conn: psycopg.Connection) -> set[str]:
    rows = conn.execute("SELECT version FROM schema_migrations").fetchall()
    return {row[0] for row in rows}


def record(conn: psycopg.Connection, version: str) -> None:
    conn.execute("INSERT INTO schema_migrations (version) VALUES (%s)", (version,))


def baseline(conn: psycopg.Connection, upto: str) -> list[str]:
    done = applied_versions(conn)
    marked = []
    for path in migration_files():
        version = version_of(path)
        if version <= upto and version not in done:
            with conn.transaction():
                record(conn, version)
            marked.append(path.name)
    return marked


def apply_pending(conn: psycopg.Connection) -> list[str]:
    done = applied_versions(conn)
    applied = []
    for path in migration_files():
        version = version_of(path)
        if version in done:
            continue
        with conn.transaction():
            conn.execute(path.read_bytes())  # bytes: a file is not a LiteralString
            record(conn, version)
        applied.append(path.name)
    return applied


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--baseline", metavar="VERSION", help="mark files up to VERSION applied")
    args = parser.parse_args()

    url = os.environ.get("DATABASE_URL")
    if not url:
        raise SystemExit("DATABASE_URL is not set. Run with `uv run --env-file .env ...`.")
    with psycopg.connect(url, autocommit=True) as conn:
        conn.execute(CREATE_TRACKING_SQL)
        if args.baseline:
            for name in baseline(conn, args.baseline):
                print(f"baselined {name}")
        for name in apply_pending(conn):
            print(f"applied   {name}")
        print("versions:", ", ".join(sorted(applied_versions(conn))))


if __name__ == "__main__":
    main()
