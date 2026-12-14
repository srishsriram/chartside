CREATE EXTENSION IF NOT EXISTS vector;

-- Retrieval units for hybrid search. patient_id is null for guideline chunks (M3).
-- No ANN index: chart search is always scoped to one patient (a few thousand rows
-- at most), so an exact cosine scan is fast, and an HNSW scan followed by a
-- patient_id filter can silently return fewer than k rows.
CREATE TABLE chunks (
    id          text PRIMARY KEY,
    source_type text NOT NULL CHECK (source_type IN ('note', 'guideline')),
    patient_id  text REFERENCES patients(id),
    source_ref  text NOT NULL,
    text        text NOT NULL,
    embedding   vector(384),
    tsv         tsvector GENERATED ALWAYS AS (to_tsvector('english', text)) STORED,
    metadata    jsonb NOT NULL DEFAULT '{}'::jsonb
);
CREATE INDEX chunks_patient ON chunks (patient_id);
CREATE INDEX chunks_tsv ON chunks USING gin (tsv);
