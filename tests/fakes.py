"""Stand-ins for the model, the MCP tools and the drafts store, driven by recordings.

tests/fixtures/llm/*.json hold replies and tool results recorded from MedGemma 2
26B-A4B through the real graph. FakeLlm replays the replies (emitting the answer
text as tokens), FakeTools replays the tool results.
"""

import json
from pathlib import Path
from typing import Any

from agent.llm import LlmReply, Message, OnToken, ToolCall, ToolSpec
from agent.tools import ToolResult

FIXTURES = Path(__file__).parent / "fixtures" / "llm"
REQUEST_ID = "test-request"


def load(name: str) -> dict[str, Any]:
    return json.loads((FIXTURES / f"{name}.json").read_text(encoding="utf-8"))


def reply_from(raw: dict[str, Any]) -> LlmReply:
    return LlmReply(
        content=raw["content"],
        reasoning=raw.get("reasoning", ""),
        tool_calls=[ToolCall(c["id"], c["name"], c["arguments"]) for c in raw["tool_calls"]],
        timings=raw.get("timings", {}),
    )


class FakeLlm:
    model = "recorded"

    def __init__(self, replies: list[LlmReply]) -> None:
        self.replies = list(replies)
        self.calls: list[tuple[list[Message], list[ToolSpec] | None]] = []

    async def complete(
        self, messages: list[Message], tools: list[ToolSpec] | None, on_token: OnToken
    ) -> LlmReply:
        self.calls.append((messages, tools))
        reply = self.replies.pop(0)
        if reply.content:
            on_token(reply.content)
        return reply


class FakeTools:
    def __init__(self, results: list[dict[str, Any]], drafts: "FakeDrafts | None" = None) -> None:
        self.results = list(results)
        self.drafts = drafts
        self.calls: list[tuple[str, dict[str, Any], str, str]] = []

    async def specs(self) -> list[dict[str, Any]]:
        return [{"type": "function", "function": {"name": "fhir_search", "parameters": {}}}]

    async def call(
        self, name: str, arguments: dict[str, Any], patient_id: str, request_id: str
    ) -> ToolResult:
        self.calls.append((name, arguments, patient_id, request_id))
        recorded = self.results.pop(0)
        assert recorded["name"] == name
        if name == "draft_note" and self.drafts is not None:
            self.drafts.add(recorded["data"]["id"], patient_id, request_id)
        return ToolResult(
            text=recorded["text"],
            is_error=recorded["is_error"],
            ids=frozenset(recorded["ids"]),
            data=recorded["data"],
        )


class FakeDrafts:
    """Drafts store in memory: the agent's decider and the API's reader."""

    def __init__(self, patients: tuple[str, ...] = ()) -> None:
        self.patients = set(patients)
        self.rows: dict[str, dict[str, Any]] = {}
        self.decisions: list[tuple[str, str, str, str | None]] = []

    def add(self, draft_id: str, patient_id: str, thread_id: str) -> None:
        self.rows[draft_id] = {
            "id": draft_id,
            "patient_id": patient_id,
            "thread_id": thread_id,
            "status": "pending",
        }

    async def decide(
        self, draft_id: str, decision: str, physician: str, body: str | None = None
    ) -> dict[str, Any] | None:
        self.decisions.append((draft_id, decision, physician, body))
        row = self.rows.get(draft_id)
        if row is not None:
            row["status"] = {"approve": "approved", "reject": "rejected"}[decision]
            row["decided_by"] = physician
        return row or {"id": draft_id}

    async def patient_exists(self, patient_id: str) -> bool:
        return patient_id in self.patients

    async def get(self, draft_id: str) -> dict[str, Any] | None:
        return self.rows.get(draft_id)

    async def list(self, status: str | None) -> list[dict[str, Any]]:
        return [r for r in self.rows.values() if status is None or r["status"] == status]


class FakeChart:
    """The API's read-only chart views, from fixed data."""

    def __init__(
        self, patient_id: str = "", sources: dict[str, dict[str, Any]] | None = None
    ) -> None:
        self.patient_id = patient_id
        self.sources = sources or {}

    async def patients(self) -> list[dict[str, Any]]:
        return [{"id": self.patient_id, "gender": "female", "age_years": 61}]

    async def overview(self, patient_id: str) -> dict[str, Any] | None:
        if patient_id != self.patient_id:
            return None
        return {"patient": {"id": patient_id}, "problems": [], "medications": [], "encounters": []}

    async def source(self, patient_id: str, source_id: str) -> dict[str, Any] | None:
        return self.sources.get(source_id) if patient_id == self.patient_id else None
