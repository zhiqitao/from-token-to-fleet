# ADR-0001 — Placement of a mid-size and 70B-class model on DGX Spark hardware

| Field | Value |
|---|---|
| Status | **PROPOSED — not decided, no evidence** |
| Date | — (to be set at Stage 4) |
| Deciders | — |
| Evidence | none; `results/raw/` is empty |
| Supersedes | — |

## Context

(Fill at Stage 4.) The question is whether a workload is best placed on one Spark, split across two, or kept on a larger node — and what the latency, throughput and quality cost of each option is.

## Decision

**Undecided.** No ADR is valid before Stages 1–3 produce raw traces. Writing a decision here now would be an opinion dressed as an architecture record.

## Options considered (to be scored against Stage 2/3 data)

1. Single Spark, reduced precision.
2. Two Sparks, pipeline-parallel split.
3. Two Sparks, tensor-parallel split (interconnect-limited).
4. Retain a larger node / hosted endpoint.

## Consequences

(To be filled: the accepted trade-off, the workload envelope within which it holds, and what would reopen the decision.)

## Evidence register (to be filled)

| Claim in this ADR | run_id | Figure/table in manuscript |
|---|---|---|
| — | — | — |

> No measurements fabricated; case study deferred pending execution.
