import dagster as dg

from ingestion.assets import (
    chunks,
    deidentified_notes,
    embeddings,
    fhir_tables,
    guideline_chunks,
    patient_names,
    synthea_bundles,
)

defs = dg.Definitions(
    assets=[
        synthea_bundles,
        fhir_tables,
        patient_names,
        deidentified_notes,
        chunks,
        embeddings,
        guideline_chunks,
    ],
)
