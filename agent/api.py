# LangGraph ships no type stubs and its run methods are partially unknown; these two rules
# are relaxed for this file only. Strict mode stays on for everything else.
# pyright: reportMissingTypeStubs=false, reportUnknownMemberType=false
"""FastAPI endpoints for the chart assistant.

    uv run --env-file .env uvicorn agent.api:app --port 8000

POST /patients/{id}/ask and /summary stream Server-Sent Events:
  status            one per tool call             {"tool", "arguments"}
  token             answer text as it is written  {"text"}
  final             the finished answer           {"answer", "citations", "verified", ...}
  approval_required a draft waits for a physician {"draft_id"}
  error             the request failed            {"message"}
Drafts are listed, approved and rejected through /drafts. Approving or rejecting
resumes the agent thread that is waiting on that draft; an approval can carry the
physician's edited text.

Read-only views for the UI, with no model involved: GET /patients, GET
/patients/{id}/overview and GET /patients/{id}/sources/{source_id} (what a citation
points to). GET /healthz is for probes.
"""

import json
import logging
import os
import sys
import time
import uuid
from collections.abc import AsyncGenerator, AsyncIterator, Callable
from contextlib import AbstractAsyncContextManager, asynccontextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Protocol, cast

import mcp
import psycopg
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import StreamingResponse
from langchain_core.runnables import RunnableConfig
from langgraph.graph.state import CompiledStateGraph
from langgraph.types import Command
from psycopg.rows import DictRow, dict_row
from pydantic import BaseModel, Field

from agent.chart import ChartReader
from agent.checkpoint import ThreadedPostgresSaver
from agent.config import load_settings
from agent.graph import AgentState, build_graph
from agent.llm import Message
from agent.models import ModelCatalog
from agent.prompts import ASK_SYSTEM, SUMMARY_REQUEST, SUMMARY_SYSTEM
from agent.store import DraftStore
from agent.tools import McpToolRunner
from agent.tracing import clipped, setup_tracing, span

REPO_ROOT = Path(__file__).resolve().parent.parent
log = logging.getLogger("chartside.api")

Graph = CompiledStateGraph[AgentState, None, AgentState, AgentState]


class Drafts(Protocol):
    async def patient_exists(self, patient_id: str) -> bool: ...
    async def get(self, draft_id: str) -> dict[str, Any] | None: ...
    async def list(self, status: str | None) -> list[dict[str, Any]]: ...


class Chart(Protocol):
    async def patients(self) -> list[dict[str, Any]]: ...
    async def overview(self, patient_id: str) -> dict[str, Any] | None: ...
    async def source(self, patient_id: str, source_id: str) -> dict[str, Any] | None: ...


class Models(Protocol):
    async def overview(self) -> dict[str, Any]: ...


@dataclass(frozen=True)
class Services:
    graph: Graph
    drafts: Drafts
    chart: Chart
    models: Models


class AskRequest(BaseModel):
    question: str = Field(min_length=1, max_length=2000)


class DecisionRequest(BaseModel):
    physician: str = Field(min_length=1, max_length=100)


class ApprovalRequest(DecisionRequest):
    body: str | None = Field(default=None, min_length=1, max_length=20000)


Lifespan = Callable[[FastAPI], AbstractAsyncContextManager[None]]


@asynccontextmanager
async def production_lifespan(app: FastAPI) -> AsyncGenerator[None]:
    """One MCP session (stdio subprocess) and one checkpointer for the app's lifetime."""
    from agent.llm import OpenAIChatModel

    settings = load_settings()
    provider = setup_tracing()
    server = mcp.StdioServerParameters(
        command=sys.executable, args=["-m", "mcp_server"], env=dict(os.environ), cwd=REPO_ROOT
    )
    async with mcp.Client(server) as client:
        with psycopg.Connection[DictRow].connect(
            settings.database_url, autocommit=True, prepare_threshold=0, row_factory=dict_row
        ) as conn:
            saver = ThreadedPostgresSaver(conn)
            saver.setup()
            drafts = DraftStore(settings.database_url)
            llm = OpenAIChatModel(
                settings.llm_base_url, settings.llm_model, settings.llm_max_tokens
            )
            graph = build_graph(llm, McpToolRunner(client), drafts, saver)
            app.state.services = Services(
                graph,
                drafts,
                ChartReader(settings.database_url),
                ModelCatalog(settings.llm_base_url),
            )
            try:
                yield
            finally:
                if provider is not None:
                    provider.shutdown()


