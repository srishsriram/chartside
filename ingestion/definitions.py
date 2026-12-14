import dagster as dg

from ingestion.assets import (
    chunks,
    deidentified_notes,
    embeddings,
    fhir_tables,
    guideline_chunks,
    synthea_bundles,
)

defs = dg.Definitions(
    assets=[synthea_bundles, fhir_tables, deidentified_notes, chunks, embeddings, guideline_chunks],
)
