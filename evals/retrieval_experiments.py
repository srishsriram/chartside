"""M5 retrieval experiments, one variable at a time.

    uv run --env-file .env python -m evals.retrieval_experiments

1. ranking: hybrid (the M2 default), vector only, full text only
2. chunk size: 200/40 words (the default), 100/20, 400/80
3. reranker: none (the default), a small cross-encoder over the top 30, on the CPU

Each experiment starts from the previous one's winner. The rule was fixed before the
first run: a challenger replaces the default only if recall@5, averaged over the lay and
clinical question sets, rises by at least MIN_GAIN and neither set drops by more than
MAX_DROP. Recall@5, because chart_search returns five chunks.

Other chunk sizes live in a temporary Postgres schema with its own `chunks` table, picked
up through search_path, so the live chunks are never touched. Those schemas are scratch
space, not part of the app's schema, so they are not migrations.
"""

from __future__ import annotations

import json
import statistics
import time
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import asdict, dataclass, replace
from datetime import UTC, datetime
from typing import Any

import psycopg
from fastembed.rerank.cross_encoder import TextCrossEncoder
from psycopg import sql
from psycopg.types.json import Jsonb

from evals.run import EVALS, RESULTS, TOP_K, first_relevant_rank, read_jsonl, summarize
from ingestion.chunking import chunk_note, leading_date
from ingestion.db import connect
from retrieval import search
from retrieval.embed import EMBEDDING_MODEL, embed_passages
from retrieval.search import NOTE_SCOPE, SearchHit, keyword_ranking, rrf_fuse, vector_ranking

OUT = RESULTS / "m5_retrieval_experiments.json"
DATASETS = {
    "lay": EVALS / "datasets" / "retrieval.jsonl",
    "clinical": EVALS / "datasets" / "retrieval_clinical.jsonl",
}
RERANKER = "Xenova/ms-marco-MiniLM-L-6-v2"
RERANK_TOP = 30
MIN_GAIN = 0.05
MAX_DROP = 0.03


@dataclass(frozen=True)
class Config:
    ranking: str = "hybrid"
    words: int = 200
    overlap: int = 40
    reranker: str | None = None


DEFAULT = Config()


def note_chunk_rows(
    conn: psycopg.Connection, config: Config
) -> Iterator[tuple[str, str, str, str, Jsonb]]:
    """(id, patient, note, text, metadata) for every note, chunked at the config's size."""
    notes = conn.execute(
        "SELECT id, patient_id, to_char(note_date, 'YYYY-MM-DD'), text_deid "
        "FROM public.document_references ORDER BY id"
    ).fetchall()
    for note_id, patient_id, utc_date, text in notes:
        note_date = leading_date(text) or utc_date
        for chunk in chunk_note(note_id, note_date, text, config.words, config.overlap):
            yield chunk.id, patient_id, note_id, chunk.text, Jsonb(chunk.metadata)


def build_schema(conn: psycopg.Connection, schema: str, config: Config) -> None:
    """A copy of the chunks table at another chunk size. Text the live table already
    embedded (most sections are far below any size tested) keeps its embedding."""
    name = sql.Identifier(schema)
    conn.execute(sql.SQL("DROP SCHEMA IF EXISTS {} CASCADE").format(name))
    conn.execute(sql.SQL("CREATE SCHEMA {}").format(name))
    conn.execute(
        sql.SQL("CREATE TABLE {}.chunks (LIKE public.chunks INCLUDING ALL)").format(name)
    )
    copy_sql = sql.SQL(
        "COPY {}.chunks (id, source_type, patient_id, source_ref, text, metadata) FROM STDIN"
    ).format(name)
    rows = list(note_chunk_rows(conn, config))
    with conn.cursor() as cur, cur.copy(copy_sql) as copy:
        for chunk_id, patient_id, note_id, text, metadata in rows:
            copy.write_row((chunk_id, "note", patient_id, note_id, text, metadata))
    conn.execute(
        sql.SQL(
            "UPDATE {}.chunks c SET embedding = p.embedding FROM "
            "(SELECT DISTINCT ON (text) text, embedding FROM public.chunks) p "
            "WHERE p.text = c.text"
        ).format(name)
    )
    missing = conn.execute(
        sql.SQL("SELECT DISTINCT text FROM {}.chunks WHERE embedding IS NULL").format(name)
    ).fetchall()
    texts = [row[0] for row in missing]
    print(f"  {schema}: {len(rows)} chunks, {len(texts)} texts to embed", flush=True)
    conn.execute(sql.SQL("CREATE INDEX ON {}.chunks (md5(text))").format(name))
    update = sql.SQL(
        "UPDATE {}.chunks SET embedding = %s WHERE md5(text) = md5(%s) AND text = %s"
    ).format(name)
    with conn.cursor() as cur:
        for text, vector in zip(texts, embed_passages(texts), strict=True):
            cur.execute(update, (vector, text, text))
    conn.execute(sql.SQL("ANALYZE {}.chunks").format(name))


@contextmanager
def chunks_at(conn: psycopg.Connection, config: Config) -> Iterator[int]:
    """Point searches at chunks of the config's size; yields how many there are."""
    live = (config.words, config.overlap) == (DEFAULT.words, DEFAULT.overlap)
    schema = f"exp_w{config.words}"
    try:
        if not live:
            exists = conn.execute("SELECT to_regnamespace(%s)", (schema,)).fetchone()
            if exists is None or exists[0] is None:
                build_schema(conn, schema, config)
                conn.commit()
            conn.execute(sql.SQL("SET search_path = {}, public").format(sql.Identifier(schema)))
        search._common_terms.clear()  # computed per corpus, cached per process
        row = conn.execute("SELECT count(*) FROM chunks WHERE source_type = 'note'").fetchone()
        assert row is not None
        yield row[0]
    finally:
        conn.execute("RESET search_path")
        search._common_terms.clear()


