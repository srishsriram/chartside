"""Dagster ingestion assets, in order: load -> flatten -> de-identify -> chunk -> embed.

Each asset is a full refresh of its tables, so re-materializing is safe. Data moves
between assets through Postgres, not through Dagster IO managers.

No `from __future__ import annotations` here: Dagster reads the `context`
annotation at definition time and rejects string annotations.
"""

import json
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import dagster as dg
from psycopg import sql
from psycopg.types.json import Jsonb

from ingestion.chunking import (
    MAX_WORDS,
    OVERLAP_WORDS,
    chunk_guideline,
    chunk_note,
    leading_date,
)
from ingestion.db import connect
from ingestion.deid import deidentify
from ingestion.fhir import (
    TABLE_COLUMNS,
    display_name,
    flatten_bundle,
    patient_name_tokens,
    resources_by_type,
)
from retrieval.embed import EMBEDDING_MODEL, embed_passages

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
RAW_FHIR_DIR = DATA_DIR / "raw" / "fhir"
GUIDELINES_DIR = DATA_DIR / "guidelines"
FHIR_TABLES = [
    "document_references", "medication_requests", "observations",
    "conditions", "encounters", "patients",
]
EMBED_BATCH = 512


def bundle_paths() -> list[Path]:
    return sorted(RAW_FHIR_DIR.glob("*.json"))


