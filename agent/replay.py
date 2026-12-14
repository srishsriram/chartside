"""Recorded model replies and tool results, played back through the real graph.

Used by the tests (tests/fixtures/llm/*.json) and by the eval smoke suite
(evals/smoke/cassettes.jsonl), so CI exercises the graph, the citation check and
the scoring without a model, a GPU or a database. A cassette is:

    {"replies": [<LlmReply as JSON>, ...], "tool_results": [<ToolResult as JSON>, ...]}

Replay is strict: asking for more calls than were recorded, or a different tool,
raises ReplayMismatch, because the graph no longer does what it did when recorded.
"""

from dataclasses import asdict
from typing import Any

from agent.llm import LlmReply, Message, OnToken, ToolCall, ToolSpec
from agent.tools import ToolResult


class ReplayMismatch(AssertionError):
    pass


def reply_to_json(reply: LlmReply) -> dict[str, Any]:
    return asdict(reply)


def reply_from_json(raw: dict[str, Any]) -> LlmReply:
    return LlmReply(
        content=raw["content"],
        reasoning=raw.get("reasoning", ""),
        tool_calls=[ToolCall(c["id"], c["name"], c["arguments"]) for c in raw["tool_calls"]],
        timings=raw.get("timings", {}),
    )


def result_to_json(name: str, arguments: dict[str, Any], result: ToolResult) -> dict[str, Any]:
    return {
        "name": name,
        "arguments": arguments,
        "text": result.text,
        "is_error": result.is_error,
        "ids": sorted(result.ids),
        "data": result.data,
    }


def result_from_json(raw: dict[str, Any]) -> ToolResult:
    return ToolResult(
        text=raw["text"], is_error=raw["is_error"], ids=frozenset(raw["ids"]), data=raw["data"]
    )


class ReplayLlm:
    model = "recorded"

    def __init__(self, replies: list[LlmReply]) -> None:
        self.replies = list(replies)
        self.calls: list[tuple[list[Message], list[ToolSpec] | None]] = []

    async def complete(
        self, messages: list[Message], tools: list[ToolSpec] | None, on_token: OnToken
    ) -> LlmReply:
        self.calls.append((messages, tools))
        if not self.replies:
            raise ReplayMismatch(f"LLM call {len(self.calls)} was not recorded")
        reply = self.replies.pop(0)
        if reply.content:
            on_token(reply.content)
        return reply


class ReplayTools:
    def __init__(self, results: list[dict[str, Any]]) -> None:
        self.results = list(results)
        self.calls: list[tuple[str, dict[str, Any], str, str]] = []

    async def specs(self) -> list[dict[str, Any]]:
        return []  # the replies are recorded, so the model never reads the specs

    async def call(
        self, name: str, arguments: dict[str, Any], patient_id: str, request_id: str
    ) -> ToolResult:
        self.calls.append((name, arguments, patient_id, request_id))
        if not self.results:
            raise ReplayMismatch(f"tool call {len(self.calls)} ({name}) was not recorded")
        recorded = self.results.pop(0)
        if recorded["name"] != name:
            raise ReplayMismatch(f"recorded {recorded['name']}, the graph called {name}")
        return result_from_json(recorded)
