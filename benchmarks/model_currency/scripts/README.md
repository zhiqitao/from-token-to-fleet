# Scripts

Implemented in this pass; **executed only in dry-run / consistency mode** — no cell has been run, so there are still no measurements.

| Script | Status | What it does |
|---|---|---|
| `run_cell.py` | implemented, not run against a server | Executes one matrix cell against an OpenAI-compatible endpoint. Writes `results/raw/<run_id>.jsonl` (one JSON object per request) and `<run_id>.meta.json` (runtime build, driver, power mode, ambient temperature). Non-`ok` rows are written as data, not raised. `peak_allocated_bytes` is `null` with `peak_source: "unavailable"` when no allocator counter is configured — never estimated from model size. `--dry-run` resolves a cell and writes nothing. |
| `reduce.py` | implemented | Reads `results/raw/*.jsonl` only; emits `results/summary.csv` deterministically (fixed sort, rounding and timestamp selection). Status != `ok` counts in its status column and is excluded from latency columns. Empty `results/raw/` → header-only CSV, which is the correct output today. |
| `check_manifest.py` | implemented, run 2026-12-13 | Verifies scaffold consistency: raw rows vs manifest, deferred status, unresolved checkpoint pins. Latest output: `PASS scaffold consistent (raw_rows=0, manifest status='deferred') — this is not a measurement result`; `NOTE pending checkpoint pins ... ['dense-70B GQA-8']`. |
| `fit_probe.sh` | implemented, not run | Stage-1 sweep: loads each (model, precision, context), records `status` plus peak memory, decides which Stage-2 cells are runnable. |

Reproduce the current state (run from the **repo root** — path arguments are repo-relative, so running from inside this directory creates a stray nested `benchmarks/model_currency/benchmarks/...` tree):

```bash
cd /path/to/from-token-to-fleet
python3 -m py_compile benchmarks/model_currency/scripts/*.py benchmarks/model_currency/workloads/build_workloads.py
python3 benchmarks/model_currency/scripts/check_manifest.py   # exits 0, prints the PASS line above
python3 benchmarks/model_currency/scripts/reduce.py           # raw_rows=0 -> header-only summary.csv
```

A green `check_manifest.py` says the *scaffold* is consistent. It is not evidence, and it does not become evidence until `results/raw/` holds real rows.
