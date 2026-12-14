# LangGraph ships no type stubs and its builder generics are partially unknown; these two
# rules are relaxed for this file only. Strict mode stays on for everything else.
# pyright: reportMissingTypeStubs=false, reportUnknownMemberType=false
"""The agent graph: plan -> tools (max 3 calls) -> answer -> citation check -> approval.

- plan: an LLM call with the tools bound. Its reasoning is the plan; a reply
  without tool calls is the answer.
- tools: runs the requested calls. Past MAX_TOOL_CALLS a call is refused.
- answer: one LLM call without tools, only when the budget ran out first.
- citation_check: deterministic (see agent/citations.py).
- approval: only after draft_note created a pending draft. It interrupts; the
  approve or reject endpoint resumes it with the physician's decision, and only
  then does the draft's status change.

Progress is emitted through LangGraph's custom stream: {"type": "status"} per tool
call and {"type": "token"} per answer token. Each node, LLM call and tool call is
an OpenTelemetry span (see agent/tracing.py).
"""

import json
import re
from typing import Any, Literal, NotRequired, Protocol, TypedDict, cast

from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.config import get_stream_writer
from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph
from langgraph.types import interrupt

from agent.citations import check_citations
from agent.llm import ChatModel, LlmReply, Message, ToolCall, ToolSpec
from agent.tools import ToolRunner
from agent.tracing import clipped, record_generation, span, traced_node

MAX_TOOL_CALLS = 3
FINAL_ANSWER_NUDGE = (
    "The tool budget for this answer is used up. Answer now from the tool results above, "
    "with citations. Do not call any tool."
)
NO_ANSWER = "I could not complete this within the budget of 3 tool calls."
# Gemma's native tool-call syntax, which can leak into text when no tools are bound.
RAW_TOOL_CALL = re.compile(r"<\|tool_call>.*?(?:<tool_call\|>|$)", re.DOTALL)
REFUSED = (
    "Refused: the budget of 3 tool calls for this answer is used up. Answer with what you have."
)


class AgentState(TypedDict):
    patient_id: str
    request_id: str
    messages: list[Message]
    tool_calls_used: NotRequired[int]
    tool_log: NotRequired[list[dict[str, Any]]]
    returned_ids: NotRequired[list[str]]
    answer: NotRequired[str]
    citations: NotRequired[dict[str, Any]]
    draft_id: NotRequired[str | None]
    decision: NotRequired[str | None]
    llm_calls: NotRequired[list[dict[str, float]]]


class DraftDecider(Protocol):
    async def decide(
        self, draft_id: str, decision: str, physician: str, body: str | None = None
    ) -> dict[str, Any] | None: ...


def emit(event: dict[str, Any]) -> None:
    get_stream_writer()(event)


def assistant_message(reply: LlmReply) -> Message:
    message: Message = {"role": "assistant", "content": reply.content}
    if reply.tool_calls:
        message["tool_calls"] = [
            {"id": c.id, "type": "function", "function": {"name": c.name, "arguments": c.arguments}}
            for c in reply.tool_calls
        ]
    return message


def pending_calls(state: AgentState) -> list[ToolCall]:
    last = state["messages"][-1]
    raw = cast(list[dict[str, Any]], last.get("tool_calls") or [])
    return [
        ToolCall(c["id"], c["function"]["name"], c["function"]["arguments"] or "{}") for c in raw
    ]


def parse_arguments(raw: str) -> dict[str, Any]:
    parsed = json.loads(raw or "{}")
    if not isinstance(parsed, dict):
        raise ValueError("tool arguments must be a JSON object")
    return cast(dict[str, Any], parsed)


def on_token(text: str) -> None:
    emit({"type": "token", "text": text})


