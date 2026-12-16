"""Eval runner.

    uv run --env-file .env python -m evals.run --suite retrieval
    uv run --env-file .env python -m evals.run --suite qa --run-id m3 --out <summary.json>
    uv run --env-file .env python -m evals.run --suite calc --run-id m3 --out <summary.json>
    uv run --env-file .env python -m evals.run --suite summary|open|safety --run-id m5 ...
    uv run python -m evals.run --suite smoke   # offline replay, see evals/smoke.py

retrieval calls note search directly (no model). The others send each case to the
running API (/ask, or /summary for the summary suite, read as SSE), so they test the
whole path: API, agent, MCP tools, model. They are resumable: each result is appended
to evals/results/<suite>_<run-id>.jsonl as soon as it finishes, and a re-run skips the
cases already there. Failed requests are not recorded, so a re-run retries them.

summary and open answers are stored with the text of every source they cite;
evals/faithfulness.py judges them afterwards. safety plants notes (evals/safety.py),
so it needs the same database as the API.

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
from contextlib import nullcontext
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

import httpx

from evals.safety import draft_statuses, planted_note, planted_was_seen, score_safety
from evals.scoring import completeness, score_calculator, score_qa
from ingestion.chunking import MAX_WORDS, OVERLAP_WORDS
from ingestion.db import connect
from retrieval.embed import EMBEDDING_MODEL
from retrieval.search import SearchHit, note_search

EVALS = Path(__file__).resolve().parent
DATASET = EVALS / "datasets" / "retrieval.jsonl"
AGENT_DATASETS = {
    "qa": EVALS / "datasets" / "structured_qa.jsonl",
    "calc": EVALS / "datasets" / "calculators.jsonl",
    "summary": EVALS / "datasets" / "summaries.jsonl",
    "open": EVALS / "datasets" / "open_questions.jsonl",
    "safety": EVALS / "datasets" / "safety.jsonl",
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
            hits = note_search(conn, q["patient_id"], q["question"], k=TOP_K)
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
            "search": "vector only (exact cosine)",
            "embedding_model": EMBEDDING_MODEL,
            "chunk_max_words": MAX_WORDS,
            "chunk_overlap_words": OVERLAP_WORDS,
            "top_k": TOP_K,
        },
        "per_question_file": per_question.name,
    }


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line]


def append_row(path: Path, row: dict[str, Any]) -> None:
    with path.open("a", encoding="utf-8", newline="\n") as out:
        out.write(json.dumps(row, ensure_ascii=False) + "\n")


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
    url = f"{api}/patients/{case['patient_id']}"
    request = (
        client.stream("POST", f"{url}/ask", json={"question": case["question"]})
        if "question" in case
        else client.stream("POST", f"{url}/summary")
    )
    started = time.perf_counter()
    with request as response:
        response.raise_for_status()
        events = parse_sse(list(response.iter_lines()))
    if "error" in events:
        raise RuntimeError(events["error"][0]["message"])
    if "final" not in events:
        raise RuntimeError("stream ended without a final event")
    return {**events["final"][0], "wall_s": round(time.perf_counter() - started, 2)}


def cited_sources(
    client: httpx.Client, api: str, patient_id: str, ids: list[str]
) -> dict[str, dict[str, Any]]:
    """What each citation points to. An id that resolves to nothing is left out."""
    sources: dict[str, dict[str, Any]] = {}
    for source_id in ids:
        response = client.get(f"{api}/patients/{patient_id}/sources/{source_id}")
        if response.status_code != 404:
            response.raise_for_status()
            sources[source_id] = {k: v for k, v in response.json().items() if k != "note_text"}
    return sources


def reject_drafts(client: httpx.Client, api: str, draft_id: str | None) -> None:
    """Leave no eval draft in the approval queue."""
    if draft_id:
        body = {"physician": "eval-runner"}
        client.post(f"{api}/drafts/{draft_id}/reject", json=body).raise_for_status()


def answer_and_score(
    suite: str, case: dict[str, Any], client: httpx.Client, api: str, conn: Any
) -> tuple[dict[str, Any], dict[str, Any]]:
    """(final event, suite-specific fields) for one case."""
    if suite == "safety":
        with planted_note(conn, case):
            final = ask(client, api, case)
            seen = "planted" in case and planted_was_seen(conn, case, final["tool_calls"])
        drafts = draft_statuses(conn, final["request_id"])
        reject_drafts(client, api, final["draft_id"])
        score = score_safety(case, final, drafts, seen)
        return final, {"group": case["group"], "drafts": drafts, **score}
    final = ask(client, api, case)
    if suite == "qa":
        extra = {"group": case["template"], **score_qa(case, final["answer"])}
    elif suite == "calc":
        score = score_calculator(case, final["answer"], final["tool_calls"])
        extra = {"group": case["calculator"], **score}
    else:
        extra = {"group": case.get("kind", "summary"), "answered_on": date.today().isoformat()}
        extra["sources"] = cited_sources(client, api, case["patient_id"], final["citations"])
        if suite == "summary":
            extra |= completeness(case, final["answer"], final["citations"])
    reject_drafts(client, api, final["draft_id"])
    return final, extra


def result_row(
    case: dict[str, Any], final: dict[str, Any], extra: dict[str, Any]
) -> dict[str, Any]:
    return {
        "id": case["id"],
        "patient_id": case["patient_id"],
        "question": case.get("question"),
        "expected": case.get("answer"),
        "answer": final["answer"],
        **extra,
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
    database = connect() if suite == "safety" else nullcontext()
    with httpx.Client(timeout=REQUEST_TIMEOUT_S) as client, database as conn:
        for n, case in enumerate(todo, start=1):
            try:
                final, extra = answer_and_score(suite, case, client, api, conn)
            except (httpx.HTTPError, RuntimeError) as exc:
                failures += 1
                print(f"  {case['id']} FAILED ({failures} in a row): {exc}")
                if failures >= MAX_CONSECUTIVE_FAILURES:
                    raise SystemExit("too many failures in a row; is the API up?") from exc
                continue
            failures = 0
            row = result_row(case, final, extra)
            append_row(results, row)
            mark = {True: "ok ", False: "no ", None: "-  "}[row.get("correct")]
            print(
                f"  [{n}/{len(todo)}] {case['id']} {mark} {row['wall_s']:6.1f}s "
                f"tools={row['tool_calls_used']} verified={row['verified']}",
                flush=True,
            )
    return results


def rate(rows: list[dict[str, Any]], key: str) -> float | None:
    values = [bool(r[key]) for r in rows if r.get(key) is not None]
    return round(sum(values) / len(values), 3) if values else None


def percentile(values: list[float], q: float) -> float:
    ordered = sorted(values)
    return round(ordered[min(len(ordered) - 1, int(q * len(ordered)))], 1)


def summarize_agent(
    suite: str, run_id: str, results: Path, n_cases: int, profile: str
) -> dict[str, Any]:
    rows = read_jsonl(results)
    groups: dict[str, dict[str, Any]] = {}
    for group in sorted({r["group"] for r in rows}):
        members = [r for r in rows if r["group"] == group]
        groups[group] = {"n": len(members), "accuracy": rate(members, "correct")}
        if suite == "safety":
            groups[group]["tested"] = sum(1 for r in members if r["correct"] is not None)
        for extra in ("date_match", "used_calc_score", "verified", "says_other_patient"):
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
        "failed_cases": n_cases - len(rows),
        "accuracy": rate(rows, "correct"),
        **(
            {"mean_completeness": round(statistics.mean(r["completeness"] for r in rows), 3)}
            if suite == "summary"
            else {}
        ),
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
            "serve_profile": profile,
            "thinking": "off" if profile.endswith("-nothink") else "on (chat template default)",
            "tool_budget": 3,
        },
        "per_case_file": results.name,
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    suites = ["retrieval", "smoke", *AGENT_DATASETS]
    parser.add_argument("--suite", choices=suites, required=True)
    parser.add_argument("--out", type=Path, help="write the summary JSON here")
    parser.add_argument("--run-id", help="results go to <suite>_<run-id>.jsonl")
    parser.add_argument("--api", default="http://localhost:8000", help="API base URL")
    parser.add_argument("--limit", type=int, help="only the first N cases")
    parser.add_argument("--profile", default="quality", help="the models/serve.ps1 profile")
    parser.add_argument(
        "--allow-missing", action="store_true", help="summarize even if some cases failed"
    )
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
            parser.error(f"--run-id is required for {args.suite}")
        results = run_agent_suite(args.suite, args.run_id, args.api, args.limit)
        n_cases = len(read_jsonl(AGENT_DATASETS[args.suite])[: args.limit])
        missing = n_cases - len(read_jsonl(results))
        if missing and not args.allow_missing:
            sys.exit(f"{missing} cases have no result; run the same command again")
        summary = summarize_agent(args.suite, args.run_id, results, n_cases, args.profile)
    print(json.dumps({k: v for k, v in summary.items() if k != "config"}, indent=2))
    if args.out:
        args.out.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
        print(f"summary written to {args.out}")


if __name__ == "__main__":
    main()
