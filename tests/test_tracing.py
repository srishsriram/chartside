"""One request is one trace: request -> graph nodes -> LLM generations and tool calls."""

from collections.abc import Iterator

import pytest
from opentelemetry import trace
from opentelemetry.sdk.trace import ReadableSpan, TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter
from opentelemetry.trace import StatusCode

from tests.test_api import client_for, events

EXPORTER = InMemorySpanExporter()


@pytest.fixture(scope="module", autouse=True)
def provider() -> Iterator[None]:
    tracer_provider = TracerProvider()
    tracer_provider.add_span_processor(SimpleSpanProcessor(EXPORTER))
    trace.set_tracer_provider(tracer_provider)
    yield


@pytest.fixture(autouse=True)
def clear() -> None:
    EXPORTER.clear()


def by_name(spans: tuple[ReadableSpan, ...]) -> dict[str, list[ReadableSpan]]:
    named: dict[str, list[ReadableSpan]] = {}
    for item in spans:
        named.setdefault(item.name, []).append(item)
    return named


def parent_name(item: ReadableSpan, spans: tuple[ReadableSpan, ...]) -> str | None:
    parent = item.parent.span_id if item.parent else None
    return next((s.name for s in spans if s.context and s.context.span_id == parent), None)


def test_one_request_is_one_trace_with_nodes_llm_and_tools() -> None:
    client, _, fixture = client_for("bmi")
    with client:
        client.post(
            f"/patients/{fixture['patient_id']}/ask", json={"question": fixture["question"]}
        )
    spans = EXPORTER.get_finished_spans()
    named = by_name(spans)

    assert len({s.context.trace_id for s in spans if s.context}) == 1
    # FastAPI's own HTTP span is the root; the agent's request span sits under it.
    roots = [s.name for s in spans if s.parent is None]
    assert roots == ["POST /patients/{patient_id}/ask"]
    request = named["request ask"][0]
    assert parent_name(request, spans) == roots[0]
    assert request.attributes is not None and request.attributes["chartside.verified"] is True

    assert {parent_name(s, spans) for s in named["node plan"]} == {"request ask"}
    assert {parent_name(s, spans) for s in named["llm chat"]} == {"node plan"}
    tool = named["tool fhir_search"][0]
    assert parent_name(tool, spans) == "node tools"

    generation = named["llm chat"][0].attributes
    assert generation is not None
    assert generation["langfuse.observation.type"] == "generation"
    assert generation["gen_ai.request.model"] == "recorded"
    assert int(str(generation["gen_ai.usage.output_tokens"])) > 0


def test_waiting_for_approval_is_not_an_error() -> None:
    client, _, fixture = client_for("draft")
    with client:
        stream = events(
            client.post(
                f"/patients/{fixture['patient_id']}/ask", json={"question": fixture["question"]}
            ).text
        )
    assert stream[-1][0] == "approval_required"
    approval = by_name(EXPORTER.get_finished_spans())["node approval"][0]
    assert approval.attributes is not None and approval.attributes["chartside.interrupted"]
    assert approval.status.status_code != StatusCode.ERROR
