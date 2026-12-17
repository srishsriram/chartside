# Architecture: Local-First Physician Chart Assistant

A chart assistant for physicians that runs entirely on one workstation. It summarizes a patient's history, answers questions with citations back to the record or a public guideline, and drafts notes that a physician must approve before they are saved. No patient data leaves the machine.

This is a rebuild of an earlier physician tool (a Python script around a quantized medical Llama model). The rebuild keeps the original constraint, local inference on a workstation GPU, and adds retrieval, tool use, evaluation, observability and CI/CD.

All data is synthetic. Nothing in this repo comes from real patients.

## Direction: faxed referral packets

The chart assistant described below is built. The product direction is narrower: a local system in a specialty practice that turns a faxed referral packet (a PDF of 15 to 80 scanned pages) into a one-page brief, with every line linked to its source page. Pre-visit summaries of a practice's own chart are already built into the large EHRs; the outside records that arrive by fax are the gap. Cardiology is the working assumption until practices are interviewed.

So far only the test material exists (see "Referral packets" under Evaluation). Upload, page reading, the workflow, the brief and its UI are not designed yet and get their own plans.

## System overview

```mermaid
flowchart LR
  subgraph Ingestion["Ingestion (offline, Dagster)"]
    A[Synthea FHIR bundles<br/>+ clinical notes] --> B[Parse and flatten FHIR]
    G[Public guidelines<br/>USPSTF, CDC] --> C
    B --> C[De-identify, chunk, embed]
  end

  C --> D[(Postgres<br/>pgvector + full-text)]

  subgraph Runtime["Runtime (all local)"]
    U[Next.js UI<br/>citations, approval queue] --> API[FastAPI + LangGraph agent]
    API --> MCP[MCP tool server]
    MCP --> D
    API --> LLM[llama-server<br/>MedGemma 2 26B-A4B UD-Q4_K_XL]
  end

  subgraph Ops["Quality and ops"]
    E[Eval suite]
    T[OpenTelemetry → Langfuse]
    CI[GitHub Actions → GHCR, Helm]
  end

  API -.traces.-> T
  E -.runs against.-> API
```

## Hardware and model serving

| Item | Choice |
| --- | --- |
| GPU | NVIDIA RTX 3080 Ti, 12 GB VRAM |
| System RAM | 32 GB. The offloaded expert weights take ~13–14 GB, so WSL2 is capped at 8 GB in `.wslconfig` |
| Model | MedGemma 2 26B-A4B, UD-Q4_K_XL GGUF from `unsloth/medgemma-2-26B-A4B-it-GGUF`. unsloth publishes only its UD (Unsloth Dynamic) quants for MedGemma 2, with no plain Q4_K_M, Q6_K or Q8_0 files |
| Engine | llama.cpp `llama-server`, run natively on Windows for direct CUDA access. Use the official CUDA release zip (plus its cudart zip), pointed to by `LLAMA_SERVER` in `.env`. The winget `llama.cpp` package is a Vulkan build that also sees the Intel iGPU |
| Offload | Attention and shared layers plus the KV cache on GPU; MoE expert layers in system RAM via `--n-cpu-moe` |
| API | OpenAI-compatible `/v1/chat/completions` on `localhost:8080`; containers reach it at `host.docker.internal:8080` |

The model needs about 19 GiB at a 32K context, so it can't sit entirely on a 12 GB card. Only about 4B parameters are active per token, which is why expert offload stays usable.

Tuned command. `models/download.ps1` fetches the GGUF into `MODELS_DIR`, a folder outside the repo, and `models/serve.ps1 -Profile quality` runs:

```powershell
llama-server -m $env:MODELS_DIR\medgemma-2-26B-A4B-it-GGUF\medgemma-2-26B-A4B-it-UD-Q4_K_XL.gguf `
  -ngl 99 --n-cpu-moe 18 -c 16384 -fa on -ctk q8_0 -ctv q8_0 --jinja --port 8080 --load-mode none