def build_graph(
    llm: ChatModel,
    tools: ToolRunner,
    drafts: DraftDecider,
    checkpointer: BaseCheckpointSaver[Any] | None = None,
) -> CompiledStateGraph[AgentState, None, AgentState, AgentState]:
    async def complete(messages: list[Message], specs: list[ToolSpec] | None) -> LlmReply:
        with span("llm chat") as current:
            reply = await llm.complete(messages, specs, on_token)
            output = {"content": reply.content, "tool_calls": [c.name for c in reply.tool_calls]}
            record_generation(current, llm.model, messages[-3:], output, reply.timings)
            return reply

    async def plan(state: AgentState) -> dict[str, Any]:
        reply = await complete(state["messages"], await tools.specs())
        update: dict[str, Any] = {
            "messages": [*state["messages"], assistant_message(reply)],
            "llm_calls": [*state.get("llm_calls", []), reply.timings],
        }
        if not reply.tool_calls:
            update["answer"] = reply.content
        return update

    async def run_tools(state: AgentState) -> dict[str, Any]:
        used = state.get("tool_calls_used", 0)
        messages = list(state["messages"])
        log = list(state.get("tool_log", []))
        returned = set(state.get("returned_ids", []))
        draft_id = state.get("draft_id")
        for call in pending_calls(state):
            entry: dict[str, Any] = {"name": call.name, "arguments": call.arguments}
            attributes = {
                "langfuse.observation.type": "tool",
                "langfuse.observation.input": clipped(call.arguments),
            }
            with span(f"tool {call.name}", **attributes) as cur:
                if used >= MAX_TOOL_CALLS:
                    text, entry["refused"] = REFUSED, True
                else:
                    used += 1
                    emit({"type": "status", "tool": call.name, "arguments": call.arguments})
                    try:
                        result = await tools.call(
                            call.name,
                            parse_arguments(call.arguments),
                            state["patient_id"],
                            state["request_id"],
                        )
                    except ValueError as exc:
                        text, entry["is_error"] = f"Error: invalid arguments: {exc}", True
                    else:
                        text, entry["is_error"] = result.text, result.is_error
                        returned |= result.ids
                        cur.set_attribute("tool.cited_ids", len(result.ids))
                        if call.name == "draft_note" and not result.is_error and result.data:
                            draft_id = str(result.data["id"])
                cur.set_attributes(
                    {
                        "tool.refused": bool(entry.get("refused")),
                        "tool.is_error": bool(entry.get("is_error")),
                        "langfuse.observation.output": clipped(text),
                    }
                )
            log.append(entry)
            messages.append({"role": "tool", "tool_call_id": call.id, "content": text})
        return {
            "messages": messages,
            "tool_calls_used": used,
            "tool_log": log,
            "returned_ids": sorted(returned),
            "draft_id": draft_id,
        }

    async def answer(state: AgentState) -> dict[str, Any]:
        nudge: Message = {"role": "user", "content": FINAL_ANSWER_NUDGE}
        reply = await complete([*state["messages"], nudge], None)
        text = RAW_TOOL_CALL.sub("", reply.content).strip() or NO_ANSWER
        return {
            "messages": [*state["messages"], nudge, assistant_message(reply)],
            "llm_calls": [*state.get("llm_calls", []), reply.timings],
            "answer": text,
        }

    async def citation_check(state: AgentState) -> dict[str, Any]:
        check = check_citations(
            state.get("answer", ""),
            set(state.get("returned_ids", [])),
            state.get("tool_calls_used", 0),
        )
        return {
            "citations": {
                "cited": check.cited,
                "invalid": check.invalid,
                "verified": check.verified,
                "reason": check.reason,
            }
        }

    async def approval(state: AgentState) -> dict[str, Any]:
        draft_id = state.get("draft_id")
        assert draft_id is not None
        decision = cast(dict[str, str], interrupt({"draft_id": draft_id}))
        await drafts.decide(
            draft_id, decision["decision"], decision["physician"], decision.get("body")
        )
        return {"decision": decision["decision"]}

    def after_plan(state: AgentState) -> Literal["tools", "citation_check"]:
        return "tools" if pending_calls(state) else "citation_check"

    def after_tools(state: AgentState) -> Literal["plan", "answer"]:
        return "answer" if state.get("tool_calls_used", 0) >= MAX_TOOL_CALLS else "plan"

    def after_check(state: AgentState) -> Literal["approval", "__end__"]:
        return "approval" if state.get("draft_id") else "__end__"

    graph = StateGraph(AgentState)
    graph.add_node("plan", traced_node("plan", plan))
    graph.add_node("tools", traced_node("tools", run_tools))
    graph.add_node("answer", traced_node("answer", answer))
    graph.add_node("citation_check", traced_node("citation_check", citation_check))
    graph.add_node("approval", traced_node("approval", approval))
    graph.add_edge(START, "plan")
    graph.add_conditional_edges("plan", after_plan)
    graph.add_conditional_edges("tools", after_tools)
    graph.add_edge("answer", "citation_check")
    graph.add_conditional_edges("citation_check", after_check)
    graph.add_edge("approval", END)
    return graph.compile(checkpointer=checkpointer)
