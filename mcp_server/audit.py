"""Every tool call is written to audit_log: who, what, when, arguments, result hash.

Failed calls are logged too, with the hash of the error message. Bad inputs
(ValueError, including pydantic validation errors) are re-raised as ToolError so
the model reads the reason and can correct its call; anything else is a crash and
the client sees only a generic message.
"""

import hashlib
import json
from collections.abc import Callable
from typing import Any

import psycopg
from mcp.server.mcpserver.exceptions import ToolError
from psycopg.types.json import Jsonb

INSERT_SQL = "INSERT INTO audit_log (actor, tool, args, result_hash) VALUES (%s, %s, %s, %s)"


def result_hash(result: object) -> str:
    payload = json.dumps(result, sort_keys=True, default=str).encode()
    return hashlib.sha256(payload).hexdigest()


def write_audit(
    conn: psycopg.Connection[Any], actor: str, tool: str, args: dict[str, Any], result: object
) -> None:
    conn.execute(
        INSERT_SQL,
        (actor, tool, Jsonb(args, dumps=lambda o: json.dumps(o, default=str)), result_hash(result)),
    )


def audited[T](
    conn: psycopg.Connection[Any],
    actor: str,
    tool: str,
    args: dict[str, Any],
    call: Callable[[], T],
) -> T:
    """Run a tool call and record it, whether it succeeds or fails."""
    try:
        result = call()
    except Exception as exc:
        write_audit(conn, actor, tool, args, {"error": f"{type(exc).__name__}: {exc}"})
        if isinstance(exc, ValueError):
            raise ToolError(str(exc)) from exc
        raise
    write_audit(conn, actor, tool, args, result)
    return result
