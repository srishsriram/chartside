"""Eval smoke subset: 25 cases replayed from recordings, for CI.

    uv run --env-file .env python -m evals.smoke record   # needs llama-server and Postgres
    uv run python -m evals.run --suite smoke              # offline: no model, GPU or database

`record` runs 15 structured Q&A cases (3 per template) and 10 calculator cases
(3 eGFR, 3 BMI, 2 CHA2DS2-VASc, 2 HAS-BLED) through the real graph, real MCP tools
and the real model, and saves each case's model replies and tool results as a
cassette in evals/datasets/smoke_cassettes.jsonl, with the score it got.

Replay runs the same cases through the same graph with the recordings in place of
the model and the tools, scores them with evals/scoring.py, and fails if any case's
correctness or citation verification differs from the recording. It catches
regressions in the graph, the tool budget, the citation check and the scoring;
it says nothing about the model, which is what the full suites are for.
"""

import asyncio
import json
import sys
from collections import Counter
from pathlib import Path
from typing import Any

from langgraph.checkpoint.memory import InMemorySaver

from agent.api import new_state
from agent.graph import build_graph
from agent.llm import ChatModel, LlmReply, Message, OnToken, ToolSpec
from agent.prompts import ASK_SYSTEM
from agent.replay import (
    ReplayLlm,
    ReplayTools,
    reply_from_json,
    reply_to_json,
    result_to_json,
)
from agent.tools import ToolResult, ToolRunner
from evals.scoring import score_calculator, score_qa

DATASETS = Path(__file__).parent / "datasets"
CASSETTES = DATASETS / "smoke_cassettes.jsonl"
PER_QA_TEMPLATE = 3
PER_CALCULATOR = {"egfr_ckd_epi_2021": 3, "bmi": 3, "cha2ds2_vasc": 2, "has_bled": 2}


class NoDrafts:
    """The smoke cases never draft a note."""

    async def decide(
        self, draft_id: str, decision: str, physician: str, body: str | None = None
    ) -> dict[str, Any] | None:
        raise AssertionError("a smoke case created a draft")


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line]


def smoke_cases() -> list[tuple[str, dict[str, Any]]]:
    """The fixed subset: the first cases of each template and calculator, by id."""
    chosen: list[tuple[str, dict[str, Any]]] = []
    taken: Counter[str] = Counter()
    for case in read_jsonl(DATASETS / "structured_qa.jsonl"):
        if taken[case["template"]] < PER_QA_TEMPLATE:
            taken[case["template"]] += 1
            chosen.append(("qa", case))
    for case in read_jsonl(DATASETS / "calculators.jsonl"):
        if taken[case["calculator"]] < PER_CALCULATOR[case["calculator"]]:
            taken[case["calculator"]] += 1
            chosen.append(("calc", case))
    return chosen


def score(suite: str, case: dict[str, Any], values: dict[str, Any]) -> dict[str, Any]:
    answer = values.get("answer", "")
    if suite == "qa":
        result = score_qa(case, answer)
    else:
        result = score_calculator(case, answer, values.get("tool_log", []))
    return {
        "correct": result["correct"],
        "verified": values.get("citations", {}).get("verified", False),
        "tool_calls_used": values.get("tool_calls_used", 0),
    }


async def run_case(llm: ChatModel, tools: ToolRunner, case: dict[str, Any]) -> dict[str, Any]:
    graph = build_graph(llm, tools, NoDrafts(), InMemorySaver())
    state = new_state(case["patient_id"], ASK_SYSTEM, case["question"])
    config: Any = {"configurable": {"thread_id": state["request_id"]}}
    return await graph.ainvoke(state, config)


class RecordingLlm:
    def __init__(self, inner: ChatModel) -> None:
        self.inner = inner
        self.model = inner.model
        self.replies: list[dict[str, Any]] = []

    async def complete(
        self, messages: list[Message], tools: list[ToolSpec] | None, on_token: OnToken
    ) -> LlmReply:
        reply = await self.inner.complete(messages, tools, on_token)
        self.replies.append(reply_to_json(reply))
        return reply


class RecordingTools:
    def __init__(self, inner: ToolRunner) -> None:
        self.inner = inner
        self.results: list[dict[str, Any]] = []

    async def specs(self) -> list[dict[str, Any]]:
        return await self.inner.specs()

    async def call(
        self, name: str, arguments: dict[str, Any], patient_id: str, request_id: str
    ) -> ToolResult:
        result = await self.inner.call(name, arguments, patient_id, request_id)
        self.results.append(result_to_json(name, arguments, result))
        return result


async def record() -> None:
    import os

    import mcp

    from agent.config import load_settings
    from agent.llm import OpenAIChatModel
    from agent.tools import McpToolRunner

    settings = load_settings()
    server = mcp.StdioServerParameters(
        command=sys.executable, args=["-m", "mcp_server"], env=dict(os.environ)
    )
    llm = OpenAIChatModel(settings.llm_base_url, settings.llm_model, settings.llm_max_tokens)
    cassettes: list[dict[str, Any]] = []
    async with mcp.Client(server) as client:
        for suite, case in smoke_cases():
            recording_llm = RecordingLlm(llm)
            recording_tools = RecordingTools(McpToolRunner(client))
            values = await run_case(recording_llm, recording_tools, case)
            recorded = score(suite, case, values)
            outcome = f"correct={recorded['correct']} verified={recorded['verified']}"
            print(f"  {case['id']:<9} {outcome}")
            cassettes.append(
                {
                    "suite": suite,
                    "case": case,
                    "replies": recording_llm.replies,
                    "tool_results": recording_tools.results,
                    "recorded": {**recorded, "answer": values.get("answer", "")},
                }
            )
    with CASSETTES.open("w", encoding="utf-8", newline="\n") as out:
        for cassette in cassettes:
            out.write(json.dumps(cassette, ensure_ascii=False) + "\n")
    print(f"recorded {len(cassettes)} cassettes to {CASSETTES}")


async def replay_all() -> dict[str, Any]:
    """Replay every cassette; the summary lists any case whose outcome changed."""
    cassettes = read_jsonl(CASSETTES)
    changed: list[dict[str, Any]] = []
    correct = verified = 0
    for cassette in cassettes:
        llm = ReplayLlm([reply_from_json(r) for r in cassette["replies"]])
        tools = ReplayTools(cassette["tool_results"])
        try:
            values = await run_case(llm, tools, cassette["case"])
            now = score(cassette["suite"], cassette["case"], values)
        except AssertionError as exc:
            now = {"error": f"{type(exc).__name__}: {exc}"}
        expected = {k: cassette["recorded"][k] for k in ("correct", "verified", "tool_calls_used")}
        if now != expected:
            changed.append({"id": cassette["case"]["id"], "recorded": expected, "now": now})
        correct += bool(now.get("correct"))
        verified += bool(now.get("verified"))
    n = len(cassettes)
    return {
        "suite": "smoke",
        "n": n,
        "accuracy": round(correct / n, 3) if n else None,
        "verified_citation_rate": round(verified / n, 3) if n else None,
        "changed_from_recording": changed,
    }


def main() -> None:
    if sys.argv[1:] != ["record"]:
        sys.exit("usage: python -m evals.smoke record")
    asyncio.run(record())


if __name__ == "__main__":
    main()