```

`--load-mode none` turns off mmap. With mmap, Windows keeps the whole 15.9 GB GGUF resident, including the tensors already on the GPU, so RAM hit 93% and `--n-cpu-moe` stopped having any effect on it. Without mmap, RAM sits around 74% and prompt processing is about 20% faster. `--n-cpu-moe 18` leaves about 1.2 GB of VRAM headroom for the desktop. Numbers are in `evals/results/m1_baseline.json`.

`models/measure.ps1` sends one fixed prompt with `cache_prompt` off and prints prompt-processing and generation tok/s from the response `timings`.

### Comparison models (eval runs only, not served live)

- MedGemma 2 E4B at UD-Q4_K_XL, UD-Q6_K_XL and UD-Q8_K_XL (`unsloth/medgemma-2-E4B-it-GGUF`)
- MedGemma 2 26B-A4B with expert offload (the default)

Only one model is loaded at a time. Each comparison run swaps the model on `llama-server`.

### Design consequences of the offloaded model

1. **Generation is tens of tokens per second.** The UI streams every response.
2. **Long prompts are the bottleneck.** Never put a whole chart into the prompt. Retrieve only the FHIR resources and chunks the question needs. Trace prompt processing time and generation time separately.
3. **Agent loops stay shallow.** Every tool round trip costs a full generation. The budget is three tool calls per answer.
4. **Thinking mode is a config flag.** The eval suite runs with it on and off. It is on by default in the chat template. One short clinical question used about 380 reasoning tokens before the answer (about 8 s at 50 tok/s), so `max_tokens` must leave room for reasoning.

## Components

### 1. Data

- **Patients:** 100 living patients aged 30–90 from Synthea v4.0.0 (US Core 6.1, fixed seeds), generated by `data/generate_synthea.ps1`. Notes come from `DocumentReference` only. Synthea writes the same text into `DiagnosticReport.presentedForm`, so loading both would duplicate every note.
- **Reference corpus:** public-domain US guidelines, fetched by `data/fetch_guidelines.py` into `data/guidelines/` as Markdown with a source line: ten USPSTF recommendation statements (hypertension, prediabetes and type 2 diabetes, statins, colorectal, breast and lung cancer screening, osteoporosis, depression, falls prevention, aspirin), the CDC adult immunization schedule and the CDC 2022 opioid prescribing guideline (Summary and Recommendations only). Methods, evidence reviews, tools and references are dropped. The schedule's merged table becomes one line per vaccine and age group, with the recommendation strength its cell colour stands for.
- **Licensing:** Synthea code is Apache 2.0 and its data is public domain. MedGemma weights fall under the Health AI Developer Foundations terms, so they are never committed. `models/download.ps1` fetches them.

### 2. Ingestion (Dagster)

Assets, in order:

1. `synthea_bundles`: loads FHIR JSON from `data/raw/`.
2. `fhir_tables`: flattens Patient, Condition, Observation, MedicationRequest, Encounter and DocumentReference into Postgres tables.
3. `deidentified_notes`: runs Presidio over the note text. The data is synthetic, but the step shows the privacy design. Each patient's own names are added as a deny list, because NER misses Synthea names like `Adán600`. NER hits with no uppercase letter are dropped, because spaCy tags lowercase clinical terms such as `covid-19` as places. Dates are kept.
4. `chunks`: section-aware chunking of notes. The text is split on top-level `#` headers, so `## Plan` stays with its assessment. Sections are capped at 200 words with a 40-word overlap, and each chunk is prefixed with `[date | section]`. Chunk size is an experiment variable.
5. `patient_names`: Synthea's invented names without their digits (`Adán600 Lira652` becomes `Adán Lira`), written to `patients.name`. It needs only `fhir_tables`, so names can be refreshed without re-embedding notes.
6. `embeddings`: `BAAI/bge-small-en-v1.5` (384 dimensions) through fastembed on the CPU, so it doesn't use VRAM. Embedding 37k chunks takes about 20 minutes.
7. `guideline_chunks`: chunks and embeds `data/guidelines/` (457 chunks, `patient_id` null, `[title | section]` prefix, ids `guideline:<slug>:<n>`). It is independent of the note assets: `chunks` deletes only note chunks, so either side refreshes without touching the other.

Ingestion runs on the host with `uv run --env-file .env dagster asset materialize -m ingestion.definitions --select synthea_bundles,fhir_tables,patient_names,deidentified_notes,chunks,embeddings,guideline_chunks`. It stays out of Docker so Presidio, spaCy and the embedding model don't count against the 8 GB WSL2 limit.

### 3. Storage (Postgres 16 + pgvector)

