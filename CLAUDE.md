# CLAUDE.md

Read `ARCHITECTURE.md` before making design changes. It is the source of truth. If a change conflicts with it, update it in the same PR.

## Project rules

- **Synthetic data only.** Never add real patient data, real names or real identifiers, even as test fixtures.
- **Never commit model weights.** GGUFs live outside the repo and are fetched by `models/download.ps1`.
- **The model never writes SQL or does math.** Patient queries go through parameterized `fhir_search` functions. Scores go through `calc_score`.
- **Writes need human approval.** `draft_note` creates a `pending` draft only. Approval happens through the API and the UI.
- **Patient scoping is enforced in SQL** by `patient_id`, never by the prompt.
- **Every answer cites its sources.** Each citation is a chunk ID or FHIR resource ID returned by a tool in the same turn.
- **Budget three tool calls per answer.** The model is MedGemma 2 26B-A4B with expert offload, so it runs at tens of tokens per second.

## Environment

- Windows 11 with an RTX 3080 Ti (12 GB) and 32 GB of RAM. The model runs natively on Windows through `llama-server` on port 8080.
- Memory is tight. WSL2 is capped at 8 GB, so keep containers lean. Langfuse runs in its own compose profile (`docker compose --profile tracing up`).
- Everything else runs in Docker Desktop (WSL2). Containers reach the model at `http://host.docker.internal:8080/v1`.
- Configuration comes from `.env`. `LLM_BASE_URL`, `LLM_MODEL` and `DATABASE_URL` must never be hard-coded.

## Stack

Python 3.12 with `uv`, FastAPI, LangGraph, the MCP Python SDK, Dagster, Postgres 16 with pgvector, Next.js (TypeScript), Langfuse, OpenTelemetry, pytest, ruff, pyright.

## Conventions

- Type hints everywhere. `pyright` must pass in strict mode for `mcp_server/` and `agent/`.
- Every calculator in `mcp_server/calculators/` ships with unit tests against published reference values.
- Tests mock the LLM with recorded responses. Only the `evals/` suite calls the real model.
- SQL changes go in `db/migrations/` as numbered files.
- Keep functions small and name them for what they do. Don't add a dependency without a reason in the PR description.

## Commands

```bash
uv run pytest                    # unit tests
uv run ruff check . && uv run pyright
docker compose up -d             # postgres, langfuse, api, mcp, ui, dagster
uv run python -m evals.run --suite smoke   # quick eval
uv run python -m evals.run --suite full    # nightly, needs llama-server running
```

```powershell
.\models\serve.ps1 -Profile quality       # MedGemma 2 26B-A4B with expert offload
```

## Working agreement: one milestone at a time

Milestones M1 to M5 are defined in `ARCHITECTURE.md`. Work on exactly one at a time.

1. **Plan:** propose a plan for the current milestone only, listing the files you'll create or change.
2. **Build:** implement it and commit in small steps.
3. **Prove it:** run the milestone's "done when" check and show the command and its output. Never just say it's done.
4. **Stop:** summarize what changed, what you cut or parked, and anything that contradicts `ARCHITECTURE.md`. Wait for approval before starting the next milestone.

Guardrails against overengineering:

- Build only what the current milestone's check requires. No code, config or abstractions for later milestones.
- No abstraction until there's a second real use.
- Every new dependency needs a one-line reason in the commit message.
- Ideas for later go in `PARKING_LOT.md`, not into the code.
- If the design has to change, update `ARCHITECTURE.md` in the same commit and point it out in the summary.
- After each milestone, append one entry to `docs/build_log.md`: what was measured, what broke, what was decided.

## Current milestone

M3: agent. The MCP server with the five tools in `ARCHITECTURE.md`, each call written to `audit_log`:
- `fhir_search`, parameterized
- `chart_search`, which reuses `retrieval/search.py`
- `guideline_search`, which needs the guideline corpus loaded
- `calc_score`
- `draft_note`, which only creates pending drafts

Calculators for eGFR CKD-EPI 2021, CHA₂DS₂-VASc, HAS-BLED and BMI, with unit tests against published reference values. The LangGraph agent: plan, up to 3 tool calls, an answer with citations, a citation check, and an approval interrupt before `draft_note` commits. The FastAPI endpoints with SSE streaming. A resumable eval runner for the structured Q&A and calculator suites. The LLM is mocked in tests; only the eval runner calls `LLM_BASE_URL`. Done when both suites run end to end against the `quality` profile.

Items parked for M3 in `PARKING_LOT.md`:
- container access to llama-server
- the guideline corpus
- a migration runner
- the eval harness choice

Thinking mode is on by default, so budget `max_tokens` for reasoning (see `docs/build_log.md`, M1).

Done: M1 (tag `m1`, `evals/results/m1_baseline.json`) and M2 (tag `m2`, `evals/results/m2_retrieval_baseline.json`). Serve the model with `.\models\serve.ps1 -Profile quality`. Load data with `docker compose up -d`, then run the Dagster materialization from `ARCHITECTURE.md`.
