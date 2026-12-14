# DGX Spark case study — DEFERRED (M07)

**Status: DEFERRED / UNMEASURED.** No measurements exist in this repository, so no case-study numbers appear in the rendered book.

What was scanned and what was found:

| Scan | Result |
|---|---|
| `grep -rn 'DGX\|Spark' render/ design/ review/ --include=*.md` | one prose mention: `design/manuscript/chapter-27/chapter-27.md` L162 ("a fleet of specialized agents on a 2×DGX cluster") |
| `grep -rli 'tokens_per_sec\|first_token\|time_to_first\|latency_ms\|peak_allocated'` (json/csv/md) | hits only in prose chapters and review findings — no measurement dumps |
| `find . -type d -name 'results*'` | none |
| `find . -name '*.csv'` | page/figure ledgers and `render/sources.csv` only — no run data |

The two DGX Spark systems are available to the author, but hardware availability is not evidence. Throughput, latency and quality claims in the book remain `[1P]` vendor-reported or `[canonical scenario][DERIVED]`; the manuscript's `[LAB]` class is reserved for author probes and currently covers capability observations (Ch 27 evidence taxonomy), not serving measurements.

## Where the protocol lives

- `benchmarks/model_currency/README.md` — status, proposed structure, fill rules
- `benchmarks/model_currency/protocol.md` — Stage 1–4 gates, experimental matrix, raw columns (`run_id`, `model_revision`, `input_tokens`, `first_token_ts`, `last_token_ts`, `status`, `quality_pass`, `peak_allocated_bytes`), reproducibility controls
- `benchmarks/model_currency/manifest.json` — machine-readable protocol, `"measurements": []`
- `benchmarks/model_currency/results/summary.csv` — header only
- `benchmarks/model_currency/adr.md` — Stage-4 ADR template, deliberately undecided

**No measurements fabricated; case study deferred pending execution.** When a run lands, the case study enters the book only via the exit criteria in `protocol.md` §5.
