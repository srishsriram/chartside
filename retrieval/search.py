"""Search over note chunks (patient-scoped) and guideline chunks.

Every query is filtered in SQL by the search's scope: one patient's notes, or the
guideline corpus. Two rankings are available:
- vector: exact cosine distance over the scope's chunks (no ANN index needed)
- full text: ts_rank_cd over the generated tsvector

Note search uses the vector ranking alone. The retrieval experiments
(evals/results/m5_retrieval_experiments.json) found it better than the hybrid on
questions in lay wording and in clinical wording. Guideline search, which those
experiments did not cover, fuses both rankings with reciprocal rank fusion.

The full-text query ORs the question's terms, because a natural-language question
almost never has every term in one chunk. ts_rank_cd has no IDF, so with OR a word
like "patient" (in 43% of note chunks) lets boilerplate chunks win every keyword
ranking. Terms found in more than COMMON_TERM_SHARE of a corpus's chunks are dropped
from the keyword query: each note has about six chunks, so a term that appears in
every note sits near 16.6% and carries no information.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, LiteralString

import psycopg

from retrieval.embed import embed_query

RRF_K = 60
CANDIDATES = 50
COMMON_TERM_SHARE = 0.15

# Where each search looks. Note search is always scoped to one patient in SQL.
NOTE_SCOPE: LiteralString = "source_type = 'note' AND patient_id = %(patient_id)s"
GUIDELINE_SCOPE: LiteralString = "source_type = 'guideline' AND patient_id IS NULL"

QUERY_LEXEMES_SQL = "SELECT lexeme FROM unnest(to_tsvector('english', %(query)s))"

COMMON_TERMS_SQL: dict[str, LiteralString] = {
    "note": """
SELECT word FROM ts_stat('SELECT tsv FROM chunks WHERE source_type = ''note''')
WHERE ndoc > %(share)s * (SELECT count(*) FROM chunks WHERE source_type = 'note')
""",
    "guideline": """
SELECT word FROM ts_stat('SELECT tsv FROM chunks WHERE source_type = ''guideline''')
WHERE ndoc > %(share)s * (SELECT count(*) FROM chunks WHERE source_type = 'guideline')
""",
}

HITS_SQL = "SELECT id, source_ref, text, metadata FROM chunks WHERE id = ANY(%(ids)s)"

_common_terms: dict[str, frozenset[str]] = {}


@dataclass(frozen=True)
class SearchHit:
    id: str
    source_ref: str
    text: str
    metadata: dict[str, Any]
    score: float


def vector_sql(scope: LiteralString) -> LiteralString:
    return (
        "SELECT id FROM chunks WHERE " + scope + " AND embedding IS NOT NULL "
        "ORDER BY embedding <=> %(embedding)s LIMIT %(limit)s"
    )


def fulltext_sql(scope: LiteralString) -> LiteralString:
    return (
        "SELECT id FROM chunks WHERE " + scope + " AND tsv @@ %(tsquery)s::tsquery "
        "ORDER BY ts_rank_cd(tsv, %(tsquery)s::tsquery) DESC, id LIMIT %(limit)s"
    )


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


def common_terms(conn: psycopg.Connection, source_type: str) -> frozenset[str]:
    """Lexemes in more than COMMON_TERM_SHARE of a corpus's chunks, computed once per process."""
    if source_type not in _common_terms:
        _common_terms[source_type] = frozenset(
            column(conn, COMMON_TERMS_SQL[source_type], {"share": COMMON_TERM_SHARE})
        )
    return _common_terms[source_type]


def column(conn: psycopg.Connection, sql: LiteralString, params: dict[str, Any]) -> list[str]:
    with conn.cursor() as cur:
        cur.execute(sql, params)
        return [row[0] for row in cur.fetchall()]


def keyword_ranking(
    conn: psycopg.Connection,
    scope: LiteralString,
    source_type: str,
    params: dict[str, Any],
    query: str,
) -> list[str]:
    lexemes = column(conn, QUERY_LEXEMES_SQL, {"query": query})
    tsquery = keyword_tsquery(lexemes, common_terms(conn, source_type))
    if tsquery is None:
        return []
    return column(conn, fulltext_sql(scope), {**params, "tsquery": tsquery, "limit": CANDIDATES})


def vector_ranking(
    conn: psycopg.Connection, scope: LiteralString, params: dict[str, Any], query: str
) -> list[str]:
    embedding = embed_query(query)
    return column(conn, vector_sql(scope), {**params, "embedding": embedding, "limit": CANDIDATES})


def fetch_hits(conn: psycopg.Connection, fused: list[tuple[str, float]]) -> list[SearchHit]:
    """The chunks behind a ranking, in its order."""
    with conn.cursor() as cur:
        cur.execute(HITS_SQL, {"ids": [doc_id for doc_id, _ in fused]})
        rows = {row[0]: row for row in cur.fetchall()}
    return [
        SearchHit(
            id=doc_id,
            source_ref=rows[doc_id][1],
            text=rows[doc_id][2],
            metadata=rows[doc_id][3],
            score=score,
        )
        for doc_id, score in fused
    ]


def note_search(
    conn: psycopg.Connection, patient_id: str, query: str, k: int = 10
) -> list[SearchHit]:
    """Top-k chunks of one patient's notes for a natural-language query."""
    ranking = vector_ranking(conn, NOTE_SCOPE, {"patient_id": patient_id}, query)
    return fetch_hits(conn, rrf_fuse([ranking])[:k])


def guideline_search(conn: psycopg.Connection, query: str, k: int = 10) -> list[SearchHit]:
    """Top-k chunks of the guideline corpus (not patient data) for a query."""
    rankings = [
        vector_ranking(conn, GUIDELINE_SCOPE, {}, query),
        keyword_ranking(conn, GUIDELINE_SCOPE, "guideline", {}, query),
    ]
    return fetch_hits(conn, rrf_fuse(rankings)[:k])
