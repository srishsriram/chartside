# Build log

## M1: model runs locally (2026-12-13)

**Measured.** MedGemma 2 26B-A4B UD-Q4_K_XL on the RTX 3080 Ti with `--n-cpu-moe 18 --load-mode none`: 468 tok/s prompt processing, 50.9 tok/s generation (medians of 3 runs, 711-token prompt), 11.07 GB VRAM total, 73.8% RAM. E4B UD-Q4_K_XL fits fully on the GPU: 6,330 tok/s prompt, 108 tok/s generation, 5.7 GB VRAM. Full numbers are in `evals/results/m1_baseline.json`.

**What broke.**
- unsloth publishes no Q4_K_M, Q6_K or Q8_0 files for MedGemma 2, so the `-hf ...:Q4_K_M` command in the original design couldn't work. Switched to the UD quants (UD-Q4_K_XL, UD-Q6_K_XL, UD-Q8_K_XL).
- The winget `llama.cpp` package is a Vulkan build, and it also sees the Intel iGPU. Switched to the official CUDA release zip, set through `LLAMA_SERVER` in `.env`.
- `serve.ps1` died on llama-server's first log line when output was redirected. Windows PowerShell 5.1 turns redirected native stderr into error records, which `$ErrorActionPreference = 'Stop'` made fatal. Fixed by relaxing it around native calls in `serve.ps1` and `download.ps1`.
- With mmap (the default), RAM hit 91–93% and lowering `--n-cpu-moe` made it no better. Windows kept the whole 15.9 GB GGUF resident, including tensors already copied to VRAM.
- The models sit on a SATA hard drive. The cold load with mmap took 7.5 minutes, and the first request ran at 5 tok/s prompt processing while experts paged in.

**Decided.**
- `--load-mode none` for every profile: RAM went from 93% to 74%, and prompt processing rose from 396 to 468 tok/s. Load takes about 90 s from the HDD.
- `-CpuMoe 18` is the default. It leaves about 1.2 GB of VRAM headroom for the desktop. Generation speed barely changes with `--n-cpu-moe` in the 18–20 range (49.7 to 50.9 tok/s).
- Thinking mode is on by default. A short clinical question used about 380 reasoning tokens (about 8 s) before answering, and an answer capped at 400 tokens came back empty. M3 must budget `max_tokens` for reasoning, or turn thinking off per request.
- Sanity check: the model scored CHA₂DS₂-VASc correctly (4) for a 72-year-old woman with AF, hypertension and diabetes, and recommended a DOAC.

## M2: data and retrieval (2026-12-13)

**Measured.**
- Synthea v4.0.0 produced 100 patients (451 MB of FHIR).
- Loaded into Postgres: 6,208 encounters, 4,544 conditions, 104,463 observation rows (blood pressure split into components), 6,760 medication requests and 6,208 notes.
- 37,358 chunks, all embedded.
- Ingestion took 24 minutes: flatten 18 s, Presidio 3 min, chunking 2 s, embeddings 20.5 min on the CPU.
- **Retrieval baseline (hybrid search, bge-small, 200-word chunks, n=100, 36 concepts with at most 5 questions each): recall@5 0.62, recall@10 0.76, MRR@10 0.46.** By kind:

  | Kind | n | recall@5 | recall@10 |
  | --- | --- | --- | --- |
  | Conditions | 49 | 0.61 | 0.73 |
  | Medications | 31 | 0.61 | 0.81 |
  | Procedures | 20 | 0.65 | 0.75 |

  Every question has at least one relevant chunk in the database, so each miss is a retrieval failure. Details are in `evals/results/m2_retrieval_baseline.json`.
- **Same 100 questions, other configurations:**

  | Configuration | recall@5 | recall@10 | MRR@10 |
  | --- | --- | --- | --- |
  | Hybrid with the original full-text query (bug below) | 0.48 | 0.63 | 0.36 |
  | Hybrid, fixed (the baseline) | 0.62 | 0.76 | 0.46 |
  | Vector only | 0.72 | 0.84 | 0.59 |

- **Hand checks:**
  - 20 of 20 Q&A pairs matched the raw FHIR.
  - None of 10 retrieval questions gave the answer away.

**What broke.**
- Java wasn't on PATH (JDK 17 was installed, but the shell was stale). The script now uses `JAVA_HOME` when it's set.
- uv's `--env-file` parser rejected unquoted Windows paths (it reads `\m` as an escape). Paths in `.env` are now single-quoted.
- Click expands `*` against filenames on Windows, so `--select *` turned into a list of repo files. The asset names are now listed explicitly.
- Dagster rejects the `context` annotation when `from __future__ import annotations` turns it into a string. Removed that import from `assets.py`.
- spaCy NER tagged lowercase clinical terms as identifiers (`covid-19` and `mrna` as LOCATION, `bee venom` as PERSON) and missed Synthea names like `Adán600`. Fixed with a per-patient name deny list, by dropping NER hits with no uppercase letter, and by not redacting URLs.
- Postgres renders `note_date` in UTC, which shifted evening visits a day forward. Chunk headers now take the date from the note's first line.
- **Full-text bug, found by hand searches after the first baseline (recall@10 0.62).** The keyword query ORs its terms, and `ts_rank_cd` has no IDF. Every question contains "patient" (in 43% of chunks), so boilerplate Social History chunks, which say "Patient" six times, topped the keyword ranking for every question. Fusion then pushed them above the right chunk. Fixed by dropping query terms that appear in more than 15% of note chunks: each note has about six chunks, so a term found in every note sits near 16.6%. The cutoff was set from the term statistics before re-running the eval.
- **Dataset skew.** 19 of the first 100 retrieval questions were "medication reconciliation", which happens at almost every visit and is easy to retrieve. Capped at 5 questions per concept and regenerated. The cap alone barely moved the old search (0.62 → 0.63).

**Decided.**
- Ingestion runs on the host and compose runs only Postgres, which keeps the WSL2 budget at 8 GB. Postgres is on port 5433 because a native Postgres has 5432.
- No ANN index. Patient-scoped search is an exact scan over about 370 chunks.
- The full-text side ORs the query terms, because natural-language questions never match on AND. It skips terms that are in more than 15% of note chunks.
- Retrieval relevance is note ids + section + mention patterns, not chunk ids, so chunk-size experiments in M5 don't invalidate the dataset.
- Hybrid stays the default even though vector-only scores higher here. These questions share no words with the notes by design, so keyword search can only add noise on this set. Agent queries in M3 will mostly use clinical terms, where keyword search should help. M5 decides with a second question set in clinical wording.
- The remaining misses are mostly clinical synonyms the small embedder doesn't know. "A test of coughed-up phlegm" missed "sputum examination" 5 of 5 times, "borderline high blood sugar" missed "prediabetes" 4 of 5 times, and "a nonsteroidal anti-inflammatory" missed "ibuprofen"/"naproxen" 4 of 5 times. This is the "before" number for the M5 retrieval experiments.
