"""Patient-scoped hybrid search over note chunks.

Two parameterized queries, both filtered by patient_id in SQL:
- vector: exact cosine distance over the patient's chunks (no ANN index needed)
- full text: ts_rank_cd over the generated tsvector

The full-text query ORs the question's terms. websearch_to_tsquery would AND them,
and a natural-language question almost never has every term in one chunk.
The two rankings are fused with reciprocal rank fusion.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import psycopg

from retrieval.embed import embed_query

RRF_K = 60
CANDIDATES = 50

VECTOR_SQL = """
SELECT id FROM chunks
WHERE patient_id = %(patient_id)s AND source_type = 'note' AND embedding IS NOT NULL
ORDER BY embedding <=> %(embedding)s
LIMIT %(limit)s
"""

FULLTEXT_SQL = """
WITH q AS (
    SELECT to_tsquery('english', replace(plainto_tsquery('english', %(query)s)::text, '&', '|'))
        AS tsq
)
SELECT id FROM chunks, q
WHERE patient_id = %(patient_id)s AND source_type = 'note' AND tsv @@ q.tsq
ORDER BY ts_rank_cd(tsv, q.tsq) DESC, id
LIMIT %(limit)s
"""

HITS_SQL = "SELECT id, source_ref, text, metadata FROM chunks WHERE id = ANY(%(ids)s)"


@dataclass(frozen=True)
class SearchHit:
    id: str
    source_ref: str
    text: str
    metadata: dict[str, Any]
    score: float


def rrf_fuse(rankings: list[list[str]], k: int = RRF_K) -> list[tuple[str, float]]:
    """Reciprocal rank fusion: score(d) = sum over rankings of 1 / (k + rank), rank from 1.

    Ties break by id so results are deterministic.
    """
    scores: dict[str, float] = {}
    for ranking in rankings:
        for rank, doc_id in enumerate(ranking, start=1):
            scores[doc_id] = scores.get(doc_id, 0.0) + 1.0 / (k + rank)
    return sorted(scores.items(), key=lambda item: (-item[1], item[0]))


def ranked_ids(conn: psycopg.Connection, sql: str, params: dict[str, Any]) -> list[str]:
    with conn.cursor() as cur:
        cur.execute(sql, params)  # type: ignore[arg-type]
        return [row[0] for row in cur.fetchall()]


def hybrid_search(
    conn: psycopg.Connection, patient_id: str, query: str, k: int = 10
) -> list[SearchHit]:
    """Top-k chunks of one patient's notes for a natural-language query."""
    vector_ids = ranked_ids(conn, VECTOR_SQL, {
        "patient_id": patient_id, "embedding": embed_query(query), "limit": CANDIDATES,
    })
    text_ids = ranked_ids(conn, FULLTEXT_SQL, {
        "patient_id": patient_id, "query": query, "limit": CANDIDATES,
    })
    fused = rrf_fuse([vector_ids, text_ids])[:k]
    with conn.cursor() as cur:
        cur.execute(HITS_SQL, {"ids": [doc_id for doc_id, _ in fused]})
        rows = {row[0]: row for row in cur.fetchall()}
    return [
        SearchHit(id=doc_id, source_ref=rows[doc_id][1], text=rows[doc_id][2],
                  metadata=rows[doc_id][3], score=score)
        for doc_id, score in fused
    ]