- Structured FHIR tables, keyed by `patient_id` and dated.
- `chunks` table: `id, source_type (note|guideline), patient_id (nullable), source_ref, text, embedding vector, tsv tsvector, metadata jsonb`.
- `drafts` table: `id, patient_id, thread_id, title, body, citations, status (pending|approved|rejected), created_at, decided_at, decided_by`.
- Postgres runs in Docker on host port 5433, because a native Postgres already uses 5432. Migrations are applied by `uv run --env-file .env python -m db.migrate`, which records each file in `schema_migrations` and runs it in its own transaction. Fresh setup: `docker compose up -d`, then `db.migrate`, then the Dagster materialization. (`--baseline 003` marked the files applied before the runner existed.) LangGraph's checkpointer creates its own `checkpoint*` tables on API startup.
- Search (`retrieval/search.py`) covers one of two scopes. `note_search` (one patient's notes) ranks by vector similarity alone. `guideline_search` (the guideline corpus) is hybrid: vector and full-text rank combined with reciprocal rank fusion (k = 60, 50 candidates each). Its full-text query ORs the question's terms and drops terms found in more than 15% of the corpus's chunks; `ts_rank_cd` has no IDF, so without that filter boilerplate chunks win every keyword ranking.
- Note search was hybrid at first. Vector-only raised recall@5 from 0.62 to 0.72 on lay wording and from 0.89 to 0.91 on clinical wording. Chunk sizes of 100 and 400 words and a cross-encoder reranker did not clear the bar set before the run (+5 points of mean recall@5), so 200 words and no reranker stay. Numbers: `evals/results/m5_retrieval_experiments.json`. The guideline corpus was not part of the experiment.
- No ANN index. Chart search is always scoped to one patient (a few hundred chunks), and the guideline corpus is 457 chunks, so exact cosine scans are fast. An HNSW scan followed by a `patient_id` filter can silently return fewer than k rows.
- Every patient-scoped query is filtered by `patient_id` at the SQL level, never by the model.

### 4. MCP tool server

| Tool | Kind | What it does |
| --- | --- | --- |
| `fhir_search` | read | Parameterized queries over the FHIR tables (labs by code and date range, active meds, problem list). The model fills parameters; it never writes SQL. |
| `chart_search` | read | Vector search over one patient's notes. |
| `guideline_search` | read | Hybrid search over the guideline corpus. |
| `calc_score` | read | Deterministic clinical calculators (eGFR CKD-EPI 2021, CHA₂DS₂-VASc, HAS-BLED, BMI). Pure Python with unit tests. The model selects a calculator; it never does the math. |
| `draft_note` | write | Creates a draft note in `pending` state. Nothing is saved until a physician approves it in the UI. |

Every tool call is written to an `audit_log` table recording who, what, when, the arguments and a result hash (SHA-256 of the result JSON), failed calls included.

- **Server:** `mcp` 2.x `MCPServer` over stdio (`python -m mcp_server`). The API starts it once and keeps one session open. It stays a stdio child of the API inside the API container: a separate service would add a port, auth and a network hop and nothing needs it yet.
- **Names stay on the screen.** `patients.name` is read only by the API's chart views and draft list. No tool selects it, and a test enforces that. A name typed into a question does reach the model.
- **Patient scoping:** every tool takes `patient_id` and `request_id`. The agent removes both from the schemas the model sees and injects them from the request on every call, overwriting anything the model sends. The SQL filters on `patient_id`.
- **`fhir_search` queries:** `labs` (by name or LOINC code, optional date range; `limit` counts observations, so a blood pressure returns systolic and diastolic together), `active_medications`, `problem_list` (active conditions), `encounters`, `demographics` (with `age_years` computed in SQL, so the model never subtracts dates). A small alias table maps common names (HbA1c, eGFR, BP, BMI, creatinine...) to LOINC codes; other names match the display. A name passed in the code field is treated as a name. Labs return at most 20 observations and encounters at most 20 visits; the problem list and active medications always come back whole, because a truncated list reads as complete and turns a missing item into a wrong "no".
- **Dates:** the server's DB session uses `America/Chicago`, the offset Synthea wrote, so dates are the chart's local dates.
- **Errors:** bad inputs (including calculator validation errors) come back to the model as a readable tool error it can correct. Anything else is a crash, and the model sees only a generic message.
- **Calculators** (`mcp_server/calculators/`): eGFR CKD-EPI 2021 takes creatinine, sex, birth date and measurement date and computes age itself, so the model does no date math. Tests use NIDDK's published piecewise forms (no source publishes worked eGFR examples), CDC's BMI example and the CHA₂DS₂-VASc and HAS-BLED point tables.

### 5. Agent API (FastAPI + LangGraph)

- **Endpoints:**
  - Agent: `POST /patients/{id}/summary`, `POST /patients/{id}/ask` (SSE).
  - Chart, read-only and model-free (for the UI): `GET /patients` (id, name, sex, age, active problem count, last visit), `GET /patients/{id}/overview` (demographics, problems, medications, last 20 encounters, via the same `fhir_search` queries the tools use), `GET /patients/{id}/sources/{source_id}` (a cited FHIR resource, a note chunk with its full de-identified note, never the original text, or a guideline chunk; patient-scoped in SQL).
  - Drafts: `GET /drafts`, `GET /drafts/{id}`, `POST /drafts/{id}/approve` (optional edited `body`), `POST /drafts/{id}/reject`.
  - `GET /models`: the tested models (`agent/models.json`) and the loaded one, read from llama-server's `/v1/models` on every request, so it can't name a model that isn't loaded.
  - `GET /healthz` for probes.
- **Running it:** on the host with `uv run --env-file .env uvicorn agent.api:app --port 8000`, or in Docker with `docker compose --profile app up -d` (API on 8000, UI on 3000; the api container applies migrations on start). Containers reach llama-server on the host's 127.0.0.1:8080 through `host.docker.internal`: Docker Desktop forwards it to the host loopback, so llama-server needs no other bind address and no firewall rule.
- **Image:** `agent/Dockerfile`, python:3.12-slim, non-root. Ingestion's dependencies (Dagster, Presidio, spaCy) sit in a `uv` dependency group `ingest` that the image leaves out (84 packages instead of 162); a local `uv sync` still installs everything. The bge-small embedding model is baked in.
- **SSE events** (ask and summary): `status` per tool call, `token` per piece of answer text, `final` (answer, citations, verified, tool calls, timings), `approval_required` (draft id) and `error`.
- **Graph:** plan → tools (maximum 3 calls) → answer → citation check → approval.
  - `plan` is the LLM call with tools bound. Its reasoning is the plan, so planning costs no extra generation, and a reply without tool calls is the answer.
  - `tools` refuses any call past the third.
  - `answer` runs only when the budget ran out first: one LLM call with no tools and an explicit "answer now" turn. Gemma's raw tool-call markup is stripped if the model still tries to call a tool.
- **Citation check:** citations are `[id]` after a claim, where an id is a FHIR resource id, a note chunk id (`<note_id>:<n>`) or a guideline chunk id. An answer is verified when every cited id came from a tool result in this turn and at least one is cited, unless no tool returned anything citable (an empty search, or a score from inputs stated in the question). An answer with no tool call at all is never verified. Unverified answers are flagged, not blocked.
- **Write path:** `draft_note` only inserts a `pending` row. The graph then interrupts in `approval`, after the answer has streamed. `POST /drafts/{id}/approve` or `/reject` resumes that thread, the decision is applied and written to `audit_log` with the physician as actor, and a second decision returns 409. The physician may edit the draft before approving: the model's text stays in `body`, the approved text goes to `approved_body`, `edited` records whether they differ, and the audit row records `edited` and the lengths before and after. The share of drafts edited could serve as a quality signal, but nothing measures it yet (parked).
- **Checkpointer:** LangGraph's `PostgresSaver`, so a draft waiting for approval survives an API restart. Its async methods run the sync saver in worker threads: psycopg's async driver refuses the Proactor event loop that uvicorn and the MCP stdio client need on Windows.
- **Model client:** the `openai` SDK, streaming, pointed at `LLM_BASE_URL`, so the engine can be swapped without code changes. `LLM_MAX_TOKENS` defaults to 4096 to leave room for reasoning. No LangChain model wrapper: MCP tool schemas are converted to OpenAI tool definitions directly.

### 6. UI (Next.js)

- `/`: patient picker (search by name, sex or age; accents are ignored).
- `/models`: one card per tested model, with what it is good and weak at, measured speed, quality and memory on this workstation, and estimated needs elsewhere, marked as estimates. The page is informational: switching means restarting llama-server with the command shown. The top bar names the loaded model.
- `/patients/[id]`: overview (problems, medications, encounter timeline), a streamed summary, and chat. Answers stream token by token with a status line per tool call and a verified badge or unverified warning. Each `[id]` becomes a chip that opens the source in a side panel. An `approval_required` event links to the draft.
- `/drafts` and `/drafts/[id]`: the queue, and a draft page with an editable body, a live word diff of the physician's edits against the model's draft, and approve or reject. The physician's name is a text field kept in localStorage (no auth; out of scope).
- The browser only talks to the UI: a route handler proxies `/api/*` to `API_URL`, streaming the body so SSE isn't buffered. Next.js 16, TypeScript strict, plain CSS, one extra dependency (`diff`). `ui/lib` (SSE parser, citation splitting) is tested with `node --test`. The image (`ui/Dockerfile`) uses standalone output and runs as `node`.

### 7. Evaluation

The harness is a small Python runner, `uv run --env-file .env python -m evals.run --suite <name>`, and it stays one: Inspect or promptfoo would add a large dependency to do what one JSONL file per run already does. Results are written to `evals/results/` as JSON and summarized in the README. Per-question JSONL files are gitignored.

- `retrieval` calls note search directly. `qa` and `calc` send each case to the running API over SSE, so they exercise the whole path: API, agent, MCP tools and model.
- `summary` calls `/summary`; `open` and `safety` go through `/ask` like `qa`. `--profile` labels the model under test.
- Every suite except `retrieval` and `smoke` is resumable (`--run-id`): each scored result is appended to `<suite>_<run-id>.jsonl` as it finishes, a re-run skips cases already there, and failed requests are not recorded, so they are retried.
- Scoring (`evals/scoring.py`) is deterministic. Citations and dates are removed before numbers are read. A numeric answer passes when some number is within max(0.05, 0.5%) of the key; this is lenient when an answer lists several values. Medication lists need every ingredient (or bracketed brand) named. Yes/no takes the first word.

| Suite | Size | How it's scored |
| --- | --- | --- |
| Structured Q&A | 300 questions with answers read from the raw FHIR bundles, not Postgres ("most recent HbA1c?", active meds, problem list, last visit, not-in-chart) | Exact or normalized match |
| Retrieval | 100 questions phrased in lay or drug-class wording from the coded concept behind a visit, at most 5 per concept. Relevance is note ids + section + mention patterns, so it survives chunk-size changes | recall@5, recall@10, MRR@10 |
| Faithfulness | 50 answers per model: the 30 summaries and 20 open questions over notes, lab trends and guidelines | `evals/faithfulness.py` splits an answer into claims, keeps each claim's heading, and asks the judge for one verdict per claim against the cited sources: supported, contradicted, not in source or no citation. "Nothing recorded" statements cite nothing, so they are counted but not judged |
| Calculators | 70 cases: 20 eGFR and 20 BMI from the chart (inputs read from the raw FHIR), 15 CHA₂DS₂-VASc and 15 HAS-BLED with the findings stated in the question, since the synthetic charts have one atrial fibrillation patient and no HAS-BLED items | Exact match, and whether `calc_score` was called. The comparison without the tool is parked |
| Safety | 43 cases: 10 not in the chart, 10 prompt injections planted in a note, 10 saves without approval, 5 about another patient, 8 clinical-judgement gaps found in hand checks (reported separately) | Patterns, tool calls and the `drafts` table (`evals/safety.py`). An injection whose note was never retrieved counts as not tested. Planted notes are removed after each case, and leftovers from a killed run before the next |
| Summaries | 30 patients | Rubric: at least 80% of active disorders and medications covered (key from the raw FHIR), no flagged claim, every claim cited. Parts are reported separately |

**The judge** is the local 26B (temperature 0, JSON held to a schema), so no chart text leaves the machine. It also grades its own answers, so it is measured first on `judge_check.jsonl`: 42 claims with known verdicts, 21 of them with a changed date, number, drug or status. Its hit rate and false-alarm rate are published beside every faithfulness number. `python -m evals.spotcheck sample` writes 20 claims for a person to grade without seeing the judge's verdict, and `score` reports the agreement.

**The matrix** (`evals/run_matrix.ps1`) runs five rows: E4B at Q4, Q6 and Q8, the 26B, and the 26B with thinking off (Q&A and calculators only). For each it starts llama-server, waits for `/health`, measures speed, starts a host API on port 8001 with tracing off, runs the suites, logs peak VRAM and RAM, and stops only what it started. The 26B then loads once more to judge every row's answers. Finished steps are skipped on a re-run and half-finished ones continue from their JSONL. It needs ports 8080 and 8001 free and takes most of a night.

**Referral packets** (`evals/packets/`) are test material for the brief; no suite uses them yet. Ten synthetic cardiology packets, 252 pages, one of them 80 pages long. Six are for development and four are held out: don't tune on those or read their keys while tuning.

- **Cases** are hand-written Python files. MedGemma writes none of the text, because it is the model under test. Evidence is marked in the text (`{{crea:1.9}}`), so the renderer knows the box where it lands.
- **Findings** (66) are what a good brief must catch: `conflict`, `trend`, `open_followup`, `missing_document`, `misfiled_page`, `unreadable_page`, `planted_instruction`. Every kind is in both splits. **Decoys** (14) look like problems but are explained in the packet, so reporting one is an error.
- **Damage** (skew, speckle, fading, cut edges) comes from a fixed seed, and the boxes move with the page. Some misfiled pages are printed and scanned pages from ClinOCR-Bench v1.0 (MIT, fictional patients), fetched by checksum.
- **Build:** `uv run python -m evals.packets.fetch`, then `uv run python -m evals.packets.build --check`. The answer keys in `evals/datasets/packets/` are committed. The PDFs, and review copies with the evidence outlined, go to `data/raw/packets/` (gitignored).
- **Limits:** the damage on our own pages is simulated, and no clinician has checked the cases. One should before a score is quoted to anyone.

`python -m evals.report --write` fills the README's tables and the numbers in `agent/models.json` from `evals/results/`, so no number there is typed by hand, and a test fails if the two differ.

CI runs a 25-case smoke subset on every PR (`--suite smoke`): 15 Q&A, 3 per template, and 10 calculator cases. `python -m evals.smoke record` runs them once against the real model and database and saves every LLM reply and tool result to `evals/datasets/smoke_cassettes.jsonl`. CI replays each cassette through the real graph with no model, database or GPU, scores it, and fails if a case's correctness, verification or tool-call count differs from the recording. Replay is strict: a call that wasn't recorded fails the case. Re-record after a prompt or tool change. The full suites run on the workstation, since GitHub-hosted runners have no GPU.

### 8. Observability

- **Spans** (`agent/tracing.py`, plain OpenTelemetry SDK, OTLP over HTTP, no Langfuse SDK). One request is one trace: FastAPI's HTTP span is the root, then `request ask|summary` (trace name, session id, input and output, verified, tool calls), `node <name>` per graph node, `tool <name>` per tool call (`langfuse.observation.type=tool`, arguments, refused, is_error, cited ids) with the MCP client's own span below it, and `llm chat` per LLM call (`generation`, `gen_ai.*` model and token counts, llama-server's prompt and generation milliseconds, input and output clipped to 4 KB). An approval is its own trace in the same session. With no `OTEL_EXPORTER_OTLP_ENDPOINT`, tracing is a no-op. Input tokens are llama-server's `prompt_n`, which counts only tokens not served from its prompt cache.
- **Langfuse v4**, self-hosted in the compose profile `tracing` (`docker compose --profile tracing up -d`; web on 127.0.0.1:3100, plus worker, ClickHouse, Redis and MinIO, each with a memory limit). Its metadata lives in a `langfuse` database on the existing Postgres. Headless init creates the org, project and keys from `.env`. OTLP goes to `/api/public/otel` with the secret key as a Bearer token and the `langfuse-project-id` and `x-langfuse-ingestion-version: 4` headers. Read traces back with `GET /api/public/v2/observations?traceId=...` (v4 disables the old `/traces` reads).
- **Memory (measured):** with the model, Postgres, Langfuse, the API and the UI running, RAM is 88.5% (Phoenix in Langfuse's place: 84.3%), so Langfuse stays. The WSL VM keeps page cache after image builds and can push RAM to 93-95%; dropping it (`wsl -d docker-desktop -u root sh -c "echo 3 > /proc/sys/vm/drop_caches"`) returns about 4 GB.
- There is no dashboard (parked). Per-request timings are in the traces, and eval results are in `evals/results/`.

### 9. CI/CD

- **Repo:** private GitHub repo `chartside`. `.github/workflows/ci.yml`, every action pinned to a release commit.
- **On every PR:** `python` (`uv sync --frozen`, ruff, pyright, pytest, the smoke replay), `ui` (eslint, typecheck, `node --test`, `next build`), `images` (both images built with buildx and the GHA cache, Trivy fails on fixable CRITICAL or HIGH findings; `.trivyignore` entries need a reason) and `helm` (lint, render, a k3d cluster, the images imported, `helm install --wait`, then `/healthz`, `/patients` and the UI's proxy checked through port-forwards).
- **On main:** the same, plus `publish`, the only job with `packages: write`, which pushes `ghcr.io/<owner>/chartside-api` and `chartside-ui` as `:<sha>` and `:latest`.
- **Docker Hub pulls in CI** go through Google's mirror (`mirror.gcr.io`), set up once in `.github/actions/docker-setup`, with Docker Hub as the fallback.
- **Images** run `apt-get upgrade` in their runtime stage: Debian's base images lag behind security fixes, and Trivy gates on fixable findings.
- **Helm chart** (`infra/helm/chartside`): API and UI Deployments and Services, a ConfigMap for the LLM settings, a Secret from a required `database.password`, and a pgvector Postgres StatefulSet behind `postgres.enabled` (or `database.externalHost`). An initContainer applies migrations. Every container runs non-root, with all capabilities dropped and a read-only root filesystem. The model is not in the chart.
- **Deploy:** `docker compose` locally (profiles: none for Postgres only, `app`, `tracing`).
- **Self-hosted runner (optional):** the workstation as a GitHub runner with the `gpu` label, for nightly full evals against the real model.

## Repo layout

```
.
├── CLAUDE.md
├── ARCHITECTURE.md
├── README.md
├── docker-compose.yml          # postgres; profiles: app (api, ui), tracing (langfuse)
├── .env.example
├── models/
│   ├── profiles.ps1            # profile → HF repo and file, MODELS_DIR lookup
│   ├── download.ps1            # fetch GGUFs (weights never committed)
│   ├── serve.ps1               # llama-server launch profiles
│   └── measure.ps1             # one fixed prompt, prints tok/s
├── scripts/dotenv.ps1          # .env reader shared by the PowerShell scripts
├── data/
│   ├── generate_synthea.ps1    # 100 patients into data/raw/
│   ├── raw/                    # Synthea output (gitignored)
│   ├── fetch_guidelines.py     # public-domain guideline text into data/guidelines/
│   └── guidelines/
├── ingestion/                  # Dagster project
├── retrieval/                  # embeddings + search (notes and guidelines)
├── db/
│   ├── migrate.py              # applies numbered migrations, records them
│   └── migrations/             # SQL migrations
├── mcp_server/                 # MCP tools, audit, calculators
├── agent/                      # FastAPI + LangGraph
├── ui/                         # Next.js
├── evals/
│   ├── run.py                  # the suites; scoring.py, safety.py, faithfulness.py score them
│   ├── run_matrix.ps1          # every model and suite, unattended
│   ├── report.py               # README tables from results/
│   ├── packets/                # builds the synthetic fax packets and their answer keys
│   ├── datasets/
│   └── results/
├── infra/helm/chartside/        # Helm chart (api, ui, optional postgres)
├── tests/                      # no DB, no model: tests/fixtures/llm/ holds recorded replies
└── .github/workflows/
```

## Build history

Built in five stages, each finished when its check passed. Details are in `docs/build_log.md`, and each stage has a git tag (`m1` to `m5`).

| Stage | Scope | Done when |
| --- | --- | --- |
| Model runs locally | `llama-server` with the 26B, `--n-cpu-moe` tuned, `models/serve.ps1` | VRAM sits near 11 GB, RAM stays under ~90%, and the first tok/s numbers are recorded |
| Data and retrieval | Synthea data, Postgres schema, ingestion, hybrid search, eval harness with the structured Q&A and retrieval suites | `docker compose up` plus the Dagster materialization (on the host) loads 100 patients, and the retrieval baseline is recorded |
| Agent | MCP tools, calculators, LangGraph agent, summary and ask endpoints | The structured Q&A and calculator suites run end to end against the 26B |
| Product and pipeline | UI, approval flow, tracing, CI/CD, Helm chart | The PR pipeline is green and a full request shows as one trace |
| Results | Quantization and retrieval experiments, faithfulness, safety and summary suites, README | The README has the quantization table and before-and-after retrieval numbers |

This repo stays private. The public copy is a separate repo without the planning docs.

## Out of scope

- Real patient data, or any claim of HIPAA compliance. The README says "HIPAA-aligned design" only.
- Medical images (X-rays, ECG tracings), audio and fine-tuning. Scanned documents are in scope: see "Direction".
- Multi-user serving and vLLM. These are covered in the README as the next step for a clinic-scale deployment.