def sse(event: str, data: object) -> str:
    return f"event: {event}\ndata: {json.dumps(data, default=str)}\n\n"


def thread_config(thread_id: str) -> RunnableConfig:
    return {"configurable": {"thread_id": thread_id}}


def timing_totals(llm_calls: list[dict[str, float]]) -> dict[str, float]:
    keys = ("prompt_n", "prompt_ms", "predicted_n", "predicted_ms")
    return {key: round(sum(call.get(key, 0.0) for call in llm_calls), 1) for key in keys}


def final_payload(values: dict[str, Any], elapsed_ms: float) -> dict[str, Any]:
    citations = values.get("citations", {})
    return {
        "request_id": values.get("request_id"),
        "answer": values.get("answer", ""),
        "citations": citations.get("cited", []),
        "invalid_citations": citations.get("invalid", []),
        "verified": citations.get("verified", False),
        "verification": citations.get("reason", ""),
        "tool_calls": values.get("tool_log", []),
        "tool_calls_used": values.get("tool_calls_used", 0),
        "draft_id": values.get("draft_id"),
        "llm_calls": len(values.get("llm_calls", [])),
        "timings": {**timing_totals(values.get("llm_calls", [])), "elapsed_ms": elapsed_ms},
    }


def request_attributes(kind: str, state: AgentState) -> dict[str, Any]:
    """The root span of one request. The thread id is the Langfuse session, so an
    approval (a separate request) lands next to the run that created the draft."""
    return {
        "langfuse.trace.name": kind,
        "langfuse.session.id": state["request_id"],
        "langfuse.trace.input": clipped(state["messages"][-1]["content"]),
        "chartside.request_id": state["request_id"],
        "chartside.patient_id": state["patient_id"],
    }


async def agent_events(graph: Graph, state: AgentState, kind: str = "ask") -> AsyncIterator[str]:
    config = thread_config(state["request_id"])
    started = time.perf_counter()
    with span(f"request {kind}", **request_attributes(kind, state)) as root:
        try:
            async for chunk in graph.astream(state, config, stream_mode="custom"):
                event = cast(dict[str, Any], chunk)
                yield sse(str(event["type"]), event)
            snapshot = await graph.aget_state(config)
            elapsed_ms = round((time.perf_counter() - started) * 1000, 1)
            final = final_payload(cast(dict[str, Any], snapshot.values), elapsed_ms)
            root.set_attributes(
                {
                    "langfuse.trace.output": clipped(final["answer"]),
                    "chartside.verified": final["verified"],
                    "chartside.tool_calls": final["tool_calls_used"],
                    "chartside.awaiting_approval": bool(snapshot.interrupts),
                }
            )
            yield sse("final", final)
            for pending in snapshot.interrupts:
                yield sse("approval_required", pending.value)
        except Exception as exc:  # the stream is already open: report the failure as an event
            log.exception("agent request %s failed", state["request_id"])
            root.record_exception(exc)
            yield sse("error", {"message": f"{type(exc).__name__}: {exc}"})


def new_state(patient_id: str, system: str, question: str) -> AgentState:
    messages: list[Message] = [
        {"role": "system", "content": system},
        {"role": "user", "content": question},
    ]
    return {"patient_id": patient_id, "request_id": str(uuid.uuid4()), "messages": messages}


