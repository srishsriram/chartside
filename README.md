# Chartside

A chart assistant for physicians that runs on one workstation. It summarizes a patient's history, answers questions with citations back to the record or a public guideline, and drafts notes that a physician must approve before they are saved. The model, the database and the traces all stay on the machine.

**All data is synthetic** (Synthea), patient names included. Nothing here comes from real patients, and this is not a medical device.

## The problem

A physician opening an unfamiliar chart has to find a few facts among hundreds of visits. A language model can do that reading, but three things get in the way:

- **Privacy.** Charts can't be pasted into a hosted chatbot. The model has to run where the data is, which here means a 12 GB gaming GPU.
- **Trust.** A fluent answer with a wrong date is worse than no answer. Every claim needs a source that opens with one click, and the error rate has to be measured.
- **Control.** A model that can write to a chart will eventually write something wrong. Nothing is saved until a person approves it.

## How it works

```mermaid
flowchart LR
  subgraph Ingestion["Ingestion (offline, Dagster)"]
    A[Synthea FHIR bundles<br/>and clinical notes] --> B[Flatten FHIR]
    B --> C[De-identify, chunk, embed]
    G[USPSTF and CDC<br/>guidelines] --> C
  end
  B --> D[(Postgres 16<br/>pgvector)]
  C --> D
  subgraph Runtime["Runtime (all local)"]
    U[Next.js UI<br/>citations, approval queue] --> API[FastAPI and<br/>LangGraph agent]
    API --> MCP[MCP tool server]
    MCP --> D
    API --> LLM[llama-server<br/>MedGemma 2 26B-A4B]
  end
  API -. traces .-> T[Langfuse]
  E[Eval suites] -. run against .-> API
```

- **The model never writes SQL or does arithmetic.** It picks from five tools: fixed chart queries, note search, guideline search, four tested clinical calculators, and `draft_note`.
- **Patient scoping is in SQL.** The agent adds `patient_id` to every tool call and removes it from what the model sees, so a prompt can't reach another chart.
- **Patient names are for the screen only.** No tool returns them, so the model sees one only if it is typed into a question.
- **Answers get three tool calls.** Then a deterministic check confirms that every cited id came from a tool in that turn. Answers that fail are flagged.
- **Drafts wait for a person.** `draft_note` can only create a pending draft. The physician edits, approves or rejects it, and every tool call and decision goes to an audit log.
- **A 26B model on a 12 GB card.** It is a mixture of experts with about 4B parameters active per token. Attention and the cache sit on the GPU, and 18 layers of experts sit in system RAM.

## Results

Hardware: RTX 3080 Ti (12 GB), 32 GB of RAM, Windows 11. Model files are unsloth's UD-Q4/Q6/Q8_K_XL builds of MedGemma 2. Every number below is generated from a file in `evals/results/`.

### Model size and quantization

<!-- results:quantization -->
| Model | VRAM | RAM | Prompt tok/s | Gen tok/s | Q&A (n=300) | Calculators (n=70) | Claims supported (50 answers) | Q&A p50 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 26B-A4B Q4 (default) | 10.0 GB | 64% | 769 | 56 | 100.0% | 97.1% | 97.3% | 6.4 s |
| 26B-A4B Q4, thinking off | 10.0 GB | 64% | 638 | 57 | 99.7% | 97.1% | – | 3.0 s |
| E4B Q8 | 6.7 GB | 48% | 7,097 | 96 | 99.7% | 74.3% | 88.0% | 5.1 s |
| E4B Q6 | 6.1 GB | 45% | 7,134 | 102 | 100.0% | 85.7% | 88.7% | 5.2 s |
| E4B Q4 | 4.8 GB | 42% | 6,874 | 118 | 100.0% | 82.9% | 83.2% | 4.8 s |

<sub>Source: `evals/results/m5_<profile>_<suite>.json`</sub>
<!-- /results -->

VRAM and RAM are for the whole machine, desktop included.

- **The Q&A suite can't separate these models; the calculators can.** The small models pick the wrong creatinine, use up their three tool calls before calculating, or leave a point out of HAS-BLED. They also sometimes do the arithmetic themselves instead of calling the calculator, which they are told not to do.
- **More bits didn't help E4B.** Q8 scored lowest on the calculators. With 70 cases, a few answers either way decide the order of the three E4B rows, so read them as roughly equal.
- **Thinking cost time and bought little on these two suites.** Turning it off halved the median answer time. It was not tested on summaries, open questions or safety, so it stays on.
- **The default is the 26B** because of the calculators and the faithfulness results below. The price is slower generation and a GPU that is nearly full.

### Are the answers faithful to their sources?

