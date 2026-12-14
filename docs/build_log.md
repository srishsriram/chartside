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