def read_bundle(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


@dg.asset
def synthea_bundles() -> dg.MaterializeResult:
    """Synthea FHIR patient bundles in data/raw/fhir/ (from data/generate_synthea.ps1)."""
    paths = bundle_paths()
    if not paths:
        raise dg.Failure(f"No bundles in {RAW_FHIR_DIR}. Run data/generate_synthea.ps1 first.")
    return dg.MaterializeResult(metadata={"bundles": len(paths)})


@dg.asset(deps=[synthea_bundles])
def fhir_tables() -> dg.MaterializeResult:
    """Patients, encounters, conditions, observations, medication requests and notes."""
    counts = dict.fromkeys(TABLE_COLUMNS, 0)
    with connect() as conn, conn.cursor() as cur:
        tables = sql.SQL(", ").join(sql.Identifier(t) for t in [*FHIR_TABLES, "chunks"])
        cur.execute(sql.SQL("TRUNCATE {} CASCADE").format(tables))
        for path in bundle_paths():
            for table, rows in flatten_bundle(read_bundle(path)).items():
                copy_sql = sql.SQL("COPY {} ({}) FROM STDIN").format(
                    sql.Identifier(table),
                    sql.SQL(", ").join(sql.Identifier(c) for c in TABLE_COLUMNS[table]),
                )
                with cur.copy(copy_sql) as copy:
                    for row in rows:
                        copy.write_row(row)
                counts[table] += len(rows)
    return dg.MaterializeResult(metadata=counts)  # type: ignore[arg-type]


@dg.asset(deps=[fhir_tables])
def patient_names() -> dg.MaterializeResult:
    """Synthea's invented names, for the UI only.

    Its own asset, so names can be refreshed without reloading charts or re-embedding notes.
    """
    with connect() as conn, conn.cursor() as cur:
        patients = [resources_by_type(read_bundle(p))["Patient"][0] for p in bundle_paths()]
        cur.executemany(
            "UPDATE patients SET name = %s WHERE id = %s",
            [(display_name(patient), patient["id"]) for patient in patients],
        )
        cur.execute("SELECT count(*) FROM patients WHERE name IS NULL")
        missing = cur.fetchone()[0]  # type: ignore[index]
    if missing:
        raise dg.Failure(f"{missing} patients have no name")
    return dg.MaterializeResult(metadata={"named": len(patients)})


@dg.asset(deps=[fhir_tables])
def deidentified_notes(context: dg.AssetExecutionContext) -> dg.MaterializeResult:
    """Presidio over every note; writes document_references.text_deid."""
    redacted = 0
    with connect() as conn, conn.cursor() as cur:
        for i, path in enumerate(bundle_paths()):
            bundle = read_bundle(path)
            names = patient_name_tokens(bundle)
            patient_id = resources_by_type(bundle)["Patient"][0]["id"]
            cur.execute(
                "SELECT id, text FROM document_references WHERE patient_id = %s", (patient_id,)
            )
            updates = [(deidentify(text, names), note_id) for note_id, text in cur.fetchall()]
            cur.executemany(
                "UPDATE document_references SET text_deid = %s WHERE id = %s", updates
            )
            redacted += sum(1 for new, _ in updates if "<" in new)
            if (i + 1) % 10 == 0:
                context.log.info(f"de-identified notes for {i + 1} patients")
        cur.execute("SELECT count(*) FROM document_references WHERE text_deid IS NULL")
        missing = cur.fetchone()[0]  # type: ignore[index]
    if missing:
        raise dg.Failure(f"{missing} notes were not de-identified")
    return dg.MaterializeResult(metadata={"notes_with_redactions": redacted})


@dg.asset(deps=[deidentified_notes])
def chunks() -> dg.MaterializeResult:
    """Section-aware chunks of the de-identified notes (embeddings filled in next).

    Only note chunks are replaced; guideline chunks have their own asset.
    """
    total = 0
    with connect() as conn, conn.cursor() as cur:
        cur.execute("DELETE FROM chunks WHERE source_type = 'note'")
        cur.execute(
            "SELECT id, patient_id, encounter_id, to_char(note_date, 'YYYY-MM-DD'), text_deid "
            "FROM document_references ORDER BY patient_id, note_date"
        )
        notes = cur.fetchall()
        with cur.copy(
            "COPY chunks (id, source_type, patient_id, source_ref, text, metadata) FROM STDIN"
        ) as copy:
            for note_id, patient_id, encounter_id, utc_date, text in notes:
                # The note's own first line is its local date; the UTC date can be a day off.
                note_date = leading_date(text) or utc_date
                for chunk in chunk_note(note_id, note_date, text):
                    meta = {**chunk.metadata, "encounter_id": encounter_id}
                    copy.write_row(
                        (chunk.id, "note", patient_id, chunk.source_ref, chunk.text, Jsonb(meta))
                    )
                    total += 1
    return dg.MaterializeResult(metadata={
        "chunks": total, "notes": len(notes), "max_words": MAX_WORDS, "overlap": OVERLAP_WORDS,
    })


def batches(rows: list[tuple[str, str]], size: int) -> Iterator[list[tuple[str, str]]]:
    for start in range(0, len(rows), size):
        yield rows[start:start + size]


@dg.asset(deps=[chunks])
def embeddings(context: dg.AssetExecutionContext) -> dg.MaterializeResult:
    """bge-small-en-v1.5 embeddings for every chunk, on the CPU."""
    with connect() as conn, conn.cursor() as cur:
        cur.execute("SELECT id, text FROM chunks WHERE embedding IS NULL ORDER BY id")
        rows: list[tuple[str, str]] = cur.fetchall()
        done = 0
        for batch in batches(rows, EMBED_BATCH):
            vectors = embed_passages(text for _, text in batch)
            cur.executemany(
                "UPDATE chunks SET embedding = %s WHERE id = %s",
                [(vec, chunk_id) for vec, (chunk_id, _) in zip(vectors, batch, strict=True)],
            )
            conn.commit()
            done += len(batch)
            context.log.info(f"embedded {done}/{len(rows)} chunks")
    return dg.MaterializeResult(metadata={"embedded": done, "model": EMBEDDING_MODEL})


@dg.asset
def guideline_chunks(context: dg.AssetExecutionContext) -> dg.MaterializeResult:
    """Chunks and embeddings of the guideline corpus in data/guidelines/ (no patient_id).

    Independent of the note assets, so refreshing guidelines never re-embeds notes.
    """
    files = sorted(GUIDELINES_DIR.glob("*.md"))
    if not files:
        raise dg.Failure(f"no guideline files in {GUIDELINES_DIR}; run data/fetch_guidelines.py")
    all_chunks = [
        chunk for path in files
        for chunk in chunk_guideline(path.stem, path.read_text(encoding="utf-8"))
    ]
    vectors = embed_passages(chunk.text for chunk in all_chunks)
    with connect() as conn, conn.cursor() as cur:
        cur.execute("DELETE FROM chunks WHERE source_type = 'guideline'")
        cur.executemany(
            "INSERT INTO chunks (id, source_type, patient_id, source_ref, text, embedding, "
            "metadata) VALUES (%s, 'guideline', NULL, %s, %s, %s, %s)",
            [
                (chunk.id, chunk.source_ref, chunk.text, vector, Jsonb(chunk.metadata))
                for chunk, vector in zip(all_chunks, vectors, strict=True)
            ],
        )
    context.log.info(f"{len(all_chunks)} guideline chunks from {len(files)} files")
    return dg.MaterializeResult(metadata={"chunks": len(all_chunks), "files": len(files)})