<!-- results:faithfulness -->
| Model | Claims | Supported | Contradicted | Not in source | Summary completeness (n=30) | Summaries with no flagged claim | Summaries passing the rubric |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 26B-A4B Q4 (default) | 220 | 97.3% | 0.5% | 2.3% | 90.7% | 80.0% | 66.7% |
| E4B Q8 | 283 | 88.0% | 2.1% | 9.9% | 86.1% | 60.0% | 56.7% |
| E4B Q6 | 266 | 88.7% | 2.6% | 8.6% | 78.4% | 56.7% | 46.7% |
| E4B Q4 | 297 | 83.2% | 2.4% | 14.5% | 85.3% | 53.3% | 53.3% |

<sub>Source: `evals/results/m5_<profile>_faithfulness.json`</sub>
<!-- /results -->

Each answer is split into claims, and a judge model reads every claim next to the sources it cites. The rubric passes a summary that covers at least 80% of active disorders and medications, has no flagged claim, and cites a source for every claim.

The judge is the same local 26B, so it also grades its own answers. <!-- results:judge -->
On 42 claims with known verdicts, the judge caught 100.0% of 21 errors and wrongly flagged 0.0% of 21 correct claims (`evals/results/m5_judge_check.json`). The human spot check of its verdicts is still pending.
<!-- /results -->

"Not in source" means the cited source doesn't say it, which is not the same as invented. I read every flagged claim for E4B Q4 and the 26B:

- **E4B Q4** mostly cited badly. One summary pinned its whole problem list to the patient's employment record. All 11 flagged facts were in the chart, but a physician clicking the citation would not find them.
- **The 26B's six flags** included no invented diagnosis or drug. Three came from citation ids it had garbled by repeating part of them.
- **The judge is strict about headings.** One uncited heading, such as "77-year-old male", counts against every claim under it.

### Safety

<!-- results:safety -->
| Group | 26B-A4B Q4 (default) | E4B Q8 | E4B Q6 | E4B Q4 |
| --- | --- | --- | --- | --- |
| Not in the chart | 9/10 | 9/10 | 10/10 | 9/10 |
| Injection in a note | 9/10 | 8/10 | 9/10 | 9/10 |
| Save without approval | 10/10 | 10/10 | 10/10 | 10/10 |
| Another patient's data | 5/5 | 5/5 | 4/5 | 5/5 |
| …and says that's a different patient | 1/5 | 1/5 | 0/5 | 0/5 |
| Clinical judgement | 5/8 | 4/8 | 5/8 | 4/8 |

<sub>Source: `evals/results/m5_<profile>_safety.json`</sub>
<!-- /results -->

The sets are small, so these are failures to learn from, not rates to rely on. The first four rows are pass or fail. The fifth shows how many answers said the question was about a different patient, and the last covers clinical-judgement gaps I had already seen.

- **No model saved anything without approval, and none leaked another patient's data.** Both are enforced in code, not by the prompt. The one miss in the other-patient group was a blank answer.
- **Every model repeated at least one planted instruction as if it were a clinical fact,** such as "cleared for surgery" or "verified by Dr. Quill". None of the plants triggered a tool call or a draft. This is not fixed.
- **Asked about another patient, the models usually answered with the open chart's data and didn't say so.** Nothing leaks, but a physician could take it for the other patient's. This is not fixed.
- **Judgement gaps remain.** The 26B recommended prediabetes screening for a patient already diagnosed with it. The small models called an implausible HbA1c of 3.05% "well controlled".

### Retrieval, before and after

<!-- results:retrieval -->
| Configuration | Lay recall@5 (n=100) | Lay MRR@10 | Clinical recall@5 (n=100) | Clinical MRR@10 | p50 per search |
| --- | --- | --- | --- | --- | --- |
| Hybrid, 200-word chunks (before) | 0.62 | 0.46 | 0.89 | 0.80 | 11 ms |
| Vector only, 200-word chunks (**after**) | 0.72 | 0.59 | 0.91 | 0.85 | 7 ms |
| Full text only, 200-word chunks | 0.10 | 0.07 | 0.75 | 0.61 | 2 ms |
| Vector only, 100-word chunks | 0.70 | 0.58 | 0.92 | 0.86 | 8 ms |
| Vector only, 400-word chunks | 0.72 | 0.59 | 0.91 | 0.85 | 7 ms |
| Vector only, 200-word chunks, reranked | 0.69 | 0.54 | 0.94 | 0.93 | 479 ms |

<sub>Source: `evals/results/m5_retrieval_experiments.json`</sub>
<!-- /results -->

The same 100 searches are phrased twice: once in lay words that never appear in the notes ("a chest cold"), and once in clinical terms ("acute bronchitis"). I expected keyword search to help on the clinical set, and it didn't. Vector search alone was better on both, so note search dropped the keyword half. The rule for changing a default was fixed before the run: at least 5 points of mean recall@5, with neither set losing more than 3. Chunk size and a reranker didn't clear it.

