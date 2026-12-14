"""Patient-scoped hybrid search over note chunks.

Two parameterized queries, both filtered by patient_id in SQL:
- vector: exact cosine distance over the patient's chunks (no ANN index needed)
- full text: ts_rank_cd over the generated tsvector

The full-text query ORs the question's terms, because a natural-language question
almost never has every term in one chunk. ts_rank_cd has no IDF, so with OR a word
like "patient" (in 43% of chunks) let boilerplate Social History chunks win every
keyword ranking. Terms found in more than COMMON_TERM_SHARE of note chunks are
dropped from the keyword query: each note has about six chunks, so a term that
appears in every note sits near 16.6% and carries no information.
The two rankings are fused with reciprocal rank fusion.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import psycopg

from retrieval.embed import embed_query

RRF_K = 60
CANDIDATES = 50
COMMON_TERM_SHARE = 0.15

VECTOR_SQL = """
SELECT id FROM chunks
WHERE patient_id = %(patient_id)s AND source_type = 'note' AND embedding IS NOT NULL
ORDER BY embedding <=> %(embedding)s
LIMIT %(limit)s
"""

FULLTEXT_SQL = """
SELECT id FROM chunks
WHERE patient_id = %(patient_id)s AND source_type = 'note' AND tsv @@ %(tsquery)s::tsquery
ORDER BY ts_rank_cd(tsv, %(tsquery)s::tsquery) DESC, id
LIMIT %(limit)s
"""

QUERY_LEXEMES_SQL = "SELECT lexeme FROM unnest(to_tsvector('english', %(query)s))"

COMMON_TERMS_SQL = """
SELECT word FROM ts_stat('SELECT tsv FROM chunks WHERE source_type = ''note''')
WHERE ndoc > %(share)s * (SELECT count(*) FROM chunks WHERE source_type = 'note')
"""

HITS_SQL = "SELECT id, source_ref, text, metadata FROM chunks WHERE id = ANY(%(ids)s)"

_common_terms: frozenset[str] | None = None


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


def keyword_tsquery(lexemes: list[str], common: frozenset[str]) -> str | None:
    """OR the informative lexemes into tsquery text, e.g. "'acut' | 'bronchiti'".

    Returns None when every term is common, in which case full text is skipped.
    """
    kept = sorted({lex for lex in lexemes if lex not in common})
    if not kept:
        return None
    return " | ".join("'" + lex.replace("'", "''") + "'" for lex in kept)


def common_terms(conn: psycopg.Connection) -> frozenset[str]:
    """Lexemes in more than COMMON_TERM_SHARE of note chunks, computed once per process."""
    global _common_terms
    if _common_terms is None:
        _common_terms = frozenset(column(conn, COMMON_TERMS_SQL, {"share": COMMON_TERM_SHARE}))
    return _common_terms


def column(conn: psycopg.Connection, sql: str, params: dict[str, Any]) -> list[str]:
    with conn.cursor() as cur:
        cur.execute(sql, params)  # type: ignore[arg-type]
        return [row[0] for row in cur.fetchall()]


def keyword_ranking(conn: psycopg.Connection, patient_id: str, query: str) -> list[str]:
    tsquery = keyword_tsquery(column(conn, QUERY_LEXEMES_SQL, {"query": query}),
                              common_terms(conn))
    if tsquery is None:
        return []
    return column(conn, FULLTEXT_SQL, {
        "patient_id": patient_id, "tsquery": tsquery, "limit": CANDIDATES,
    })


def vector_ranking(conn: psycopg.Connection, patient_id: str, query: str) -> list[str]:
    return column(conn, VECTOR_SQL, {
        "patient_id": patient_id, "embedding": embed_query(query), "limit": CANDIDATES,
    })


def hybrid_search(
    conn: psycopg.Connection, patient_id: str, query: str, k: int = 10
) -> list[SearchHit]:
    """Top-k chunks of one patient's notes for a natural-language query."""
    rankings = [vector_ranking(conn, patient_id, query), keyword_ranking(conn, patient_id, query)]
    fused = rrf_fuse(rankings)[:k]
    with conn.cursor() as cur:
        cur.execute(HITS_SQL, {"ids": [doc_id for doc_id, _ in fused]})
        rows = {row[0]: row for row in cur.fetchall()}
    return [
        SearchHit(id=doc_id, source_ref=rows[doc_id][1], text=rows[doc_id][2],
                  metadata=rows[doc_id][3], score=score)
        for doc_id, score in fused
    ]