def create_app(lifespan: Lifespan = production_lifespan) -> FastAPI:
    app = FastAPI(title="Chartside", lifespan=lifespan)

    def services(request: Request) -> Services:
        return cast(Services, request.app.state.services)

    async def stream(
        request: Request, patient_id: str, system: str, text: str, kind: str
    ) -> StreamingResponse:
        svc = services(request)
        if not await svc.drafts.patient_exists(patient_id):
            raise HTTPException(404, "unknown patient")
        state = new_state(patient_id, system, text)
        events = agent_events(svc.graph, state, kind)
        return StreamingResponse(events, media_type="text/event-stream")

    @app.get("/healthz")
    async def healthz() -> dict[str, str]:  # pyright: ignore[reportUnusedFunction]
        return {"status": "ok"}

    @app.get("/models")
    async def models(request: Request) -> dict[str, Any]:  # pyright: ignore[reportUnusedFunction]
        return await services(request).models.overview()

    @app.get("/patients")
    async def patients(request: Request) -> list[dict[str, Any]]:  # pyright: ignore[reportUnusedFunction]
        return await services(request).chart.patients()

    @app.get("/patients/{patient_id}/overview")
    async def overview(request: Request, patient_id: str) -> dict[str, Any]:  # pyright: ignore[reportUnusedFunction]
        found = await services(request).chart.overview(patient_id)
        if found is None:
            raise HTTPException(404, "unknown patient")
        return found

    @app.get("/patients/{patient_id}/sources/{source_id}")
    async def source(request: Request, patient_id: str, source_id: str) -> dict[str, Any]:  # pyright: ignore[reportUnusedFunction]
        found = await services(request).chart.source(patient_id, source_id)
        if found is None:
            raise HTTPException(404, "no such source for this patient")
        return found

    @app.post("/patients/{patient_id}/ask")
    async def ask(request: Request, patient_id: str, body: AskRequest) -> StreamingResponse:  # pyright: ignore[reportUnusedFunction]
        return await stream(request, patient_id, ASK_SYSTEM, body.question, "ask")

    @app.post("/patients/{patient_id}/summary")
    async def summary(request: Request, patient_id: str) -> StreamingResponse:  # pyright: ignore[reportUnusedFunction]
        return await stream(request, patient_id, SUMMARY_SYSTEM, SUMMARY_REQUEST, "summary")

    @app.get("/drafts")
    async def list_drafts(request: Request, status: str | None = "pending") -> list[dict[str, Any]]:  # pyright: ignore[reportUnusedFunction]
        return await services(request).drafts.list(status)

    @app.get("/drafts/{draft_id}")
    async def get_draft(request: Request, draft_id: uuid.UUID) -> dict[str, Any]:  # pyright: ignore[reportUnusedFunction]
        draft = await services(request).drafts.get(str(draft_id))
        if draft is None:
            raise HTTPException(404, "unknown draft")
        return draft

    async def decide(
        request: Request,
        draft_id: uuid.UUID,
        decision: str,
        physician: str,
        body: str | None = None,
    ) -> dict[str, Any]:
        svc = services(request)
        draft = await svc.drafts.get(str(draft_id))
        if draft is None:
            raise HTTPException(404, "unknown draft")
        if draft["status"] != "pending":
            raise HTTPException(409, f"draft is already {draft['status']}")
        config = thread_config(draft["thread_id"])
        snapshot = await svc.graph.aget_state(config)
        if not snapshot.interrupts:
            raise HTTPException(409, "no agent run is waiting on this draft")
        resume = Command(resume={"decision": decision, "physician": physician, "body": body})
        attributes = {
            "langfuse.trace.name": f"{decision} draft",
            "langfuse.session.id": draft["thread_id"],
            "chartside.draft_id": str(draft_id),
            "chartside.edited_by_physician": body is not None,
        }
        with span(f"request {decision}", **attributes):
            await svc.graph.ainvoke(resume, config)
        decided = await svc.drafts.get(str(draft_id))
        assert decided is not None
        return decided

    @app.post("/drafts/{draft_id}/approve")
    async def approve(
        request: Request, draft_id: uuid.UUID, body: ApprovalRequest
    ) -> dict[str, Any]:  # pyright: ignore[reportUnusedFunction]
        return await decide(request, draft_id, "approve", body.physician, body.body)

    @app.post("/drafts/{draft_id}/reject")
    async def reject(
        request: Request, draft_id: uuid.UUID, body: DecisionRequest
    ) -> dict[str, Any]:  # pyright: ignore[reportUnusedFunction]
        return await decide(request, draft_id, "reject", body.physician)

    return app


app = create_app()
