# Quality rubric — what makes `quality_pass` true

This gate exists for one reason: a throughput number from a model that answers
wrongly is not a result. It is deliberately **not** a benchmark. It cannot rank
model families, and no score from it may be printed as a comparison.

## What a row must satisfy

`quality_pass = true` only when every item in the workload file graded, and the
pass rate is at or above the threshold for that workload:

| Workload | Items | Pass threshold | Rationale |
|---|---|---|---|
| `short-chat` | 30 | ≥ 0.90 | conversational, near-deterministic at `temperature=0` |
| `rag-8k` | 15 | ≥ 0.80 | grounded answering; allows one retrieval-grounded miss |
| `long-decode` | 10 | ≥ 0.90 | instruction retention over 2K output tokens |

A workload below threshold yields `quality_pass = false` for the whole cell, so
`reduce.py` reports a low `quality_pass_rate` and `check_manifest.py` can hold the
cell out of any prose claim. A cell with no graded items reports `""`, never `1.0`.

## Grading rules

1. **Mechanical only.** Each workload item carries `rubric` with either
   `must_contain` (all substrings, case-insensitive) or `regex`. No model-graded
   rubric, no human judgement call, nothing that cannot be recomputed offline.
2. **Deterministic sampling.** `temperature=0`, `seed=0`, fixed `max_new_tokens`.
   If the runtime does not honour `seed`, that is recorded once in the run's
   `.meta.json` and the cell is marked unstable, not silently re-rolled.
3. **Grounded items carry their answer.** `rag-8k` fixtures embed the fact to be
   recovered in the retrieved context, so `must_contain` tests retrieval-conditioned
   answering, not memorisation.
4. **Failures are data.** A false from truncation, refusal or repetition is
   recorded as-is. Regrading with a looser rubric invalidates the run's `run_id`.
5. **No cross-precision regrading.** A BF16 pass and an FP8 pass are separate
   rows even when the prompts and rubric are identical — the precision is part of
   the cell identity.

## What it does not establish

- Not a KL/perplexity measurement against the reference checkpoint (that would be
  `[LAB][DERIVED]` and needs a distribution, not 55 prompts).
- Not evidence about long-tail quality or safety.
- Not transferable to another workload: a pass here licenses *timing* a deployment,
  nothing else.
