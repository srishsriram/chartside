"""OpenTelemetry spans for requests, graph nodes, LLM calls and tool calls.

Spans go over OTLP HTTP to whatever OTEL_EXPORTER_OTLP_ENDPOINT names (Langfuse's
/api/public/otel in the `tracing` compose profile; its keys go in
OTEL_EXPORTER_OTLP_HEADERS). With no endpoint set, setup_tracing() does nothing and
every span below is a no-op.

Attribute names follow the gen_ai.* conventions plus the langfuse.* names Langfuse
reads, so a request shows as one trace with the LLM calls as generations.
"""

import json
import os
from collections.abc import Generator
from contextlib import contextmanager
from typing import Any, Protocol

from langgraph.errors import GraphInterrupt
from opentelemetry import trace
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor
from opentelemetry.trace import Span, Status, StatusCode

MAX_ATTRIBUTE_CHARS = 4000


class Node[State](Protocol):
    """A graph node. The parameter is named `state`, as LangGraph's node protocol expects."""

    async def __call__(self, state: State) -> dict[str, Any]: ...


def tracer() -> trace.Tracer:
    return trace.get_tracer("chartside.agent")


def setup_tracing(service_name: str = "chartside-api") -> TracerProvider | None:
    """Install an OTLP exporter when an endpoint is configured; None when tracing is off."""
    if not os.environ.get("OTEL_EXPORTER_OTLP_ENDPOINT"):
        return None
    from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter

    provider = TracerProvider(resource=Resource.create({"service.name": service_name}))
    provider.add_span_processor(BatchSpanProcessor(OTLPSpanExporter()))
    trace.set_tracer_provider(provider)
    return provider


def clipped(value: object) -> str:
    text = value if isinstance(value, str) else json.dumps(value, default=str)
    return text if len(text) <= MAX_ATTRIBUTE_CHARS else text[:MAX_ATTRIBUTE_CHARS] + "…"


@contextmanager
def span(name: str, **attributes: Any) -> Generator[Span]:
    """A child span of whatever is current. A LangGraph interrupt (waiting for a
    physician) is how the approval node pauses, so it is marked, not recorded as an error."""
    with tracer().start_as_current_span(
        name, record_exception=False, set_status_on_exception=False
    ) as current:
        current.set_attributes({k: v for k, v in attributes.items() if v is not None})
        try:
            yield current
        except GraphInterrupt:
            current.set_attribute("chartside.interrupted", True)
            raise
        except Exception as exc:
            current.record_exception(exc)
            current.set_status(Status(StatusCode.ERROR, type(exc).__name__))
            raise


def traced_node[State](name: str, node: Node[State]) -> Node[State]:
    async def run(state: State) -> dict[str, Any]:
        with span(f"node {name}", **{"langgraph.node": name}):
            return await node(state)

    return run


def record_generation(
    current: Span, model: str, messages: object, output: object, timings: dict[str, float]
) -> None:
    """An LLM call as a Langfuse generation: tokens and llama.cpp's own timings."""
    current.set_attributes(
        {
            "langfuse.observation.type": "generation",
            "gen_ai.system": "llama.cpp",
            "gen_ai.request.model": model,
            "gen_ai.usage.input_tokens": int(timings.get("prompt_n", 0)),
            "gen_ai.usage.output_tokens": int(timings.get("predicted_n", 0)),
            "llm.prompt_ms": timings.get("prompt_ms", 0.0),
            "llm.generation_ms": timings.get("predicted_ms", 0.0),
            "langfuse.observation.input": clipped(messages),
            "langfuse.observation.output": clipped(output),
        }
    )
