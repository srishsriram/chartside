"""Eval runner.

    uv run --env-file .env python -m evals.run --suite retrieval
    uv run --env-file .env python -m evals.run --suite qa --run-id m3 --out <summary.json>
    uv run --env-file .env python -m evals.run --suite calc --run-id m3 --out <summary.json>
    uv run python -m evals.run --suite smoke   # offline replay, see evals/smoke.py

retrieval calls hybrid search directly (no model). qa and calc send each case to the
running API (POST /patients/{id}/ask, read as SSE), so they test the whole path:
API, agent, MCP tools, model. They are resumable: each result is appended to
evals/results/<suite>_<run-id>.jsonl as soon as it finishes, and a re-run skips the
cases already there. Failed requests are not recorded, so a re-run retries them.

Retrieval suite:
A chunk is relevant to a question when it comes from one of the question's
relevant notes, is in the relevant section, and mentions one of the concept's
patterns. recall@k is the share of questions with at least one relevant chunk in
the top k; MRR uses the rank of the first relevant chunk in the top 10.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import statistics
import sys
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import httpx

from evals.scoring import score_calculator, score_qa
from ingestion.chunking import MAX_WORDS, OVERLAP_WORDS
from ingestion.db import connect
from retrieval.embed import EMBEDDING_MODEL
from retrieval.search import CANDIDATES, RRF_K, SearchHit, hybrid_search

EVALS = Path(__file__).resolve().parent
DATASET = EVALS / "datasets" / "retrieval.jsonl"
AGENT_DATASETS = {
    "qa": EVALS / "datasets" / "structured_qa.jsonl",
    "calc": EVALS / "datasets" / "calculators.jsonl",
}
REQUEST_TIMEOUT_S = 600
MAX_CONSECUTIVE_FAILURES = 3
RESULTS = EVALS / "results"
TOP_K = 10


def is_relevant(hit: SearchHit, relevant: dict[str, Any]) -> bool:
    text = hit.text.lower()
    return (
        hit.source_ref in relevant["note_ids"]
        and hit.metadata.get("section") == relevant["section"]
        and any(p in text for p in relevant["mention_patterns"])
    )


def first_relevant_rank(hits: list[SearchHit], relevant: dict[str, Any]) -> int | None:
    for rank, hit in enumerate(hits, start=1):
        if is_relevant(hit, relevant):
            return rank
    return None


def summarize(ranks: list[int | None]) -> dict[str, float]:
    n = len(ranks)
    return {
        "recall@5": sum(1 for r in ranks if r and r <= 5) / n,
        "recall@10": sum(1 for r in ranks if r and r <= 10) / n,
        "mrr@10": sum(1 / r for r in ranks if r) / n,
    }


def run_retrieval() -> dict[str, Any]:
    questions = [json.loads(line) for line in DATASET.read_text(encoding="utf-8").splitlines()]
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    RESULTS.mkdir(exist_ok=True)
    per_question = RESULTS / f"retrieval_{stamp}.jsonl"
    ranks: list[int | None] = []
    with connect() as conn, per_question.open("w", encoding="utf-8", newline="\n") as out:
        for q in questions:
            hits = hybrid_search(conn, q["patient_id"], q["question"], k=TOP_K)
            rank = first_relevant_rank(hits, q["relevant"])
            ranks.append(rank)
            out.write(
                json.dumps(
                    {
                        "id": q["id"],
                        "kind": q["kind"],
                        "rank": rank,
                        "top": [{"id": h.id, "score": round(h.score, 5)} for h in hits],
                    }
                )
                + "\n"
            )
    by_kind: dict[str, dict[str, float]] = {}
    for kind in sorted({q["kind"] for q in questions}):
        kind_ranks = [r for q, r in zip(questions, ranks, strict=True) if q["kind"] == kind]
        by_kind[kind] = {**summarize(kind_ranks), "n": len(kind_ranks)}
    return {
        "suite": "retrieval",
        "timestamp": stamp,
        "n": len(questions),
        **summarize(ranks),
        "by_kind": by_kind,
        "config": {
            "search": "hybrid (exact cosine + full text, reciprocal rank fusion)",
            "embedding_model": EMBEDDING_MODEL,
            "chunk_max_words": MAX_WORDS,
            "chunk_overlap_words": OVERLAP_WORDS,
            "rrf_k": RRF_K,
            "candidates_per_ranker": CANDIDATES,
            "top_k": TOP_K,
        },
        "per_question_file": per_question.name,
    }


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line]


def parse_sse(lines: list[str]) -> dict[str, list[dict[str, Any]]]:
    """Events by type from an SSE body: {"final": [...], "status": [...], ...}."""
    events: dict[str, list[dict[str, Any]]] = {}
    event = ""
    for line in lines:
        if line.startswith("event: "):
            event = line[len("event: ") :]
        elif line.startswith("data: ") and event:
            events.setdefault(event, []).append(json.loads(line[len("data: ") :]))
    return events


def ask(client: httpx.Client, api: str, case: dict[str, Any]) -> dict[str, Any]:
    """Send one case to the API; the final event, plus the measured wall time."""
    url = f"{api}/patients/{case['patient_id']}/ask"
    started = time.perf_counter()
    with client.stream("POST", url, json={"question": case["question"]}) as response:
        response.raise_for_status()
        events = parse_sse(list(response.iter_lines()))
    if "error" in events:
        raise RuntimeError(events["error"][0]["message"])
    if "final" not in events:
        raise RuntimeError("stream ended without a final event")
    return {**events["final"][0], "wall_s": round(time.perf_counter() - started, 2)}


def scored(suite: str, case: dict[str, Any], final: dict[str, Any]) -> dict[str, Any]:
    if suite == "qa":
        score = score_qa(case, final["answer"])
        group = case["template"]
    else:
        score = score_calculator(case, final["answer"], final["tool_calls"])
        group = case["calculator"]
    return {
        "id": case["id"],
        "group": group,
        "patient_id": case["patient_id"],
        "question": case["question"],
        "expected": case["answer"],
        "answer": final["answer"],
        **score,
        "verified": final["verified"],
        "citations": final["citations"],
        "invalid_citations": final["invalid_citations"],
        "tool_calls": final["tool_calls"],
        "tool_calls_used": final["tool_calls_used"],
        "llm_calls": final["llm_calls"],
        "timings": final["timings"],
        "wall_s": final["wall_s"],
    }


def run_agent_suite(suite: str, run_id: str, api: str, limit: int | None) -> Path:
    cases = read_jsonl(AGENT_DATASETS[suite])[:limit]
    RESULTS.mkdir(exist_ok=True)
    results = RESULTS / f"{suite}_{run_id}.jsonl"
    done = {row["id"] for row in read_jsonl(results)}
    todo = [case for case in cases if case["id"] not in done]
    print(f"{suite}: {len(cases)} cases, {len(done)} already done, {len(todo)} to run")
    failures = 0
    with httpx.Client(timeout=REQUEST_TIMEOUT_S) as client:
        for n, case in enumerate(todo, start=1):
            try:
                row = scored(suite, case, ask(client, api, case))
            except (httpx.HTTPError, RuntimeError) as exc:
                failures += 1
                print(f"  {case['id']} FAILED ({failures} in a row): {exc}")
                if failures >= MAX_CONSECUTIVE_FAILURES:
                    raise SystemExit("too many failures in a row; is the API up?") from exc
                continue
            failures = 0
            with results.open("a", encoding="utf-8", newline="\n") as out:
                out.write(json.dumps(row, ensure_ascii=False) + "\n")
            mark = "ok " if row["correct"] else "no "
            print(
                f"  [{n}/{len(todo)}] {case['id']} {mark} {row['wall_s']:6.1f}s "
                f"tools={row['tool_calls_used']} verified={row['verified']}"
            )
    return results


def rate(rows: list[dict[str, Any]], key: str) -> float | None:
    values = [bool(r[key]) for r in rows if key in r]
    return round(sum(values) / len(values), 3) if values else None


def percentile(values: list[float], q: float) -> float:
    ordered = sorted(values)
    return round(ordered[min(len(ordered) - 1, int(q * len(ordered)))], 1)


def summarize_agent(suite: str, run_id: str, results: Path, n_cases: int) -> dict[str, Any]:
    rows = read_jsonl(results)
    groups: dict[str, dict[str, Any]] = {}
    for group in sorted({r["group"] for r in rows}):
        members = [r for r in rows if r["group"] == group]
        groups[group] = {"n": len(members), "accuracy": rate(members, "correct")}
        for extra in ("date_match", "used_calc_score", "verified"):
            if (value := rate(members, extra)) is not None:
                groups[group][extra] = value
    walls = [r["wall_s"] for r in rows]
    per_answer = {
        key: round(statistics.mean(r["timings"][key] for r in rows), 1)
        for key in ("prompt_n", "prompt_ms", "predicted_n", "predicted_ms")
    }
    return {
        "suite": suite,
        "run_id": run_id,
        "dataset_cases": n_cases,
        "n": len(rows),
        "accuracy": rate(rows, "correct"),
        "verified_citation_rate": rate(rows, "verified"),
        "answers_with_invalid_citations": round(
            sum(1 for r in rows if r["invalid_citations"]) / len(rows), 3
        ),
        "by_group": groups,
        "tool_calls_per_answer": round(statistics.mean(r["tool_calls_used"] for r in rows), 2),
        "llm_calls_per_answer": round(statistics.mean(r["llm_calls"] for r in rows), 2),
        "latency_s": {
            "p50": percentile(walls, 0.5),
            "p95": percentile(walls, 0.95),
            "mean": round(statistics.mean(walls), 1),
        },
        "mean_per_answer": per_answer,
        "config": {
            "llm_model": os.environ.get("LLM_MODEL"),
            "llm_max_tokens": os.environ.get("LLM_MAX_TOKENS"),
            "serve_profile": "quality (MedGemma 2 26B-A4B UD-Q4_K_XL, --n-cpu-moe 18)",
            "thinking": "on (chat template default)",
            "tool_budget": 3,
        },
        "per_case_file": results.name,
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--suite", choices=["retrieval", "qa", "calc", "smoke"], required=True)
    parser.add_argument("--out", type=Path, help="write the summary JSON here")
    parser.add_argument("--run-id", help="qa/calc: results go to <suite>_<run-id>.jsonl")
    parser.add_argument("--api", default="http://localhost:8000", help="qa/calc: API base URL")
    parser.add_argument("--limit", type=int, help="qa/calc: only the first N cases")
    args = parser.parse_args()
    if args.suite == "smoke":
        from evals.smoke import replay_all

        summary = asyncio.run(replay_all())
        print(json.dumps(summary, indent=2))
        sys.exit(1 if summary["changed_from_recording"] or not summary["n"] else 0)
    if args.suite == "retrieval":
        summary = run_retrieval()
    else:
        if not args.run_id:
            parser.error("--run-id is required for qa and calc")
        results = run_agent_suite(args.suite, args.run_id, args.api, args.limit)
        n_cases = len(read_jsonl(AGENT_DATASETS[args.suite])[: args.limit])
        summary = summarize_agent(args.suite, args.run_id, results, n_cases)
    print(json.dumps({k: v for k, v in summary.items() if k != "config"}, indent=2))
    if args.out:
        args.out.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
        print(f"summary written to {args.out}")


if __name__ == "__main__":
    main()
