"""MCP tool server for the chart assistant.

patient_id and request_id are parameters of every tool, but the agent hides
them from the model and fills them in from the request, so patient scoping
never depends on the prompt. Every call goes through `audited`.
"""

from datetime import date
from functools import cache
from typing import Annotated, Any, Literal

import psycopg
from mcp.server.mcpserver import MCPServer
from pydantic import Field

from mcp_server.audit import audited
from mcp_server.calculators import CALCULATORS, calculate, input_fields
from mcp_server.db import connect
from mcp_server.drafts import create_pending_draft
from mcp_server.fhir_queries import FhirQuery, run_fhir_query
from retrieval.search import guideline_search as search_guidelines
from retrieval.search import hybrid_search

ACTOR = "agent"
CHART_SEARCH_K = 5
GUIDELINE_SEARCH_K = 5

CalculatorName = Literal["egfr_ckd_epi_2021", "cha2ds2_vasc", "has_bled", "bmi"]
assert set(CalculatorName.__args__) == set(CALCULATORS)

server = MCPServer(
    "chartside",
    instructions="Tools over one synthetic patient's chart. Cite the ids they return.",
)


@cache
def db() -> psycopg.Connection[Any]:
    return connect()


@server.tool(
    description=(
        "Structured chart data. query is one of: labs (needs name, e.g. 'HbA1c', "
        "'creatinine', 'blood pressure', or a LOINC code; optional since/until dates "
        "YYYY-MM-DD; newest first), active_medications, problem_list (active "
        "conditions), encounters (most recent visits), demographics (birth date, sex, "
        "age_years today: use it for any age, never compute an age yourself). "
        "Each row has an id to cite."
    )
)
def fhir_search(
    patient_id: str,
    request_id: str,
    query: FhirQuery,
    name: Annotated[
        str | None, Field(description="labs: test name, e.g. 'HbA1c', 'BMI', 'creatinine'")
    ] = None,
    code: Annotated[str | None, Field(description="labs: LOINC code, e.g. '4548-4'")] = None,
    since: Annotated[date | None, Field(description="labs: earliest date, YYYY-MM-DD")] = None,
    until: Annotated[date | None, Field(description="labs: latest date, YYYY-MM-DD")] = None,
    limit: Annotated[int | None, Field(description="rows to return, newest first")] = None,
) -> dict[str, Any]:
    args = {
        "patient_id": patient_id,
        "request_id": request_id,
        "query": query,
        "name": name,
        "code": code,
        "since": since,
        "until": until,
        "limit": limit,
    }
    return audited(
        db(),
        ACTOR,
        "fhir_search",
        args,
        lambda: {"rows": run_fhir_query(db(), patient_id, query, name, code, since, until, limit)},
    )


@server.tool(
    description=(
        "Search this patient's clinical notes in plain words. Returns the top note "
        "chunks, each starting with [date | section], with an id to cite."
    )
)
def chart_search(patient_id: str, request_id: str, query: str) -> dict[str, Any]:
    args = {"patient_id": patient_id, "request_id": request_id, "query": query}

    def run() -> dict[str, Any]:
        hits = hybrid_search(db(), patient_id, query, k=CHART_SEARCH_K)
        return {"chunks": [{"id": hit.id, "text": hit.text} for hit in hits]}

    return audited(db(), ACTOR, "chart_search", args, run)


@server.tool(
    description=(
        "Search public US guidelines (USPSTF recommendations, CDC adult immunization "
        "schedule, CDC 2022 opioid prescribing guideline). Not patient data. Returns "
        "chunks starting with [guideline | section], each with an id to cite."
    )
)
def guideline_search(patient_id: str, request_id: str, query: str) -> dict[str, Any]:
    args = {"patient_id": patient_id, "request_id": request_id, "query": query}

    def run() -> dict[str, Any]:
        hits = search_guidelines(db(), query, k=GUIDELINE_SEARCH_K)
        return {
            "chunks": [
                {"id": hit.id, "text": hit.text, "source_url": hit.metadata.get("source_url")}
                for hit in hits
            ]
        }

    return audited(db(), ACTOR, "guideline_search", args, run)


def calc_description() -> str:
    fields = "; ".join(f"{name}: {', '.join(names)}" for name, names in input_fields().items())
    return (
        "Deterministic clinical calculator. Use it for every score or derived number; "
        "never do the arithmetic yourself. Pass inputs copied from the chart or the "
        f"question. Inputs per calculator - {fields}. Dates are YYYY-MM-DD, sex is "
        "female or male, weights in kg, heights in cm, creatinine in mg/dL."
    )


@server.tool(description=calc_description())
def calc_score(
    patient_id: str,
    request_id: str,
    calculator: CalculatorName,
    inputs: Annotated[
        dict[str, Any],
        Field(
            description=(
                "The calculator's input fields directly, e.g. for egfr_ckd_epi_2021: "
                '{"creatinine_mg_dl": 1.1, "sex": "female", "birth_date": "1950-03-02", '
                '"measured_on": "2026-01-10"}'
            )
        ),
    ],
) -> dict[str, Any]:
    args = {
        "patient_id": patient_id,
        "request_id": request_id,
        "calculator": calculator,
        "inputs": inputs,
    }
    return audited(db(), ACTOR, "calc_score", args, lambda: calculate(calculator, inputs))


@server.tool(
    description=(
        "Create a draft note for physician review. It is saved as pending and is not "
        "part of the chart until a physician approves it. citations: ids the note relies on."
    )
)
def draft_note(
    patient_id: str, request_id: str, title: str, body: str, citations: list[str]
) -> dict[str, Any]:
    args = {
        "patient_id": patient_id,
        "request_id": request_id,
        "title": title,
        "body": body,
        "citations": citations,
    }
    return audited(
        db(),
        ACTOR,
        "draft_note",
        args,
        lambda: create_pending_draft(db(), patient_id, request_id, title, body, citations),
    )
