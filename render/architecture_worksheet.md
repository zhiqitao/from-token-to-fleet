# Architecture Worksheet — machine-readable companion (from *From Token to Fleet*)

This is the fillable/duplicable counterpart to the book's *Architecture Worksheet*
(back matter, Rows 1–8). Use it when you want to record an architecture decision
in a form that can be diffed, versioned, or reused. A practitioner can copy this
file, fill the `answer` column, and keep it with the corresponding ADR.

The same eight rows mirror the worksheet in the book:
Row 1 Requirement, Row 2 Workload, Row 3 Model, Row 4 Compute & memory,
Row 5 Architecture implication, Row 6 Decision record, Row 7 Validation &
operations, Row 8 Economics, reliability & recovery.

Every value carries the book's three-axis evidence label: provenance (`[1P]`
first-party, `[canonical scenario]` the book's own workload, `[2°]` reputable
secondary, `[LAB]` home-lab, `[ILLUSTRATIVE]` worked-example); epistemic status
(FACT / DERIVED / ASSUMPTION / HYPOTHESIS / UNRESOLVED); and measurement status —
the third, orthogonal axis — ANALYTICAL / SCENARIO-DERIVED / MODELED / MEASURED /
UNMEASURED. `[ILLUSTRATIVE]` is a provenance tag only and is never a measurement
status; a canonical-scenario value reports SCENARIO-DERIVED on Axis 3.

| row | field | answer | evidence / source |
|---|---|---|---|
| 1 | Business objective |  |  |
| 1 | Constraints (privacy, region, ops, budget) |  |  |
| 2 | Registered users (or seats) |  |  |
| 2 | Active-user fraction (% of registered) |  |  |
| 2 | Average offered request rate λ_offered (rps) |  |  |
| 2 | Peak offered request rate λ_offered,peak (rps) |  |  |
| 2 | Average admitted request rate λ_admitted (rps) |  |  |
| 2 | Peak admitted request rate λ_admitted,peak (rps) |  |  |
| 2 | Mean KV-residency duration W (s; measured from a trace) |  |  |
| 2 | Reservation mode and geometry (full-context / paged; block size, per-rank shard) |  |  |
| 2 | Mean KV-resident occupancy (λ_admitted·W, requests holding a KV block) |  |  |
| 2 | Input tokens / request |  |  |
| 2 | Output tokens / request |  |  |
| 2 | TTFT budget / SLO |  |  |
| 2 | TPOT budget / SLO |  |  |
| 3 | Model class (dense / MoE, total params) |  |  |
| 3 | Active params / token |  |  |
| 3 | Weight precision; bytes/param |  |  |
| 3 | KV precision; KV per token |  |  |
| 3 | Allocated KV / Weights / Runtime reserves (GB, per-rank memory fit) |  |  |
| 4 | FLOPs / token (prefill, decode) |  |  |
| 4 | Arithmetic intensity (FLOP/byte) |  |  |
| 4 | Ridge point of the hardware |  |  |
| 4 | Compute- or memory-bound? |  |  |
| 4 | MFU (measured) |  |  |
| 5 | So the architecture does X, and not Y, because |  |  |
| 5 | Parallelization strategy |  |  |
| 5 | Batching / serving choices |  |  |
| 6 | Decision |  |  |
| 6 | Alternatives rejected (and why) |  |  |
| 6 | Consequences / monitoring to add |  |  |
| 7 | Quality acceptance metric (eval set; pass/fail threshold) |  |  |
| 7 | Benchmark result (which suite / harness) |  |  |
| 7 | p95 / p99 latency at target load |  |  |
| 7 | Cost per 1M tokens (or per request) |  |  |
| 7 | Failure mode observed |  |  |
| 7 | Monitoring trigger (when to page) |  |  |
| 7 | Revalidation date |  |  |
| 8 | Burst policy (what peak demand is shaped / queued vs served) |  |  |
| 8 | Failure scenario assumed and capacity reserved (N−1, spare) |  |  |
| 8 | Pricing basis: $/GPU-hr, depreciation, ops, power |  |  |
| 8 | Fully-loaded monthly fleet cost (peak and average) |  |  |
| 8 | Availability / SLO error budget (target 9s) |  |  |
| 8 | Test-load trace ID (recorded load generator config) |  |  |
| 8 | Rollback trigger (when to revert the decision) |  |  |
| 8 | ADR reference (which decision record / date) |  |  |

Row 2 notes: the *offered* rate is demand at the edge; the *admitted* rate is
what the host actually accepts — in stable flow the two can be equal even with a
nonempty queue (queue growth is not a rate difference); instantaneous admissions
may differ. `W` is the mean KV-holding time in seconds, and Little's law takes that
mean, never a p95/p99. The reservation row records both the mode (full-context or
paged) and the KV geometry that sets bytes per token — block size, per-rank shard,
and layers × KV-heads × head-dim × KV precision; `W` is recorded only from a
measured residency time, not a chosen one.

Row 3 notes: allocated KV, weights and runtime reserves (CUDA graphs, workspace,
fragmentation) are recorded together as one per-rank figure, because only their sum
against HBM per GPU answers whether a rank fits; the Row 2 reservation mode and
geometry set how much KV must be reserved before a request can be admitted.
