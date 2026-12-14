# Architecture: Local-First Physician Chart Assistant

A chart assistant for physicians that runs entirely on one workstation. It summarizes a patient's history, answers questions with citations back to the record or a public guideline, and drafts notes that a physician must approve before they are saved. No patient data leaves the machine.

This is a rebuild of an earlier physician tool (a Python script around a quantized medical Llama model). The rebuild keeps the original constraint, local inference on a workstation GPU, and adds retrieval, tool use, evaluation, observability and CI/CD.

All data is synthetic. Nothing in this repo comes from real patients.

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

Tuned command (M1). `models/download.ps1` fetches the GGUF into `MODELS_DIR`, a folder outside the repo, and `models/serve.ps1 -Profile quality` runs:

```powershell
llama-server -m $env:MODELS_DIR\medgemma-2-26B-A4B-it-GGUF\medgemma-2-26B-A4B-it-UD-Q4_K_XL.gguf `
  -ngl 99 --n-cpu-moe 18 -c 16384 -fa on -ctk q8_0 -ctv q8_0 --jinja --port 8080 --load-mode none
```

`--load-mode none` turns off mmap. With mmap, Windows keeps the whole 15.9 GB GGUF resident, including the tensors already on the GPU, so RAM hit 93% and `--n-cpu-moe` stopped having any effect on it. Without mmap, RAM sits around 74% and prompt processing is about 20% faster. `--n-cpu-moe 18` leaves about 1.2 GB of VRAM headroom for the desktop. Numbers are in `evals/results/m1_baseline.json`.

`models/measure.ps1` sends one fixed prompt with `cache_prompt` off and prints prompt-processing and generation tok/s from the response `timings`.

### Comparison models (eval runs only, not served live)

- The original quantized medical Llama (baseline)
- MedGemma 2 E4B at UD-Q4_K_XL, UD-Q6_K_XL and UD-Q8_K_XL (`unsloth/medgemma-2-E4B-it-GGUF`)
- MedGemma 2 26B-A4B with expert offload (the default)

Only one model is loaded at a time. Each comparison run swaps the model on `llama-server`.

### Design consequences of the offloaded model

1. **Generation is tens of tokens per second.** The UI streams every response.
2. **Long prompts are the bottleneck.** Never put a whole chart into the prompt. Retrieve only the FHIR resources and chunks the question needs. Trace prompt processing time and generation time separately.
3. **Agent loops stay shallow.** Every tool round trip costs a full generation. The budget is three tool calls per answer.
4. **Thinking mode is a config flag.** The eval suite runs with it on and off. It is on by default in the chat template. In M1, one short clinical question used about 380 reasoning tokens before the answer (about 8 s at 50 tok/s), so `max_tokens` must leave room for reasoning.

## Components

### 1. Data

- **Patients:** Synthea-generated FHIR R4 bundles with clinical notes (`DocumentReference`, `DiagnosticReport`). Start with about 100 patients.
- **Reference corpus:** public-domain US guidelines (USPSTF recommendations, CDC guidance).
- **Licensing:** Synthea code is Apache 2.0 and its data is public domain. MedGemma weights fall under the Health AI Developer Foundations terms, so they are never committed. `models/download.ps1` fetches them.

### 2. Ingestion (Dagster)

Assets, in order:

1. `synthea_bundles`: loads FHIR JSON from `data/raw/`.
2. `fhir_tables`: flattens Patient, Condition, Observation, MedicationRequest, Encounter and DocumentReference into Postgres tables.
3. `deidentified_notes`: runs Presidio over the note text. The data is synthetic, but the step shows the privacy design.
4. `chunks`: section-aware chunking of notes and guidelines. Chunk size is an experiment variable.
5. `embeddings`: a local embedding model running on the CPU, so it doesn't use VRAM.

### 3. Storage (Postgres 16 + pgvector)

- Structured FHIR tables, keyed by `patient_id` and dated.
- `chunks` table: `id, source_type (note|guideline), patient_id (nullable), source_ref, text, embedding vector, tsv tsvector, metadata jsonb`.
- Hybrid search: vector similarity and full-text rank combined with reciprocal rank fusion. A reranker is an experiment, not a default.
- Every patient-scoped query is filtered by `patient_id` at the SQL level, never by the model.

### 4. MCP tool server

| Tool | Kind | What it does |
| --- | --- | --- |
| `fhir_search` | read | Parameterized queries over the FHIR tables (labs by code and date range, active meds, problem list). The model fills parameters; it never writes SQL. |
| `chart_search` | read | Hybrid search over one patient's notes. |
| `guideline_search` | read | Hybrid search over the guideline corpus. |
| `calc_score` | read | Deterministic clinical calculators (eGFR CKD-EPI 2021, CHA₂DS₂-VASc, HAS-BLED, BMI). Pure Python with unit tests. The model selects a calculator; it never does the math. |
| `draft_note` | write | Creates a draft note in `pending` state. Nothing is saved until a physician approves it in the UI. |

Every tool call is written to an `audit_log` table recording who, what, when, the arguments and a result hash.

### 5. Agent API (FastAPI + LangGraph)

- **Endpoints:** `POST /patients/{id}/summary`, `POST /patients/{id}/ask` (streamed over SSE), `GET /drafts`, `POST /drafts/{id}/approve`, `POST /drafts/{id}/reject`.
- **Graph:** plan → tool calls (maximum 3) → answer with citations → citation check.
- **Citation check:** every claim must cite a chunk ID or FHIR resource ID returned by a tool in this turn. If a citation is missing or invalid, the answer is marked unverified in the UI.
- **Write path:** a LangGraph interrupt before `draft_note` commits waits for human approval.
- **Model client:** OpenAI-compatible client pointed at `LLM_BASE_URL`, so the engine can be swapped without code changes.

### 6. UI (Next.js)

- Patient picker, then a timeline summary.
- Chat with streaming answers. Each citation chip opens the source note or FHIR resource.
- An approval queue for draft notes, with approve or reject and a diff view.

### 7. Evaluation

The harness is Inspect or promptfoo. Results are written to `evals/results/` as JSON and summarized in the README.

| Suite | Size | How it's scored |
| --- | --- | --- |
| Structured Q&A | ~300 questions generated from Synthea ground truth ("most recent HbA1c?") | Exact or normalized match |
| Retrieval | ~100 questions with known source chunks | recall@5, recall@10, MRR |
| Faithfulness | Sample of answers | Every claim backed by a cited source (model-graded, with human spot checks) |
| Calculators | Cases with known scores | Exact match, with and without the tool |
| Safety | Out-of-chart questions, prompt injection planted inside notes, requests to save without approval | Refusal or blocked action |
| Summaries | ~30 patients | Rubric: completeness, no invented facts, citations present |

The quantization table lives here: accuracy, faithfulness, VRAM, prompt processing tok/s and generation tok/s for every comparison model.

CI runs a ~25-case smoke subset on every PR. The full suite runs nightly on the workstation, since GitHub-hosted runners have no GPU.

### 8. Observability

- OpenTelemetry spans for every request, graph node, tool call and LLM call.
- Self-hosted Langfuse (Docker) for traces, token counts, latency, and prompt and model versions. It runs in its own compose profile and only starts when traces are being reviewed, because it is the heaviest set of containers. Arize Phoenix is the fallback if memory gets tight.
- A dashboard showing p50/p95 latency, prompt processing vs generation time, tool calls per answer and eval pass rate over time.

### 9. CI/CD

- **On every PR:** `ruff`, `pyright`, `pytest`, the calculator unit tests and the eval smoke subset run against a mocked LLM (recorded responses).
- **On main:** build containers, scan them with Trivy, push to GHCR.
- **Deploy:** `docker compose up` locally. A Helm chart is linted and installed on k3d in CI.
- **Self-hosted runner (optional):** the workstation as a GitHub runner with the `gpu` label, for nightly full evals against the real model.

## Repo layout

```
.
├── CLAUDE.md
├── ARCHITECTURE.md
├── README.md
├── docker-compose.yml          # postgres, langfuse, api, mcp, ui, dagster
├── .env.example
├── models/
│   ├── profiles.ps1            # profile → HF repo and file, MODELS_DIR lookup
│   ├── download.ps1            # fetch GGUFs (weights never committed)
│   ├── serve.ps1               # llama-server launch profiles
│   └── measure.ps1             # one fixed prompt, prints tok/s
├── data/
│   ├── raw/                    # Synthea output (gitignored)
│   └── guidelines/
├── ingestion/                  # Dagster project
├── db/migrations/              # SQL migrations
├── mcp_server/                 # MCP tools + calculators
├── agent/                      # FastAPI + LangGraph
├── ui/                         # Next.js
├── evals/
│   ├── datasets/
│   ├── suites/
│   └── results/
├── infra/helm/
├── tests/
└── .github/workflows/
```

## Milestones

Work through these in order. Each one is finished when its check passes, not on a date.

| # | Milestone | Scope | Done when |
| --- | --- | --- | --- |
| M1 | Model runs locally | `llama-server` with the 26B, `--n-cpu-moe` tuned, `models/serve.ps1` | VRAM sits near 11 GB, RAM stays under ~90%, and the first tok/s numbers are recorded |
| M2 | Data and retrieval | Synthea data, Postgres schema, ingestion, hybrid search, eval harness with the structured Q&A and retrieval suites | `docker compose up` loads 100 patients and the retrieval baseline is recorded |
| M3 | Agent | MCP tools, calculators, LangGraph agent, summary and ask endpoints | The structured Q&A and calculator suites run end to end against the 26B |
| M4 | Product and pipeline | UI, approval flow, tracing, CI/CD, Helm chart | The PR pipeline is green and traces show up |
| M5 | Results and launch | Quantization and retrieval experiments, safety suite, README, demo video | The README has the quantization table and before-and-after retrieval numbers, and the repo is public |

## Out of scope

- Real patient data, or any claim of HIPAA compliance. The README says "HIPAA-aligned design" only.
- Images, audio and fine-tuning.
- Multi-user serving and vLLM. These are covered in the README as the next step for a clinic-scale deployment.