def ranked_ids(conn: psycopg.Connection, config: Config, patient_id: str, query: str) -> list[str]:
    params = {"patient_id": patient_id}
    rankings: list[list[str]] = []
    if config.ranking in ("hybrid", "vector"):
        rankings.append(vector_ranking(conn, NOTE_SCOPE, params, query))
    if config.ranking in ("hybrid", "fulltext"):
        rankings.append(keyword_ranking(conn, NOTE_SCOPE, "note", params, query))
    return [doc_id for doc_id, _ in rrf_fuse(rankings)]


def fetch_hits(conn: psycopg.Connection, ids: list[str]) -> list[SearchHit]:
    with conn.cursor() as cur:
        cur.execute(search.HITS_SQL, {"ids": ids})
        rows = {row[0]: row for row in cur.fetchall()}
    return [SearchHit(i, rows[i][1], rows[i][2], rows[i][3], 0.0) for i in ids]


def top_hits(
    conn: psycopg.Connection,
    config: Config,
    reranker: TextCrossEncoder | None,
    patient_id: str,
    query: str,
) -> list[SearchHit]:
    ids = ranked_ids(conn, config, patient_id, query)
    if reranker is None:
        return fetch_hits(conn, ids[:TOP_K])
    hits = fetch_hits(conn, ids[:RERANK_TOP])
    scores = list(reranker.rerank(query, [hit.text for hit in hits]))
    order = sorted(range(len(hits)), key=lambda i: -scores[i])
    return [hits[i] for i in order[:TOP_K]]


def evaluate(conn: psycopg.Connection, config: Config) -> dict[str, Any]:
    reranker = TextCrossEncoder(config.reranker) if config.reranker else None
    result: dict[str, Any] = {"config": asdict(config)}
    with chunks_at(conn, config) as n_chunks:
        result["note_chunks"] = n_chunks
        for name, path in DATASETS.items():
            questions = read_jsonl(path)
            top_hits(conn, config, reranker, questions[0]["patient_id"], "warm up")
            ranks: list[int | None] = []
            times: list[float] = []
            for q in questions:
                started = time.perf_counter()
                hits = top_hits(conn, config, reranker, q["patient_id"], q["question"])
                times.append((time.perf_counter() - started) * 1000)
                ranks.append(first_relevant_rank(hits, q["relevant"]))
            metrics = {k: round(v, 3) for k, v in summarize(ranks).items()}
            p50 = round(statistics.median(times), 1)
            result[name] = {"n": len(questions), **metrics, "p50_ms": p50}
    result["mean_recall@5"] = round(statistics.mean(result[d]["recall@5"] for d in DATASETS), 3)
    print(
        f"  {config}\n    "
        + "  ".join(f"{d}: {result[d]}" for d in DATASETS)
        + f"  mean recall@5 {result['mean_recall@5']}",
        flush=True,
    )
    return result


def beats(challenger: dict[str, Any], incumbent: dict[str, Any]) -> bool:
    gain = challenger["mean_recall@5"] - incumbent["mean_recall@5"]
    worst = min(challenger[d]["recall@5"] - incumbent[d]["recall@5"] for d in DATASETS)
    # Rounded: 0.65 - 0.60 is a hair under 0.05 in floating point.
    return round(gain, 3) >= MIN_GAIN and round(worst, 3) >= -MAX_DROP


def run_experiment(
    conn: psycopg.Connection, name: str, incumbent: dict[str, Any], challengers: list[Config]
) -> tuple[dict[str, Any], dict[str, Any]]:
    """(record, winner): the best challenger that passes the rule, else the incumbent."""
    print(f"experiment: {name}", flush=True)
    results = [evaluate(conn, config) for config in challengers]
    passing = [r for r in results if beats(r, incumbent)]
    winner = max(passing, key=lambda r: r["mean_recall@5"], default=incumbent)
    record = {"experiment": name, "runs": [incumbent, *results], "winner": winner["config"]}
    return record, winner


def main() -> None:
    with connect() as conn:
        baseline = evaluate(conn, DEFAULT)
        ranking, best = run_experiment(
            conn, "ranking", baseline, [Config(ranking="vector"), Config(ranking="fulltext")]
        )
        current = Config(**best["config"])
        sizes = [replace(current, words=100, overlap=20), replace(current, words=400, overlap=80)]
        chunk_size, best = run_experiment(conn, "chunk size", best, sizes)
        current = Config(**best["config"])
        rerank, best = run_experiment(
            conn, "reranker", best, [replace(current, reranker=RERANKER)]
        )
        for config in sizes:
            schema = sql.Identifier(f"exp_w{config.words}")
            conn.execute(sql.SQL("DROP SCHEMA IF EXISTS {} CASCADE").format(schema))
    summary = {
        "suite": "retrieval_experiments",
        "timestamp": datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ"),
        "embedding_model": EMBEDDING_MODEL,
        "rerank_top": RERANK_TOP,
        "rule": f"mean recall@5 over both sets up by >= {MIN_GAIN}, "
        f"neither set down by more than {MAX_DROP}",
        "before": baseline,
        "after": best,
        "experiments": [ranking, chunk_size, rerank],
    }
    OUT.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(f"default {baseline['config']}\nwinner  {best['config']}\nwritten to {OUT}")


if __name__ == "__main__":
    main()
