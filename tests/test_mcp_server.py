"""MCP server pieces that need no database: lab lookup, escaping, auditing."""

import re
from pathlib import Path
from typing import Any

import pytest
from mcp.server.mcpserver.exceptions import ToolError

from mcp_server.audit import audited, result_hash
from mcp_server.fhir_queries import DEMOGRAPHICS_SQL, lab_filter, like_pattern


def test_lab_alias_maps_to_loinc_codes() -> None:
    assert lab_filter("HbA1c", None) == (["4548-4"], None)
    assert lab_filter(" Blood Pressure ", None) == (["8480-6", "8462-4"], None)


def test_lab_code_wins_over_name() -> None:
    assert lab_filter("anything", "2160-0") == (["2160-0"], None)


def test_name_in_code_field_is_treated_as_a_name() -> None:
    assert lab_filter(None, "BMI") == (["39156-5"], None)


def test_unknown_lab_name_falls_back_to_display_match() -> None:
    assert lab_filter("troponin", None) == ([], "%troponin%")


def test_lab_query_needs_name_or_code() -> None:
    with pytest.raises(ValueError, match="name or a LOINC code"):
        lab_filter(None, None)


def test_like_pattern_escapes_wildcards() -> None:
    assert like_pattern("50%_x\\") == "%50\\%\\_x\\\\%"


class RecordingConn:
    """Stands in for a psycopg connection; records audit inserts."""

    def __init__(self) -> None:
        self.rows: list[tuple[Any, ...]] = []

    def execute(self, _sql: str, params: tuple[Any, ...]) -> None:
        self.rows.append(params)


def test_successful_call_is_audited_with_result_hash() -> None:
    conn = RecordingConn()
    result = audited(conn, "agent", "calc_score", {"x": 1}, lambda: {"value": 3})  # type: ignore[arg-type]
    assert result == {"value": 3}
    actor, tool, _args, digest = conn.rows[0]
    assert (actor, tool, digest) == ("agent", "calc_score", result_hash({"value": 3}))


def test_bad_input_is_audited_and_reported_to_the_model() -> None:
    conn = RecordingConn()

    def bad() -> dict[str, Any]:
        raise ValueError("weight_kg must be positive")

    with pytest.raises(ToolError, match="weight_kg must be positive"):
        audited(conn, "agent", "calc_score", {}, bad)  # type: ignore[arg-type]
    assert len(conn.rows) == 1


def test_crash_is_audited_and_not_reworded() -> None:
    conn = RecordingConn()

    def crash() -> dict[str, Any]:
        raise RuntimeError("connection lost")

    with pytest.raises(RuntimeError):
        audited(conn, "agent", "fhir_search", {}, crash)  # type: ignore[arg-type]
    assert len(conn.rows) == 1


def test_no_model_tool_can_read_the_patient_name() -> None:
    root = Path(__file__).parents[1]
    sources = [
        p.read_text("utf-8") for d in ("mcp_server", "retrieval") for p in (root / d).rglob("*.py")
    ]
    assert sum(text.count("FROM patients") for text in sources) == 1
    selected = DEMOGRAPHICS_SQL.split("FROM patients")[0]
    assert not re.search(r"\bname\b|\*", selected)
