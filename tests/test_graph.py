"""The agent graph, replaying model replies recorded from MedGemma (tests/fixtures/llm/).

No model and no database: FakeLlm replays recorded replies, FakeTools replays the
tool results recorded with them, FakeDrafts records approval decisions.
"""

import asyncio
import json
from pathlib import Path
from typing import Any

from langgraph.checkpoint.memory import InMemorySaver
from langgraph.types import Command

from agent.graph import FINAL_ANSWER_NUDGE, MAX_TOOL_CALLS, NO_ANSWER, AgentState, build_graph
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
    def __init__(self, replies: list[LlmReply]) -> None:
        self.replies = list(replies)
        self.calls: list[tuple[list[Message], list[ToolSpec] | None]] = []

    async def complete(
        self, messages: list[Message], tools: list[ToolSpec] | None, on_token: OnToken
    ) -> LlmReply:
        self.calls.append((messages, tools))
        return self.replies.pop(0)


class FakeTools:
    def __init__(self, results: list[dict[str, Any]]) -> None:
        self.results = list(results)
        self.calls: list[tuple[str, dict[str, Any], str, str]] = []

    async def specs(self) -> list[dict[str, Any]]:
        return [{"type": "function", "function": {"name": "fhir_search", "parameters": {}}}]

    async def call(
        self, name: str, arguments: dict[str, Any], patient_id: str, request_id: str
    ) -> ToolResult:
        self.calls.append((name, arguments, patient_id, request_id))
        recorded = self.results.pop(0)
        assert recorded["name"] == name
        return ToolResult(
            text=recorded["text"],
            is_error=recorded["is_error"],
            ids=frozenset(recorded["ids"]),
            data=recorded["data"],
        )


class FakeDrafts:
    def __init__(self) -> None:
        self.decisions: list[tuple[str, str, str]] = []

    async def decide(self, draft_id: str, decision: str, physician: str) -> dict[str, Any] | None:
        self.decisions.append((draft_id, decision, physician))
        return {"id": draft_id}


def inputs(patient_id: str, question: str) -> AgentState:
    return {
        "patient_id": patient_id,
        "request_id": REQUEST_ID,
        "messages": [
            {"role": "system", "content": "test"},
            {"role": "user", "content": question},
        ],
    }


def run(fixture: dict[str, Any], replies: list[LlmReply] | None = None) -> dict[str, Any]:
    llm = FakeLlm(replies or [reply_from(r) for r in fixture["replies"]])
    tools = FakeTools(fixture["tool_results"])
    graph = build_graph(llm, tools, FakeDrafts())
    state = asyncio.run(graph.ainvoke(inputs(fixture["patient_id"], fixture["question"])))
    return {"state": state, "llm": llm, "tools": tools}


def test_one_tool_answer_is_cited_and_verified() -> None:
    fixture = load("bmi")
    result = run(fixture)
    state = result["state"]
    assert "28.84" in state["answer"]
    assert state["tool_calls_used"] == 1
    assert state["citations"]["verified"] is True
    assert state["citations"]["cited"] == ["3c65036d-d175-f867-c8f4-1e611fd9259a"]


def test_patient_and_request_ids_come_from_the_request_not_the_model() -> None:
    fixture = load("bmi")
    result = run(fixture)
    for _name, arguments, patient_id, request_id in result["tools"].calls:
        assert (patient_id, request_id) == (fixture["patient_id"], REQUEST_ID)
        assert "patient_id" not in arguments


def test_calculator_question_uses_calc_score_within_budget() -> None:
    state = run(load("egfr"))["state"]
    names = [entry["name"] for entry in state["tool_log"]]
    assert names == ["fhir_search", "fhir_search", "calc_score"]
    assert "100" in state["answer"]
    assert state["citations"]["verified"] is True


def test_invented_citation_is_marked_unverified() -> None:
    fixture = load("bmi")
    replies = [reply_from(r) for r in fixture["replies"]]
    fake_id = "00000000-0000-0000-0000-000000000000"
    replies[-1] = LlmReply(content=f"BMI is 28.84 [{fake_id}].")
    state = run(fixture, replies)["state"]
    assert state["citations"]["verified"] is False
    assert state["citations"]["invalid"] == [fake_id]


def two_lab_calls(prefix: str) -> LlmReply:
    arguments = json.dumps({"query": "labs", "name": "BMI"})
    return LlmReply(
        content="",
        tool_calls=[ToolCall(f"{prefix}{i}", "fhir_search", arguments) for i in range(2)],
    )


def budget_fixture() -> dict[str, Any]:
    bmi = load("bmi")
    recorded = bmi["tool_results"][0]
    return {**bmi, "tool_results": [recorded] * MAX_TOOL_CALLS}


def test_fourth_tool_call_is_refused_and_answer_runs_without_tools() -> None:
    final = LlmReply(content="BMI is 28.84 [3c65036d-d175-f867-c8f4-1e611fd9259a].")
    result = run(budget_fixture(), [two_lab_calls("a"), two_lab_calls("b"), final])
    state = result["state"]
    assert state["tool_calls_used"] == MAX_TOOL_CALLS
    assert len(result["tools"].calls) == MAX_TOOL_CALLS
    assert [e.get("refused", False) for e in state["tool_log"]] == [False, False, False, True]
    last_messages, last_tools = result["llm"].calls[-1]
    assert last_tools is None
    assert last_messages[-1] == {"role": "user", "content": FINAL_ANSWER_NUDGE}
    assert state["citations"]["verified"] is True


def test_tool_call_markup_in_the_final_answer_is_removed() -> None:
    markup = LlmReply(content='<|tool_call>call:calc_score{calculator:<|"|>bmi<|"|>}<tool_call|>')
    state = run(budget_fixture(), [two_lab_calls("a"), two_lab_calls("b"), markup])["state"]
    assert state["answer"] == NO_ANSWER


def test_draft_waits_for_physician_approval_before_committing() -> None:
    fixture = load("draft")
    drafts = FakeDrafts()
    graph = build_graph(
        FakeLlm([reply_from(r) for r in fixture["replies"]]),
        FakeTools(fixture["tool_results"]),
        drafts,
        InMemorySaver(),
    )
    config: Any = {"configurable": {"thread_id": REQUEST_ID}}
    draft_id = next(r["data"]["id"] for r in fixture["tool_results"] if r["name"] == "draft_note")

    paused = asyncio.run(graph.ainvoke(inputs(fixture["patient_id"], fixture["question"]), config))
    assert paused["__interrupt__"][0].value == {"draft_id": draft_id}
    assert drafts.decisions == []

    resume = Command(resume={"decision": "approve", "physician": "dr-test"})
    done = asyncio.run(graph.ainvoke(resume, config))
    assert drafts.decisions == [(draft_id, "approve", "dr-test")]
    assert done["decision"] == "approve"
