"""API endpoints and the SSE stream, with recorded model replies and in-memory stores."""

import json
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from typing import Any

from fastapi import FastAPI
from fastapi.testclient import TestClient
from langgraph.checkpoint.memory import InMemorySaver

from agent.api import Services, create_app
from agent.graph import build_graph
from tests.fakes import FakeDrafts, FakeLlm, FakeTools, load, reply_from


def client_for(fixture_name: str) -> tuple[TestClient, FakeDrafts, dict[str, Any]]:
    fixture = load(fixture_name)
    drafts = FakeDrafts(patients=(fixture["patient_id"],))
    graph = build_graph(
        FakeLlm([reply_from(r) for r in fixture["replies"]]),
        FakeTools(fixture["tool_results"], drafts),
        drafts,
        InMemorySaver(),
    )

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncGenerator[None]:
        app.state.services = Services(graph, drafts)
        yield

    return TestClient(create_app(lifespan)), drafts, fixture


def events(body: str) -> list[tuple[str, dict[str, Any]]]:
    parsed: list[tuple[str, dict[str, Any]]] = []
    for block in body.strip().split("\n\n"):
        lines = dict(line.split(": ", 1) for line in block.splitlines())
        parsed.append((lines["event"], json.loads(lines["data"])))
    return parsed


def test_ask_streams_status_tokens_then_a_verified_final_answer() -> None:
    client, _, fixture = client_for("bmi")
    with client:
        response = client.post(
            f"/patients/{fixture['patient_id']}/ask", json={"question": fixture["question"]}
        )
    assert response.headers["content-type"].startswith("text/event-stream")
    stream = events(response.text)
    kinds = [kind for kind, _ in stream]
    assert kinds[0] == "status" and kinds[-1] == "final"
    assert "token" in kinds
    final = stream[-1][1]
    assert final["verified"] is True
    assert "28.84" in final["answer"]
    assert final["citations"] == ["3c65036d-d175-f867-c8f4-1e611fd9259a"]
    assert final["tool_calls_used"] == 1


def test_unknown_patient_is_404() -> None:
    client, _, _ = client_for("bmi")
    with client:
        assert client.post("/patients/nobody/ask", json={"question": "x"}).status_code == 404


def test_draft_is_pending_until_a_physician_approves_it() -> None:
    client, drafts, fixture = client_for("draft")
    with client:
        stream = events(
            client.post(
                f"/patients/{fixture['patient_id']}/ask", json={"question": fixture["question"]}
            ).text
        )
        kinds = [kind for kind, _ in stream]
        assert kinds[-2:] == ["final", "approval_required"]
        draft_id = stream[-1][1]["draft_id"]

        pending = client.get("/drafts").json()
        assert [d["id"] for d in pending] == [draft_id]
        assert drafts.decisions == []

        approved = client.post(f"/drafts/{draft_id}/approve", json={"physician": "dr-test"})
        assert approved.status_code == 200
        assert approved.json()["status"] == "approved"
        assert drafts.decisions == [(draft_id, "approve", "dr-test")]

        again = client.post(f"/drafts/{draft_id}/reject", json={"physician": "dr-test"})
        assert again.status_code == 409
