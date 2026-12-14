# Parking lot

Ideas and open questions for later milestones. Not in the code yet.

- **M3: container access to llama-server.** `serve.ps1` binds to the default 127.0.0.1. Containers that call `host.docker.internal:8080` will probably need llama-server bound to a non-loopback address (`--host`) plus a Windows firewall rule limited to the Docker/WSL subnet. Decide this when the agent first calls the model from a container.
- **M3: guideline corpus.** Load USPSTF and CDC guidelines into `data/guidelines/` and `chunks` (`source_type = 'guideline'`, `patient_id` null). Unscoped `guideline_search` can use an HNSW index, which patient-scoped chart search doesn't need.
- **M3: migration runner.** Migrations only run on an empty volume (`docker-entrypoint-initdb.d`). The drafts table in M3 is the second schema change, so add a small runner that records applied files.
- **M3: eval harness.** Decide whether the model-graded suites move to Inspect or promptfoo, or stay in `evals/run.py`.
- **M5: retrieval experiments.** The baseline misses clinical synonyms ("a test of coughed-up phlegm" never finds "sputum examination"). Try a medical-domain embedding model, a reranker, chunk size, and vector-only vs full-text-only vs hybrid. On the current lay-wording set, vector-only already beats hybrid (recall@10 0.84 vs 0.76).
- **M5: clinical-wording retrieval set.** The current questions share no words with the notes by design, so they penalize keyword search. Add a second set phrased the way the agent will query ("acute bronchitis", "lisinopril"), and decide hybrid vs vector-only on both sets.
- **De-identification: insurer names.** Presidio tags insurer names in Social History ("Medicare", "Aetna") as `<LOCATION>`. They aren't identifiers, so the redaction is harmless but unnecessary. Add an allow list if Social History ever matters for retrieval.
- **M5: faster embedding.** bge-small on the CPU embedded 37k chunks at about 30 per second (20 minutes). Try larger batches, multiple threads, or a quantized ONNX model before scaling the patient count.
- **Data quirk.** Some "not on the problem list" questions ask about conditions that don't apply to the patient's sex (a pregnancy disorder for a male patient). They're correct but too easy. Filter the candidate disorders by sex if the Q&A pass rate looks inflated.
