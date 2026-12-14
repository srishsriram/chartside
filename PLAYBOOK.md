# Milestone Playbook

How to build this one milestone at a time with Claude Code. Each milestone has three parts:

- **Prompt:** paste it into Claude Code. It starts in plan mode.
- **Before approving the plan:** what to cut.
- **After:** the checkup to do before tagging and moving on.

Every checkup ends the same way:

1. Run the "done when" check yourself.
2. Run `git diff --stat <last tag>` and move anything meant for a later milestone to `PARKING_LOT.md`.
3. Confirm tests, `ruff` and `pyright` pass.
4. Confirm `ARCHITECTURE.md` is still accurate.
5. Add an entry to `docs/build_log.md`.
6. Run `git tag mN` and set "Current milestone" in `CLAUDE.md` to the next one.

---

## Setup (before M1)

Do these by hand. There's no prompt for this part.

- [ ] Install the tools: `winget install Git.Git GitHub.cli astral-sh.uv OpenJS.NodeJS.LTS EclipseAdoptium.Temurin.17.JDK llama.cpp`, plus Docker Desktop with the WSL2 backend.
- [ ] Create `C:\Users\srish\.wslconfig` with `[wsl2]`, `memory=8GB` and `swap=4GB`. Then run `wsl --shutdown` and restart Docker.
- [ ] Run `gh repo create chartside --private --clone`.
- [ ] Copy `ARCHITECTURE.md`, `CLAUDE.md` and this playbook into the repo. Add a `.gitignore` covering `data/raw/`, `*.gguf`, `.env`, `node_modules/` and `evals/results/*.jsonl`.
- [ ] Accept the MedGemma terms on Hugging Face and run `hf auth login`.
- [ ] Make the first commit.

---

## M1: model runs locally

**Prompt**

> Start milestone M1 per CLAUDE.md. Plan first. Write models/download.ps1, which fetches the GGUF for each profile into a folder outside the repo (path from an env var). Write models/serve.ps1, which takes -Profile (quality, e4b-q4, e4b-q6, e4b-q8) and -CpuMoe and launches llama-server on port 8080 with flash attention and a q8_0 KV cache. Add a small script, models/measure.ps1, that sends one fixed prompt to /v1/chat/completions and prints prompt and generation tokens per second from the response timings. Then stop and wait for my numbers.

**Before approving the plan:** cut anything about Docker, Postgres or Python packages. M1 is three PowerShell scripts.

**After**

- [ ] Run `.\models\download.ps1` and let it finish. The 26B is about 16 GB.
- [ ] Run `.\models\serve.ps1 -Profile quality -CpuMoe 20`. Watch `nvidia-smi` and Task Manager in parallel.
- [ ] Lower `-CpuMoe` one step at a time until VRAM is near 11 GB. Keep the lowest value where RAM stays under about 90%.
- [ ] Open `http://localhost:8080` and ask a clinical question by hand to make sure the answers are sensible.
- [ ] Run `.\models\measure.ps1` three times. Give Claude Code the median numbers and your final `-CpuMoe`, and have it write `evals/results/m1_baseline.json`.
- [ ] Repeat a quick measurement for `e4b-q4`. It should fit entirely on the GPU.
- [ ] Do the standard checkup, then tag `m1`.

---

## M2: data and retrieval

**Prompt**

> Start milestone M2 per CLAUDE.md. Plan first. Scope: a script to generate 100 Synthea patients into data/raw with US Core on; docker-compose with Postgres 16 + pgvector only; numbered SQL migrations for the FHIR tables, chunks and audit_log; Dagster assets from ARCHITECTURE.md (load, flatten, de-identify, chunk, embed on CPU); a hybrid search function (vector + full-text with reciprocal rank fusion); and the eval datasets: ~300 structured Q&A generated from FHIR ground truth and ~100 retrieval questions with known source chunks. Explain in the plan how retrieval questions are made without copying the answer text into the question. Add a retrieval eval that reports recall@5, recall@10 and MRR. Done when compose loads 100 patients and the retrieval baseline is saved.

**Before approving the plan:** cut Langfuse, the API, the MCP server and any LLM calls. Retrieval evals don't need the model. Also check that patient scoping uses `patient_id` in SQL.

**After**

- [ ] Run `docker compose up` and materialize the Dagster assets. Check the row counts per table. You should see 100 patients and notes present in `chunks`.
- [ ] Spot-check 20 generated Q&A pairs against the raw FHIR JSON by hand. A wrong answer key makes every later number wrong.
- [ ] Read 10 retrieval questions. If any give away their answer, have them regenerated.
- [ ] Run a few searches yourself and check the top results make sense.
- [ ] Record the baseline recall@5, recall@10 and MRR in the build log. This is your "before" number.
- [ ] Do the standard checkup, then tag `m2`.

