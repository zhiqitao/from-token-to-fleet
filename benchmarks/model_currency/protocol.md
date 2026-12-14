# Protocol — DGX Spark model-currency case study (M07)

Status: **protocol only, unexecuted.** No number in this file is a measurement.

## 0. Question the study must answer

Does a 2×DGX-Spark deployment of a current mid-size model (a) fit, (b) meet an interactive latency and throughput budget, and (c) preserve task quality against the same checkpoint served on a single larger node? The answer must be reproducible from `results/raw/` alone.

## 1. Stages

| Stage | Question | Deliverable | Gate to next stage |
|---|---|---|---|
| **1 — single-device fit** | Which checkpoints fit one Spark (unified memory) at which precision, with what usable KV headroom? | `results/summary.csv` rows: `fit` per (model, precision, context) | at least one configuration reaches 8K context without OOM and without swap |
| **2 — throughput / latency + task quality** | What are prefill and decode rates, TTFT and inter-token latency at 1/4/8 concurrent streams, and does quality hold? | per-run JSONL + quality table (`quality_pass` per item) | decode ≥ target tok/s and quality ≥ baseline − tolerance on the frozen workload |
| **3 — two-system** | Does splitting across two Sparks (pipeline or tensor parallel over the interconnect) improve the budget, and at what communication cost? | comparison table vs Stage 2, same workload | improvement is outside the run-to-run CI, or the negative result is recorded |
| **4 — small ADR** | Which placement does the evidence support for a 70B-class and a 27B-class workload? | `adr.md`, decision + rejected alternatives + evidence pointers | ADR cites only `run_id`s that exist on disk |

## 2. Experimental matrix (Stage 1–3)

Fixed factors: identical prompt set per workload; `temperature=0`, fixed `seed`, fixed `max_new_tokens`; three repetitions per cell (report median and min/max, never a single run).

| Axis | Values |
|---|---|
| System | 1× Spark · 2× Spark (Stage 3 only) |
| Model | canonical mid-size dense (≈27B class, e.g. `Qwen/Qwen3.8-27B`) · 70B-class dense (GQA-8) · one MoE (Mixtral-8×7B class) — exact IDs pinned in `manifest.json` |
| Precision | BF16 · FP8 (only where the runtime supports it and the checkpoint is unchanged) |
| Context | 2K · 8K · 32K input (32K only if Stage 1 fit passes) |
| Concurrency | 1 · 4 · 8 streams |
| Workload | `short-chat` (~200 in / 200 out) · `rag-8k` (~8K in / 300 out) · `long-decode` (300 in / 2K out) |

Cells = system × model × precision × context × concurrency × workload. Do not silently drop cells: a cell that cannot run is a row in `results/failures.md` with the reason.

## 3. Raw record — one JSON object per request

`results/raw/<run_id>.jsonl`, one line per request:

| Column | Type | Rule |
|---|---|---|
| `run_id` | string | `YYYYMMDD-HHMM-<stage>-<model_slug>-<prec>-c<ctx>-n<conc>-r<rep>` |
| `model_revision` | string | HF commit SHA; a branch name is invalid |
| `input_tokens` | int | tokenizer-reported, from the same tokenizer revision as the model |
| `first_token_ts` | float | monotonic seconds at first streamed token |
| `last_token_ts` | float | monotonic seconds at final token |
| `status` | enum | `ok` · `oom` · `timeout` · `error` (non-`ok` rows are still written) |
| `quality_pass` | bool | per frozen workload rubric; null when the run did not complete |
| `peak_allocated_bytes` | int | runtime peak allocator counter; if the runtime exposes only reserved memory, log `peak_reserved_bytes` alongside — never substitute one for the other |
| `request_ts` | float | monotonic start, so derived rates are recomputable |
| `output_tokens` | int | counted, not estimated |

Derived columns are computed by `scripts/reduce.py`, never hand-written: `ttft_s = first_token_ts − request_ts`, `decode_tok_s = (output_tokens − 1) / (last_token_ts − first_token_ts)`, `prefill_tok_s = input_tokens / ttft_s`.

## 4. Controls that make it reproducible

- Record runtime build (image digest or `git rev-parse HEAD` of the serving stack), driver version, power/thermal mode, and ambient temperature once per session in `results/raw/<run_id>.meta.json`.
- Warm-up: two discarded requests per cell before measurement.
- Report medians with min/max across the three repetitions; publish the coefficient of variation; flag any cell with > 10 % spread as unstable rather than averaging it away.
- State the quality baseline explicitly (same checkpoint, same prompts, reference harness) — a quality delta without a named baseline is not a result.

## 5. Exit criteria for the manuscript

The case study may enter the book only when: (a) every quoted figure traces to a `run_id` in `results/raw/`; (b) the figure is labelled `[LAB]` with the access date and the pinned checkpoint revision; (c) `results/summary.csv` regenerates byte-identically from the raw files; (d) `adr.md` names the rejected alternative and why.

> **No measurements fabricated; case study deferred pending execution.**
