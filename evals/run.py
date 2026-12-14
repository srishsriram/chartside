"""Eval runner. M2 has one suite: retrieval (no LLM).

    uv run --env-file .env python -m evals.run --suite retrieval

A chunk is relevant to a question when it comes from one of the question's
relevant notes, is in the relevant section, and mentions one of the concept's
patterns. recall@k is the share of questions with at least one relevant chunk in
the top k; MRR uses the rank of the first relevant chunk in the top 10.
"""

from __future__ import annotations

import argparse
import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from ingestion.chunking import MAX_WORDS, OVERLAP_WORDS
from ingestion.db import connect
from retrieval.embed import EMBEDDING_MODEL
from retrieval.search import CANDIDATES, RRF_K, SearchHit, hybrid_search

EVALS = Path(__file__).resolve().parent
DATASET = EVALS / "datasets" / "retrieval.jsonl"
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
            out.write(json.dumps({
                "id": q["id"], "kind": q["kind"], "rank": rank,
                "top": [{"id": h.id, "score": round(h.score, 5)} for h in hits],
            }) + "\n")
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


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--suite", choices=["retrieval"], required=True)
    parser.add_argument("--out", type=Path, help="write the summary JSON here")
    args = parser.parse_args()
    summary = run_retrieval()
    print(json.dumps({k: v for k, v in summary.items() if k != "config"}, indent=2))
    if args.out:
        args.out.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
        print(f"summary written to {args.out}")


if __name__ == "__main__":
    main()