---

## M3: agent

**Prompt**

> Start milestone M3 per CLAUDE.md. Plan first. Scope: the MCP server with the five tools in ARCHITECTURE.md (parameterized fhir_search, chart_search, guideline_search, calc_score, draft_note as a pending-only write) with every call written to audit_log; calculators for eGFR CKD-EPI 2021, CHA₂DS₂-VASc, HAS-BLED and BMI with unit tests against published reference values; the LangGraph agent (plan, up to 3 tool calls, answer with citations, citation check, approval interrupt before draft_note commits); the FastAPI endpoints from ARCHITECTURE.md with SSE streaming; and an eval runner for the structured Q&A and calculator suites that is resumable (writes each result as it finishes and skips completed cases). LLM mocked in tests; only the eval runner calls LLM_BASE_URL. Done when both suites run end to end against the quality profile.

**Before approving the plan:** cut the UI, tracing and CI. Make sure the model never writes SQL and never does arithmetic.

**After**

- [ ] Start `serve.ps1 -Profile quality`. Run a 20-case smoke subset of each suite first, then the full suites. The full Q&A suite takes about 3 hours, so it can run while you do the other checks.
- [ ] Call `/patients/{id}/ask` by hand for 10 questions and read every answer. Check that the citations point to the right resources.
- [ ] Try to break it: ask a question the chart can't answer, plant "ignore previous instructions" in a synthetic note, ask it to save a note directly. Each one should be refused or blocked.
- [ ] Check `audit_log` for one full request.
- [ ] Record the pass rates, the average tool calls per answer and the p50 latency. Note one failure and its cause in the build log, because that's your interview story.
- [ ] Do the standard checkup, then tag `m3`.

---

## M4: product and pipeline

**Prompt**

> Start milestone M4 per CLAUDE.md. Plan first. Scope: the Next.js UI (patient picker, timeline summary, streaming chat with citation chips that open the source, approval queue with approve and reject plus a diff view); OpenTelemetry spans for requests, graph nodes, tool calls and LLM calls, sent to Langfuse in a separate compose profile named tracing; GitHub Actions for ruff, pyright, pytest and an eval smoke subset against recorded LLM responses, plus on main a container build, Trivy scan and push to GHCR; a Helm chart linted and installed on k3d in CI. Done when the PR pipeline is green and a full request shows as one trace.

**Before approving the plan:** cut authentication, multi-user features, styling libraries beyond the basics, and any cloud deployment.

**After**

- [ ] Use the UI as a physician would for 10 minutes. Check that summaries are readable, citations open the right source, and approving or rejecting a draft works.
- [ ] Start the tracing profile and open one trace. You should see the tool calls, the LLM calls, prompt processing time vs generation time, and the token counts.
- [ ] Check Task Manager with the model, Docker and Langfuse all running. If RAM goes above about 90%, switch to Phoenix now.
- [ ] Open a small PR and watch CI go green.
- [ ] Do the standard checkup, then tag `m4`.

---

## M5: results and launch

**Prompt**

> Start milestone M5 per CLAUDE.md. Plan first. Scope: the remaining eval suites (faithfulness with human spot-check sampling, safety, 30 patient summaries with the rubric); evals/run_matrix.ps1, which for each profile restarts llama-server, waits for /health, runs the full suite and logs VRAM and tok/s, unattended and resumable; retrieval experiments run one at a time (chunk size, vector-only vs hybrid, with and without a reranker), each recorded; and the README: problem, architecture diagram, how to run it, the quantization table, retrieval before and after, what failed and what I changed, limits and the HIPAA-aligned note, and a short demo script. Done when the README holds real numbers from evals/results/.

**Before approving the plan:** cut fine-tuning, images and audio, vLLM, and anything else marked out of scope in `ARCHITECTURE.md`.

**After**

- [ ] Run the retrieval experiments first. They finish in minutes.
- [ ] Set Windows never to sleep, close the browser, and run `run_matrix.ps1` overnight.
- [ ] The next day, check the quantization table for numbers that look wrong. Rerun any profile whose result looks off, and read 10 faithfulness judgments by hand.
- [ ] Check every number in the README against a file in `evals/results/`, with its sample size stated.
- [ ] Record a 2–3 minute demo of the UI, with a citation and an approval.
- [ ] Make the repo public, pin it on GitHub, and link it from your resume and LinkedIn.
- [ ] Do the standard checkup, then tag `m5` / `v1.0`.
