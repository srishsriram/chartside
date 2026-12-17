"""Stand-ins for the model, the MCP tools and the drafts store, driven by recordings.

tests/fixtures/llm/*.json hold replies and tool results recorded from MedGemma 2
26B-A4B through the real graph, replayed with agent/replay.py.
"""

import json
from pathlib import Path
from typing import Any

from agent.replay import ReplayLlm, ReplayTools, reply_from_json
from agent.tools import ToolResult

FIXTURES = Path(__file__).parent / "fixtures" / "llm"
REQUEST_ID = "test-request"

FakeLlm = ReplayLlm
reply_from = reply_from_json


def load(name: str) -> dict[str, Any]:
    return json.loads((FIXTURES / f"{name}.json").read_text(encoding="utf-8"))


class FakeTools(ReplayTools):
    """Replayed tool results; a replayed draft_note also lands in the fake drafts store."""

    def __init__(self, results: list[dict[str, Any]], drafts: "FakeDrafts | None" = None) -> None:
        super().__init__(results)
        self.drafts = drafts

    async def call(
        self, name: str, arguments: dict[str, Any], patient_id: str, request_id: str
    ) -> ToolResult:
        result = await super().call(name, arguments, patient_id, request_id)
        if name == "draft_note" and self.drafts is not None and result.data:
            self.drafts.add(result.data["id"], patient_id, request_id)
        return result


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


class FakeModels:
    """The model page's data, with the 26B loaded."""

    async def overview(self) -> dict[str, Any]:
        return {"models": [], "running": "quality", "running_name": "MedGemma 2 26B"}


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