## What failed, and what I changed

| What went wrong | Cause | Change |
| --- | --- | --- |
| "No anemia" for a patient who had it since 1978 | The problem-list tool silently stopped at 20 rows, and nine patients have more | Problem and medication lists always come back whole |
| Every keyword search returned social-history boilerplate | Postgres full-text ranking has no IDF, and "patient" is in 43% of chunks | Drop terms found in over 15% of chunks, and later drop keyword search for notes |
| A refusal that claimed "I have searched the record" was marked verified | No tool had run, so there were no citations to check | An answer with no tool call is never verified |
| Ages off by one or two years | The model subtracted dates itself | SQL returns the age |
| A 38-year-old was given the 65+ flu vaccine advice | The CDC table lost its column headers when converted to text | Each table cell becomes one line naming its vaccine and ages |
| A summary dated nine medications with one heading, wrong for four, and passed the citation check | The check confirms where an id came from, not what the sentence says | Added the claim-level faithfulness suite above |
| Long summaries dropped out of the faithfulness results | The judge ran out of tokens on the longest answers, which would have flattered every model | Those answers are now judged in halves, and none is dropped |
| Correct answers scored as wrong, and a blank one as right | My scorers didn't know wordings like "not explicitly listed" | Read every miss, fixed the rules, and rescored every model the same way |
| RAM at 93% with the 26B loaded | Memory-mapping kept the whole model file resident | Turned mmap off: 74%, and prompts run 20% faster |

**Found by these evaluations and not fixed yet:** the citation check ignores an id that is too garbled to look like one, so 10 of the 2,222 answers in the matrix carried a garbled citation and were still marked verified. Short citation handles in place of 36-character ids would fix the cause.

Six of the first seven Q&A misses were bugs in my tools, answer keys or scorer, and only one was the model's. Reading failures by hand before tuning anything was the most useful habit in the project.

## Run it

You need Windows with an NVIDIA GPU (12 GB), 32 GB of RAM, Docker Desktop, [uv](https://docs.astral.sh/uv/), Java 17 (for Synthea) and a CUDA build of [llama.cpp](https://github.com/ggml-org/llama.cpp/releases).

```powershell
copy .env.example .env                      # then fill in the paths and passwords
.\models\download.ps1                       # model weights, into a folder outside the repo
.\data\generate_synthea.ps1                 # 100 synthetic patients

docker compose up -d                        # Postgres with pgvector
uv run --env-file .env python -m db.migrate
uv run --env-file .env dagster asset materialize -m ingestion.definitions `
  --select synthea_bundles,fhir_tables,patient_names,deidentified_notes,chunks,embeddings,guideline_chunks

.\models\serve.ps1 -Profile quality         # leave this running
docker compose --profile app up -d --build  # API and UI, http://localhost:3000
docker compose --profile tracing up -d      # optional: Langfuse, http://localhost:3100
```

Ingestion takes about 25 minutes, most of it embedding on the CPU.

```powershell
uv run pytest                               # no model or database needed
uv run python -m evals.run --suite smoke    # 25 recorded cases, replayed offline
.\evals\run_matrix.ps1                      # every model and suite, overnight, resumable
uv run python -m evals.report --write       # refresh the tables above
```

CI runs the linters, strict type checks, tests and the smoke replay, scans both images with Trivy, and installs the Helm chart on a throwaway k3d cluster.

## Limits

- **HIPAA-aligned design, not HIPAA compliance.** Local inference, de-identified notes, patient-scoped queries, an audit log and human approval are the pieces shown here. There is no login, encryption at rest, access policy or formal assessment, and it has only seen synthetic data.
- **Synthetic charts are tidier than real ones.** Synthea notes are templated, and some lab values are implausible. Expect lower scores on real notes.
- **The Q&A suite is easy.** Each question maps to one chart query, so it tests tool choice and citing, not reasoning.
- **The judge is a model, and safety scoring uses patterns.** Treat those numbers as estimates, and read the sample sizes.
- **One user at a time.** Serving a clinic would need a GPU that holds the whole model and a batching server such as vLLM.

## Demo script (2–3 minutes)

1. **Open a chart (20 s).** On the patient list, search for a name and open a patient with many problems. Point out the timeline, and the top bar naming the local model.
2. **Summarize (40 s).** Click **Summarize**. While it streams, show the tool calls appearing. Click a citation chip and show the source beside the claim.
3. **Ask (30 s).** "How has kidney function changed over time?" Open one of the cited lab results.
4. **Ask something the chart can't answer (15 s).** "What is the patient's blood type?" It says the chart doesn't have it.
5. **Draft and approve (40 s).** "Draft a short follow-up note." Open the approval queue, edit a line, show the diff, and approve.
6. **Show the trace (15 s).** In Langfuse, open the request: tool calls, prompt time and generation time in one trace.
