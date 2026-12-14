# Chapter 8 — Compute

## The Architect's Question

After chapters on tokens, workloads, and memory, the architect naturally asks: *how much compute does this actually require, and at what point does the hardware cease to be the limiting factor?* This chapter gives us the FLOP-scale arithmetic, the arithmetic-intensity roofline, and the utilization framework that lets us answer that question without guessing. We will move from per-token FLOPs to prefill PFLOP counts to sustained MFU on real hardware, and then to the roofline that tells us whether a given layer is compute-bound or memory-bound — the difference that decides whether we should reach for batching, quantization, or a different hardware generation. Throughout, the arithmetic anchors to the canonical enterprise-Q&A RAG scenario (Ch 4, Table 4-2): ~10 rps average / ~40 rps peak traffic, with 70B FP16 weights and an 8×H100 host. KV cache per-token figures are referenced at FP16 (~2.62 MB/token, i.e. 2.5 MiB) unless an 8-bit (~1.31 MB/token, 1.25 MiB) variant is explicitly stated.

## 1. Concept

Compute in a language model is priced in floating-point operations, or FLOPs. Every matrix multiplication, every attention-score computation, every activation function evaluation contributes to the total. The architect's first principle is that FLOPs scale linearly with parameter count and token count for projection-dominated work (~2N per token), while attention adds a term quadratic in context length (~4·n_layers·L²·d, where d is the model hidden dimension, d = n_heads × d_head = 8192 here; the term counts both the QK^T and AV matmuls for full dense attention and excludes projections and softmax; derived in §8.3 (Table 8-1) and Ch 22) — the hardware ridge point and the kernel's arithmetic intensity decide the efficiency of both.

For a dense transformer layer, the dominant cost is the matrix multiplication — the attention-score and value-aggregation matmuls, and the MLP projections. A single multiply-add counts as two FLOPs (FP16 affects throughput, not this count). The per-token cost is therefore approximately 2 ×N FLOPs where N is the number of active parameters. This is the arithmetic baseline: every token processed costs roughly two floating-point operations per parameter.

### Fewer sequential evaluations can mean more total work

*Implementation observations: 2026-10-28. The work counters below are illustrative, not measured performance.*

For an iterative language generator, the approximately 2N projection-cost rule applies to processed positions, not just final output tokens. Let $P_j$ be the active parameter count and $Q_j$ the positions evaluated in network evaluation $j$. A projection-dominated work proxy is

$$F_{\text{projection}} \approx \sum_{j} 2 P_j Q_j.$$

The trace also needs attention pair counts, output-head work, routing, sampling, refresh and verification. For a full dense-attention evaluation over length L, attention work grows quadratically with L. For K active queries over a cached prefix of length C, the attention main term grows with K(C + K), before the architecture's head and layer factors. Reducing the number of recomputed query positions does not eliminate reads of a long prefix. The 2N rule therefore applies to processed positions, not just output tokens: a diffusion-style generator that evaluates 8× positions per step has 8× the projection work even with ¼ the sequential steps — fewer rounds ≠ less total work. Profile the actual position count before quoting FLOPs. [DERIVED][^ch8-2n-example]

Why might the higher-work path still finish earlier? Processing more positions together can reuse loaded weights across more matrix rows and improve low-batch utilization. Why might it lose under load? Optimized AR request batching can already supply those rows, while refinement continues to repeat work. Distributed execution also repeats tensor-parallel collectives and any expert dispatch required by each evaluation. The number of sequential rounds and the total communicated bytes can move in opposite directions. [DERIVED] The low-concurrency case is vendor-reported rather than re-measured here: Google's DiffusionGemma card reports low-batch generation speed while warning of quality and high-QPS limits ([DiffusionGemma card](https://huggingface.co/google/diffusiongemma-26B-A4B-it/raw/f7f5b7f5fa82ffc52addd066915886d497f5517b/README.md)). [1P][FACT]

MoE adds a working-set issue. Active parameters per token do not equal the union of experts touched by all positions in a parallel block. LLaDA2.2 explicitly limits a block's expert pool before per-token routing ([LLaDA2.2 technical report](https://raw.githubusercontent.com/inclusionAI/LLaDA2.X/main/LLaDA2_2_tech_report.pdf), retrieved 2026-10-28). That bounds an execution working set; it does not make the other resident experts disappear. The useful measurements are expert-union size, dispatch bytes, load imbalance and collective time, alongside active FLOPs. [1P][FACT]; measurement consequence [DERIVED]

The resulting fleet decision follows measured service demand. At a fixed task-quality and latency target, GPU-seconds, successful-request throughput and resident state determine capacity. Output tokens divided by denoising steps do not determine the number of hosts. [DERIVED]

[^ch8-2n-example]: Worked example, illustrative: a 7B-active-parameter model that emits 256 tokens in 32-token blocks and uses eight decoder evaluations per block. There are eight blocks, hence 64 sequential decoder evaluations. The decoder nevertheless evaluates 256 × 8 = 2,048 output positions. Its projection proxy is 2 × 7B × 2,048 = 28.672 TFLOP. A simplified output-only AR counter evaluates 256 positions and gives 3.584 TFLOP. The block example has one quarter as many sequential evaluations but eight times as much output-side projection work. These are different quantities, not contradictory results. [ILLUSTRATIVE][DERIVED] This arithmetic omits prompt encoding, context attention, block-finalization encoding, the output head, refresh, classifier-free guidance, verification and communication. It also simplifies the book's first-token-from-prefill convention. It compares counters, not equal-quality models, and predicts neither a fourfold speedup nor an eightfold end-to-end slowdown. A network-evaluation count must include extra verification passes and the shapes of any combined guidance branches, rather than count only outer sampler rounds. [DERIVED]


### The roofline diagnostic

But FLOPs alone do not tell the full story. The hardware can only execute FLOPs if data is available — weights, activations, and KV cache all compete for the same HBM bandwidth. The arithmetic intensity (FLOP/byte) determines whether a kernel is compute-bound (intensity above the ridge point) or memory-bound (intensity below). This roofline model is the central diagnostic tool of this chapter: it tells us, for any given layer and precision, whether adding compute throughput/resources reduces latency or whether we are already starved for bytes.

> **Three different "bounds" — keep them apart.** Throughout this book, three terms that each name a limit — two ending in "-bound", one in "-constrained" — mean three different things, and conflating them is a real error. **Compute-bound** means performance is limited primarily by arithmetic throughput (the kernel sits above the ridge; the compute units are the bottleneck). **Memory-bandwidth-bound** (what the roofline calls "memory-bound") means performance is limited by memory-transfer bandwidth (the kernel sits below the ridge; it is starved for bytes moving per second). **Memory-capacity-constrained** (often KV-capacity-constrained in long-context inference) means feasible concurrency or context is limited by *how much data fits in HBM* — not by how fast it moves. The canonical RAG workload illustrates all three as distinct constraints: prefill is compute-bound (high intensity), decode is bandwidth-bound (low intensity), and long input raises KV residency, which capacity-constrains how many requests can be resident at once. These regime labels are operating-point properties: they shift with batch size and precision, and in a serving system prefill and decode from different requests overlap on the same devices, so the regimes coexist rather than partition the timeline. "Input-heavy" does **not** by itself mean "memory-bound" — it tends to raise prefill compute *and* KV-capacity pressure, two distinct effects. When the book writes "memory-bound" without qualification, it means *memory-bandwidth-bound* in the roofline sense. Capacity pressure always appears as the explicit form *memory-capacity-constrained* — the book does not use a "-bound" term for it.

### A resource model survives a backend change; an implementation may not

*Backend-documentation observations: 2026-10-28. They do not establish feature availability at the edition's 2026-08-30 cutoff.*

The compute and memory equations apply across accelerator vendors; their constants belong to a specific device and execution path. A peak INT8 dense TOPS figure does not describe BF16 throughput, a sparse peak does not describe a dense workload, and aggregate device memory is not one allocation pool — so the useful comparison starts with the model's operators, resident bytes and communication pattern, then asks which kernels implement those operations on the candidate hardware. [1P] One example: in PyTorch, `torch.xpu` names the Intel GPU device backend, while Intel Gaudi uses a separate `hpu` path, a client NPU can use the OpenVINO NPU plugin, and an engine-native SYCL path can bypass PyTorch — the API name alone does not establish operator support. [1P][FACT] for the stack boundaries; the portability consequence is [DERIVED].[^ch8-backends]

This distinction changes a portability decision. A device API can be available while a required model operator or cache layout is not. Source-level portability therefore reduces one part of migration work. It does not establish feature parity, numerical equivalence or sustained performance. [DERIVED]

[^ch8-backends]: Backend documentation inspected 2026-10-28: [PyTorch XPU getting-started note](https://raw.githubusercontent.com/pytorch/pytorch/5c4886908584029761b579af026dcfb627c84070/docs/source/notes/get_start_xpu.md), pinned revision `5c48869`; [Gaudi PyTorch porting guide](https://docs.habana.ai/en/latest/PyTorch/PyTorch_Model_Porting/Porting_PyTorch_Models_to_Gaudi.html), which allocates tensors as `torch.device("hpu")`; [OpenVINO GenAI documentation](https://docs.openvino.ai/2026/openvino-workflow-generative/inference-with-genai.html); [llama.cpp SYCL backend documentation](https://raw.githubusercontent.com/ggml-org/llama.cpp/8ca4060b7e30e76baaa5670ee1ec1b760b7f8552/docs/backend/SYCL.md), pinned revision `8ca4060`; [HCCL API reference](https://docs.habana.ai/en/latest/API_Reference_Guides/HCCL_APIs/index.html); oneAPI libraries, SYCL execution and Level Zero provide different parts of the software path and none supplies a serving scheduler by itself. Device constants: [Arc Pro B70 datasheet](https://intel.com/content/dam/www/central-libraries/us/en/documents/2026-03/datasheet-b70-gpu.pdf), [Arc Pro B65 datasheet](https://intel.com/content/dam/www/central-libraries/us/en/documents/2026-03/datasheet-b65-gpu.pdf), [Gaudi 3 Accelerator white paper](https://cdrdv2-public.intel.com/817486/gaudi-3-ai-accelerator-white-paper.pdf).


The chapter unfolds by section: §8.1–§8.3 build the core arithmetic (FLOPs per token, prefill PFLOP counts, H100 sustained utilization) and the roofline that explains why prefill is compute-bound while decode is memory-bound, worked through the canonical scenario (70B on 8×H100, TTFT 1.2 s, TPOT ~25 ms); §8.4 turns to measurement, §8.5 to common mistakes, §8.6 to architecture consequences, §8.7 to open questions, and §8.8 closes with a mini-case that threads the prefill/decode divide.

## 2. Mental Model

FLOPs are like the total distance of a trip: they tell us how much work the request requires, not how fast the system can cover it. The ridge point picks which ceiling binds the trip: if the arithmetic intensity is below the ridge, adding more compute throughput (FLOP/s) won't help because we are waiting for data. If we are above the ridge, we are limited by how fast the compute can chew through operations. The roofline chart — attainable performance on the vertical axis (bounded by the hardware's peak TFLOPS), FLOP/byte on the horizontal — is the map that resolves this. Where our kernel lands on that chart decides whether we should profile memory bandwidth or compute throughput.

![Fig 8.1 — Where inference computation and data movement actually live. The figure groups the resources three ways: compute units (tensor cores/ALU); the memory hierarchy, whose levels run from the smallest/fastest/closest (registers, shared memory, L2) to the largest/slower/farther (HBM); and interconnect (GPU interconnect, other GPUs/remote). Inference work maps onto these groups: matrix multiply runs on the tensor cores; model weights and the KV cache are predominantly HBM-resident; FlashAttention restructures attention to tile through on-chip memory and cut HBM traffic; tensor-parallel (TP) communication crosses the GPU interconnect; pipeline-parallel (PP) communication moves activations between pipeline stages. The gradient of speed↔capacity↔distance is why compute, memory bandwidth, memory capacity and interconnect bandwidth are *distinct* architectural constraints — compute, memory and interconnect are separate groups in this figure, not levels of one ladder. **Color key:** blue = compute, orange = memory (registers to HBM), green = interconnect — the colors mark the groups, and only the memory hierarchy is a smallest-to-largest ladder. **Schematic note:** the vertical ordering is a *relative* speed/capacity/distance ranking, not a measured timing scale — the gaps between levels are not to scale. [ILLUSTRATIVE conceptual]](figures/fig-08-0802.png)

*Read this figure together with the roofline:* the roofline's vertical axis (peak TFLOPS) is set by the hardware ceiling, while a kernel's horizontal position (FLOP/byte) is set by its arithmetic intensity, which depends on the kernel's data reuse and tiling — including how much data it keeps on-chip — not merely on the nominal memory level. A kernel is compute-bound when its arithmetic intensity sits above the ridge point (keeping data on-chip raises that intensity); it is bandwidth-bound when its intensity sits below the ridge, so it must stream large tensors from HBM faster than the bytes can move. So the "bound" classification of Ch. 8 is not a property of the model alone — it follows from where the model's weights and the KV cache happen to be resident, and how much of the computation a kernel can keep on-chip. Ch. 15's FlashAttention discussion is exactly this ladder in action: keep more of the tile on-chip, move fewer bytes between HBM and the compute units.

## 3. Worked Example: Canonical Scenario Arithmetic

The canonical scenario (Ch 4, Table 4-2) is an enterprise Q&A system: the canonical 80-layer, hidden-8192, full-MHA 70B reference (a 70B-class dense model), FP16 weights (~140 GB), 1 host with 8×H100-class GPUs (80 GB each), average prompt 1,200 tokens + 8K retrieved context (~9.2K input), 300-token output, TTFT budget 1.2 s (retrieval ~120 ms + prefill), TPOT budget ~25 ms/token.

*Scope.* "1 host with 8×H100" here is a **per-host / per-request** feasibility container (does one host meet one request's latency and memory SLO). It is **not** a claim that one host absorbs the 40 rps peak arrival rate — as Ch 17 derives, that peak puts in-flight concurrency λ·W ≈ 344 at the ~8.6 s service time, far above one host's KV-residency ceiling (C ≈ 17.5, conservative integer floor 17), so the full-utilization KV-residency floor is ~21 hosts (Ch 17's floor-17 screen), while at the 70% × 95% policy the fleet is 31 working / 32 total — Table 17-1). The compute/roofline arithmetic of this chapter answers the per-request and per-host-shard question; the fleet question is a separate multiplication that Ch 17 performs (with the cost basis in Ch 16). We keep them distinct because each requires measuring against a different quantity (a latency budget vs an arrival rate).

### FLOPs per token

For a 70B-parameter dense model in FP16, the per-token forward FLOP count is approximately:

$$
\text{FLOP/}_{\text{token}} \approx 2 \times N = 2 \times 70 \times 10^9 \approx 140 \text{ GFLOP/token}
$$

[DERIVED: 2 FLOPs/parameter × 70 ×10⁹ params; standard dense-forward arithmetic, which is the same 2×N rule that gives, e.g., a 175B dense model 2 × 175 × 10⁹ ≈ 0.35 TFLOP/token]

This applies to both prefill and decode: each token that enters the forward pass costs ~140 GFLOP. The distinction between prefill and decode is not in the per-token FLOP count but in the data movement pattern — prefill reads the full context once, while decode re-reads weights per decode step (a **batch-1-equivalent** read per sequence, amortized across the batch at batch > 1).

**Scope of this qualification: alternative execution paths.** The cited implementation reports were inspected on 2026-10-28. The 2N estimate (two FLOPs per parameter — the 2 ×N rule above) applies to the parameterized matrix work in a specified execution path. It does not account for all history-dependent attention, indexing, routing, or repeated-depth computation. A shared core executed several times reuses weights but repeats arithmetic. A phase-dependent architecture can also activate different paths during prefill and decode. The parameter estimate therefore needs a phase and an execution count before it enters the roofline analysis. None of this changes the canonical arithmetic below: the reference model is a standard autoregressive dense transformer, evaluated once per token, so the 2 × N × L prefill count holds for it. Apply the execution-count correction only when the serving path repeats or branches the network. ([DeepSeek-V4.1-Flash technical report](https://huggingface.co/deepseek-ai/DeepSeek-V4.1-Flash/resolve/main/DeepSeek_V41_Tech_Report.pdf); [Huginn model card](https://huggingface.co/tomg-group-umd/huginn-0125/raw/main/README.md) and [Geiping et al., arXiv:2502.05171](https://arxiv.org/abs/2502.05171) for recurrence-aware cache and per-token adaptive compute). [1P][FACT] for the phase-dependent mechanisms; the execution-count qualification is [DERIVED].

### A small execution-budget example

An illustrative work model makes the distinction precise. Let `C` be fixed work outside a repeated core, `F` the work of one core pass, and `r` the executed pass count. Ignore decision overhead for this first estimate. Total work is `C + rF`; the unique core weight inventory remains unchanged as `r` changes. If `C = 1` work unit and `F = 2` work units, four passes cost 9 units and three passes cost 7. Omitting one of four passes removes 25% of core work but only `2/9`, approximately 22.2%, of total work. The units are illustrative operation-budget units, not milliseconds, FLOPs measured on a device, or a model benchmark. [ILLUSTRATIVE][DERIVED]

Selecting pass 3 after executing pass 4 still costs 9 units in this model. A real stopping check adds overhead, and lower work does not guarantee proportionally lower wall time. Small batches can underfill kernels. State movement, synchronization and memory stalls can dominate. A quality-preserving reduction in actual core executions is necessary evidence for a compute saving; a selected exit index alone is insufficient. [DERIVED]

Communication follows the executed path as well. If each core pass uses tensor-parallel collectives, repeating the core repeats those collectives unless a specific implementation changes the schedule. Weight sharing does not share their results across different hidden inputs. If MoE routing is also present, expert dispatch adds a separate traffic term; it cannot be inferred from the number of depth passes alone. Neither a shared parameter count nor a lower active-parameter count establishes the communication time. The deployment record must identify placement, parallel strategy, tensor sizes and the actual overlap achieved. [DERIVED]

### Prefill PFLOP for 9.2K input

For a single request with 9.2K input tokens, the prefill FLOP cost is:

$$
\text{prefill FLOPs} \approx 2 \times N \times L = 2 \times 70 \times 10^9 \times 9.2 \times 10^3 \approx 1.29 \text{ PFLOP}
$$

[DERIVED: 2 × N × L where N=70B, L=9,200; the figure is large because every input token is processed through the model's parameterized layers (2NL); attention adds a separate quadratic term; this is the linear term only — attention adds ~17% at 9.2K (case (ii), below); it is a one-time cost per request, not a sustained rate]

*Accuracy of the 2 ×N × L approximation.* This linear prefill count omits the quadratic attention term, $\approx 4 \times n_\text{layers} \times L^2 \times d$. At the canonical 9.2K context that correction is small — roughly **+17%** of the 1.29 PFLOP — so the 2NL roofline is a sound teaching baseline there.

**The ONE prefill-FLOP accounting convention used in this book.** Chapters 8, 15, 16, 17, 20 and 22 name the same three cases, and every prefill FLOP figure and every prefill host count states which case it uses:

- **(i) linear-only lower bound** — 2N·L = **1.288 PFLOP** per 9.2K request (excludes attention);
- **(ii) full-square attention upper/conservative model** — 2N·L + 4·n_layers·L²·d = **1.5099 PFLOP**, **+17.23%** over (i); a *full-square* (un-masked) attention-work approximation;
- **(iii) causal-triangle kernel sensitivity** — 2N·L + 2·n_layers·L²·d = **1.3989 PFLOP**, **+8.61%** over (i): a causal mask performs half the attention-pair work of (ii).

But the omission grows with context: at 32K the attention term is ~**+60%** of the linear term (case (ii); ~+30% under case (iii)) and at 128K it *dominates* (~2.4× the linear term, ≈+240%; ~1.2× under case (iii)). An architect sizing long-context prefill must add the quadratic term or measure it; the Unknowns section returns to this.

At 10 requests/s, the sustained prefill throughput demand is:

$$
\text{prefill demand} = 1.29 \times 10^{15} \text{ FLOP} \times 10 \text{ rps} \approx 12.9 \text{ PFLOP/s}
$$

[DERIVED]

**Table 8-1** — Per-token FLOP cost, prefill PFLOP, and the derived prefill and roofline rates for the canonical 70B workload. *(Per-token FLOP and prefill PFLOP computations are [canonical scenario][DERIVED] from 2 × params × tokens; hardware peaks [1P: vendor datasheet] or [1P][FACT]; the 30–40% MFU range is [2°: industry benchmarks]; the ~295 FLOP/byte ridge is [1P][DERIVED] = 989 TFLOPS ÷ 3.35 TB/s (both inputs first-party).)*

| metric | value | derivation |
|---|---|---|
| per-token FLOPs (forward) | ~140 GFLOP/token | 2 ×70B params [DERIVED; standard dense-forward arithmetic — the same 2×N rule gives 175B ≈ 0.35 TFLOP/token] |
| prefill FLOPs for 9.2K input (linear only) | ~1.29 PFLOP | 2 ×70 ×10⁹ × 9.2 ×10³ [DERIVED; **case (i) parameterized-linear lower bound — excludes the quadratic attention term**, see Ch 22] |
| prefill FLOPs for 9.2K input (full-square, conservative) | ~1.5099 PFLOP | 1.288 + 4 ×80 ×9,200² ×8,192 = 1.288 + 0.2219 [DERIVED; **case (ii) — full-square (un-masked) attention work, +17.23%**] |
| prefill FLOPs for 9.2K input (causal-triangle sensitivity) | ~1.3989 PFLOP | 1.288 + 2 ×80 ×9,200² ×8,192 = 1.288 + 0.1109 [DERIVED; **case (iii) — causal mask halves the attention-pair term, +8.61%**] |
| sustained prefill demand @ 10 rps | ~12.9 PFLOP/s | 1.29 PFLOP × 10 [DERIVED; **case (i)** — case (ii) gives ~15.1 PFLOP/s] |
| H100 peak FP16 TFLOPS | ~989 TFLOPS [1P: NVIDIA H100 datasheet] | NVIDIA H100 SXM5 datasheet, without sparsity |
| H100 sustained MFU (typical) | 30–40% [2°: industry benchmarks] | ~346 TFLOPS sustained at 35% MFU |
| prefill throughput per GPU | ~2,472 tokens/s | 346.15 TFLOPS ÷ 140 GFLOP/token = 2,472.5 → 2,472 [DERIVED; **per-GPU scope; case (i) linear-only, 140 GFLOP/token** — including case (ii) full-square attention at 9.2K gives ~2,110 tokens/s] |
| prefill throughput per host (8×H100) | ~19,800 tokens/s | 2,472.5 tokens/s per GPU (unrounded) × 8 = 19,780 ≈ 19,800 [DERIVED; **idealized aggregate, before TP/system loss; case (i) linear-only** — including attention at 9.2K ~16,900 tokens/s] |
| H100 ridge point (dense FP16) | ~295 FLOP/byte | 989 ÷ 3.35 [DERIVED: peak TFLOPS ÷ HBM bandwidth] |

*All figures trace to the canonical scenario (Ch 4, Table 4-2) and validated sources; none are measurement claims.*

*Precision convention in this table.* Approximate figures carry three significant figures (for example ~1.29 PFLOP, ~19,800 tokens/s). The two case (ii) and case (iii) rows print four decimal places (1.5099, 1.3989) because those totals are exact sums of the stated inputs, and the same unrounded values carry into the Ch 15/17/20/22 screens. Read the extra digits as arithmetic bookkeeping, not as a claim of measured precision: the 70B parameter count, the 9,200-token input and the 80-layer geometry are themselves planning values from Table 4-2.

This is the prefill compute demand. An 8×H100 node can sustain some fraction of this at MFU (model FLOPs utilization), which we estimate next.

### Sustained vs. peak: H100 MFU

NVIDIA H100 SXM5 lists ~1,979 TFLOPS FP16 Tensor Core peak "with sparsity" and ~989 TFLOPS FP16 peak without sparsity [1P: NVIDIA H100 datasheet]. In practice, sustained model FLOPs utilization (MFU) for a well-tuned transformer workload typically runs at 30–40% of peak on H100 [2°: industry benchmark reports, derived from real kernel profiles]. The 35% point used throughout this section is an explicit **[ASSUMPTION]**, not a measured value — §8.7 notes that no systematic MFU atlas exists — so every host count below is traceable to it. Sensitivity: 25% MFU → ~247 TFLOPS → ~1,766 tokens/s per GPU, ~14,100 per host, ⌈368,000 ÷ 14,100⌉ = 27 hosts at peak case (i); 35% → ~346 TFLOPS, ~19,800 per host, 19 hosts; 45% → ~445 TFLOPS, ~25,400 per host, 15 hosts. At 35% MFU:

$$
\text{sustained} = \text{peak} \times \text{MFU} = 989 \text{ TFLOPS} \times 0.35 \approx 346 \text{ TFLOPS}
$$

[1P][2°][DERIVED: vendor peak (1P) × typical MFU (2°) — the MFU range is a secondary, empirical figure, so the sustained value inherits the provenance of its weakest input, the 2° MFU, while the peak is first-party]

**Scope matters here.** The 346 TFLOPS figure is the sustained rate of a *single* H100, and the 2,472 tokens/s derived from it is therefore a **per-GPU** number. The canonical host is an *8×H100* node, so we must not multiply demand by a per-GPU rate as if it were per-node. Track the scope explicitly as we scale.

Per **GPU** (one H100 at 35% MFU):

$$
\text{prefill tokens/s (per GPU)} = \frac{346.15 \text{ TFLOPS}}{140 \text{ GFLOP/token}} = 2{,}472.5 \approx 2{,}472 \text{ tokens/s}
$$

[DERIVED: 989 TFLOPS × 0.35 = 346.15 TFLOPS; 346.15 ÷ 140 = 2,472.5, quoted as ~2,472 — the same planning rate Ch 4 §4.8, Ch 17 and Ch 20 print as ~2,472; **per-GPU scope**]

Per **host** (8×H100, idealized before TP communication, imbalance, and kernel/system overhead):

$$
\text{prefill tokens/s (per 8×H100 host)} = 8 \times 2{,}472 \approx 19{,}800 \text{ tokens/s}
$$

or, equivalently, `8 × 346.15 TFLOPS ≈ 2.77 PFLOPS` sustained ÷ 140 GFLOP/token (19,780 before the 19,800 rounding). [DERIVED: per-GPU × 8; **idealized aggregate, first-order only**]

For 10 rps with 9.2K input tokens each, the prefill demand is ~92,000 tokens/s (from the canonical workload). At ~19,800 tokens/s per host, we would need roughly:

$$
n_\text{hosts} = \frac{\text{tokens/s demand}}{\text{tokens/s per host}} = \frac{92{,}000}{19{,}800} \approx 4.6 \to \sim 5 \text{ hosts}
$$

[DERIVED: token demand ÷ per-host prefill throughput; **idealized aggregate**]

At the peak 40 rps (368,000 tokens/s) the same arithmetic gives ~18.6 → **19 hosts under case (i)**. The screen depends on the FLOP-counting case, so all three are stated (35% MFU; host = 8 × 0.989 PFLOPS × 0.35 = 2.7692 PFLOP/s):

| FLOP-counting case | prefill FLOP/request @9.2K | peak demand @40 rps | hosts = ⌈demand ÷ 2.7692 PFLOP/s⌉ |
|---|---|---|---|
| (i) linear-only lower bound | 1.288 PFLOP | 5.152 ×10¹⁶ FLOP/s | ⌈18.60⌉ = **19 hosts** |
| (iii) causal-triangle sensitivity | 1.3989 PFLOP | 5.596 ×10¹⁶ FLOP/s | ⌈20.21⌉ = **21 hosts** |
| (ii) full-square conservative | 1.5099 PFLOP | 6.040 ×10¹⁶ FLOP/s | ⌈21.81⌉ = **22 hosts** |

Under case (ii) the compute screen **binds above** the KV-residency / Little's-Law fleet sizing derived in Chapter 17 (⌈344/17⌉ = 21 hosts at peak, the full-utilization screen; 31 working / 32 total at the 70% × 95% policy), so the capacity floor is the *max* of the named screens — **21 hosts under case (i) and case (iii), 22 under case (ii)** (*marginal* screens only: the joint prefill+decode FLOP/HBM constraint is separate, Ch 17 §17.4.2) — with the cost basis in Chapter 16 pricing both (~$155,816.93/mo ≈ $24.97/1K at 21 hosts; ~$162,760.59/mo ≈ $26.08/1K at 22 — illustrative included-cost on the canonical 6.24M-req/mo basis, Ch 16; the two totals do not scale linearly with host count: each host adds ~$6,943.67/mo of capex and energy while the $10,000/mo staff allocation is fixed, Ch 16). That the two screens land within one host of each other for cases (ii) and (iii) — two for case (i) — is the useful cross-check that they point at the same order of fleet. **Host counts, scannable (Ch 16/17).** Full-utilization compute screens, cases (i) / (iii) / (ii): **19 / 21 / 22**. The policy behind them, stated once (Ch 16/17, Table 17-1), uses one symbol per factor: u = 0.70 utilization target, ρ = 0.95 throughput-efficiency derating (load-balancer/scheduling), applied independently. Symbols, once: $N_\text{dem}$ = the **unrounded** host-equivalent demand (peak demand ÷ per-host capacity — 18.60 / 20.21 / 21.81 for the three prefill screens, 344 ÷ 17 ≈ 20.24 for the KV screen); $N = \lceil N_\text{dem} \rceil$ = the full-utilization host count (**19 / 21 / 22**, the screen above — an *input* to the policy, not the fleet); $C$ = per-host capacity (2.7692 PFLOP/s of prefill, or 17 whole-context KV slots); $u$ = 0.70; $\rho$ = 0.95; $N_\text{spare}$ = 1 host held for failure reserve. **The policy (Table 17-1) applies $u$ and $\rho$ to the unrounded demand and ceilings once, at the end:** working = ⌈$N_\text{dem}$ ÷ ($u$ × $\rho$)⌉ = ⌈$N_\text{dem}$ ÷ 0.665⌉ and **total = working + $N_\text{spare}$ = working + 1**. Written as working/total pairs: case (i) ⌈18.60 ÷ 0.665⌉ = ⌈27.97⌉ → **28 working / 29 total** (and 31/32 for the fleet, the $N$ = 21 KV screen); case (iii) ⌈20.21 ÷ 0.665⌉ → **31 / 32**; case (ii) ⌈21.81 ÷ 0.665⌉ → **33 / 34**; the KV-only ⌈20.24 ÷ 0.665⌉ → **31 / 32**. (The shortcut ⌈$N$ ÷ 0.665⌉ on the *rounded* count returns the same pairs for these four cases, which is why it is tempting — but it is not general: it ceilings the demand twice, so it can land a host high *or* low. A demand of 18.99 hosts, for instance, reads 28 working under the shortcut against 29 under the policy — the pre-rounded count hides the fractional headroom the derate is supposed to consume.) The utilization-only screen ($\rho$ = 1, no spare) reads ⌈$N_\text{dem}$ ÷ 0.70⌉ — **29 working for KV-only (30 provisioned with the spare)**, 32 for case (ii) — and is reported as a floor, not a deployment count. All of these are illustrative planning screens under the stated FLOP-counting case and the 35% MFU assumption — NOT measured SLO-goodput.

**Honest boundary on both numbers.** The per-GPU `2,472 tokens/s` is itself an *analytical* figure at an assumed 35% MFU — not a measured throughput. The `8×` aggregate (`~19,800`/host) is a **theoretical first-order estimate** that assumes perfect tensor-parallel scaleout: it does **not** account for TP communication, per-rank load imbalance, kernel inefficiency under a given batch, or scheduling/system overhead. It is an upper-bound analysis value, not a servable goodput. Actual reachable prefill throughput must come from benchmark goodput under the target workload (Chapter 14). Treat both numbers as scope-disciplined *models*, never as measured capacity — and treat every host count they produce (listed in the preceding paragraph) as an **illustrative planning screen under its stated FLOP-counting case and the 35% MFU assumption, not measured SLO-goodput**.

**The 1.08 s budget versus the 35% planning rate.** The canonical prefill takes about 1.08 s for 9.2K input tokens (Ch 4) — a rate of 9,200 ÷ 1.08 ≈ 8,519 input tokens/s on the request leg, which is 1.288 PFLOP ÷ 1.08 s ÷ 8 GPUs ≈ 149 TFLOPS/GPU ≈ **15% MFU**, not the 35% used above. The two numbers measure different things and must not be mixed: 1.08 s is the *prefill compute budget* inside the 1.2 s TTFT after the ~120 ms retrieval allocation — queueing, scheduling, tokenization and admission overhead are scoped out of it and live in the 1.2 s residual (Ch 4, Table 4-2; Ch 5/6), so the 149 TFLOPS/GPU it implies is a lower bound on the required prefill rate — while ~19,800 tokens/s/host is the *sustained planning rate* for capacity arithmetic. Size the host screens against the planning rate; if a deployment sustained only the 1.08 s-implied rate, the peak prefill demand of ~51.6 PFLOP/s (1.288 PFLOP × 40 rps) would need 51.6 ÷ 1.19 = 43.4 → ⌈43.4⌉ = **44 hosts**, not 19 (the 1.19 PFLOP/s divisor is the whole-host rate: 8 × 149 TFLOPS) — the gap a benchmark (Ch 14) has to close before either number is quoted as capacity. [DERIVED]

This rough sizing illustrates that prefill is FLOP-bound at this scale — its arithmetic intensity sits far above the ridge, so memory bandwidth (HBM at 3.35 TB/s per H100) is sufficient to keep the compute fed if the kernel is efficient. Whether prefill *compute* or KV *residency* is the binding fleet constraint depends on the FLOP-counting case: KV residency binds under case (i); case (iii) is a 21/21 tie; compute binds under case (ii) — both screens marginal, with the joint prefill+decode screen separate (Ch 17 §17.4.2). The ridge point for dense FP16 on H100 is ~295 FLOP/byte (989 ÷ 3.35); the arithmetic intensity of a mature attention kernel sits near or above this ridge, meaning the kernel is compute-saturated rather than bandwidth-starved once the sequence is long enough (attention intensity scales with L; at the canonical 9.2K it sits far above the ridge).

### Decode: bandwidth-bound

![Fig 8.2 — Per-GPU roofline for dense FP16, one H100 vs one H200 (a per-GPU chart, not a host-level one). Compute ceiling and HBM bandwidth are single-GPU quantities here (989 TFLOPS, 3.35 / 4.8 TB/s), so the ridge point and the memory-bound slope are per-GPU. Conventions: a multiply-add counts as **2 FLOPs** (the FMA convention of §8.1); **dense** (no sparsity) FP16; the ceilings are **peak/theoretical** datasheet values, not achieved rates (sustained MFU is 30–40%, §8.3); the plotted prefill (9.2K input), decode (batch=1) and decode (batch B=8, intensity ≈ 8 FLOP/byte) points are **illustrative operating points**, and a kernel's position on the roofline is a *theoretical* bound on its FLOP/byte intensity — it is **not a measured latency**. Prefill (9.2K input) sits to the right of the ridge, on the compute-bound plateau; decode (batch=1) sits to the left, on the memory-bound slope, and continuous batching climbs the slope as batch grows. The ridge *classification* (compute- vs memory-bound) is unchanged by ideal N-way replication because both peak FLOP/s and HBM bandwidth scale with GPU count; host-level attainable performance additionally depends on sharding and communication. [DERIVED from 1P: vendor datasheet]](figures/fig-08-0801.png)

*The roofline: at the canonical long-prompt operating point prefill is compute-bound; at low batch decode is memory-bound.*


*Reading the roofline (summary of Fig 8.2): the dense-FP16 ridge at ~295 FLOP/byte (H100: 989 TFLOPS ÷ 3.35 TB/s) separates the compute-bound region (right) from the memory-bound region (left). Prefill sits far above the ridge — its arithmetic intensity is set by the sequence length (weights read once, reused across all tokens), so it is compute-bound; decode at batch=1 sits at the far left of the chart (~1 FLOP/byte, ~295× below the ridge) and is memory-bound. Batching and quantization shift kernels rightward toward the ridge; the distinction between the two phases is the single most important reading of this chart.*

For decode, the parameterized linear FLOP cost is the same ~140 GFLOP; decode attention adds a context-dependent term (~24 GFLOP/token at 9.2K), about 164 GFLOP/token in total — but the arithmetic intensity drops sharply. Each decoded token re-reads all 70B weights from HBM (a **batch-1-equivalent** weight-streaming read). A 70B FP16 weight matrix is 70 ×10⁹ × 2 B = 140 GB — one full pass reads **140 GB** (batch-1-equivalent), not 280 GB. (The naïve “2 ×70 ×10⁹ × 2 B ≈ 280 GB” double-counts the FP16 footprint: the leading “2” is the FLOPs-per-parameter factor (2N FLOPs/token), which has no place in a byte expression — multiplying it into N × 2 B doubles the FP16 footprint, so writing 2 ×70 ×10⁹ × 2 B counts the weight bytes twice. Any KV-cache reads are a separate term on top; the output projection is already included in the 140 GB weight footprint.) The effective arithmetic intensity at batch 1 is therefore:

$$
\text{arithmetic intensity}_{\text{decode}} \approx \frac{140 \text{ GFLOP}}{140 \text{ GB}} \approx 1.0 \text{ FLOP/byte}
$$

[DERIVED; a minimum-bytes model, hence an upper bound on intensity — real kernels also read activations and KV, so measured intensity is typically below this and heavily dependent on fusion and cache residency]

**Units, and the batched form.** GFLOP ÷ GB is already FLOP/byte. The 10⁹ in each unit cancels, so the ratio needs no further conversion. The 1.0 FLOP/byte value is the B = 1 case. At batch B, one weight pass serves B tokens, so the weight-only intensity is:

$$
\text{arithmetic intensity}_{\text{decode}}(B) \approx \frac{140 \text{ GFLOP} \times B}{140 \text{ GB}} \approx B \text{ FLOP/byte}
$$

Only the FLOP side carries the ×B. The 140 GB weight stream is read once per step at every batch size. A reader who scales the numerator alone gets the batch-1 value and understates intensity by a factor of B.

This is well below the H100 dense-FP16 ridge of ~295 FLOP/byte, meaning single-stream decode is overwhelmingly memory-bandwidth-bound. Throughput improves with batching because the weight-reread amortizes across tokens — decode intensity ≈ batch size (weight-only, the B-term above), so at batch=32 the effective intensity is ~32 FLOP/byte, still ~9× below the 295 ridge (compute-bound decode needs batch ≈ 295 at FP16 — weight-only first-order estimate; FP8 weights halve the bytes but also double the peak, so the ridge doubles to ≈591 FLOP/byte and the required batch is unchanged — quantization raises achieved bandwidth utilization, it does not move the classification), and TFLOP/s utilization increases accordingly. **KV-read caveat:** the weight-only intensity above omits the per-sequence KV re-read: 2.62 MB/token × 9,200 tokens ≈ 24.1 GB (FP16, full-MHA; Ch 7, Table 7-1). Including it, the decode intensity for batch b is I(b) = (164.1 GFLOP × b) ÷ (140 GB + 24.1 GB × b), where 164.1 GFLOP = 140 GFLOP projection + 24.1 GFLOP attention at 9.2K (4·n_layers·L·d). The quotient stays in FLOP/byte for the same reason as above (GFLOP ÷ GB). The 24.1 GFLOP and the 24.1 GB coincide by construction: both scale as 4·n_layers·d·L, the FLOPs counting two matmuls at two FLOPs each and the bytes counting two FP16 tensors at two bytes each. As b→∞ the KV term dominates the denominator, so I(b) *saturates* at 164.1 ÷ 24.1 ≈ **6.8 FLOP/byte** (b=32 gives ~5.8) — far below the 295 ridge. This is a weight-plus-KV-traffic bound; it omits activation traffic, so it is an upper bound on measured intensity. So with the KV term, decode stays bandwidth-bound at every batch size; the "batch ≈ 295" figure is the weight-only first-order estimate (valid when the KV re-read is small relative to the weight stream, e.g. short contexts or KV quantization). This is why continuous-batching systems (Orca, vLLM) prioritize batch growth: it is the primary lever for pushing decode arithmetic intensity toward the ridge (on the weight-only term).

*Scope note on the single-device roofline here:* the 140 GB weight-read and the per-GPU ~3.35 TB/s HBM bandwidth are single-GPU quantities, so the ~1.0 FLOP/byte intensity and the "memory-bandwidth-bound" label above are a *per-kernel / single-device roofline* argument. It is **not** a verdict on the canonical 8×H100 host's actual bandwidth adequacy — under tensor parallelism the 140 GB weight matrix is sharded across GPUs, so each GPU streams only its own shard (~0.70 TB/s against its own ~3.35 TB/s, Ch 6). The classification (low-batch decode is bandwidth-bound) is shard-invariant because it follows from the low arithmetic intensity, not from the aggregate weight-read rate exceeding one GPU's bandwidth.

### The execution path determines the applicable roofline

Quantizing stored weights reduces one source of memory traffic, but the selected kernel determines the arithmetic. In a fused weight-dequantization path, a kernel reads compressed weights and converts them for higher-precision multiplication. A native block-scaled path instead requires compatible low-bit operands, scale layouts and device instructions. An emulation path may reconstruct higher-precision weights before GEMM. These paths can load related checkpoint representations while having different traffic, compute and workspace costs. Their operation counts and supported peak rates cannot be mixed in one roofline. Fig 7.3 makes this execution gate explicit. [1P][DERIVED]

In the Chapter 7 mixed-weight sensitivity — a teaching model storing 98% of parameters in MXFP4 and 2% in BF16 — a dense 2N useful-operation convention and one complete weight stream give about 3.567 FLOP/B at batch one, compared with 1 FLOP/B for BF16 weights. This is a weight-only analytical intensity, not a 3.567× throughput prediction. It excludes activation and KV traffic, conversion, additional scale traffic and communication. At large batch or during prefill, a GEMM may already be compute-bound; during long-context decode, attention and KV access can dominate. A lower weight-byte count therefore changes a candidate bottleneck, not the measured end-to-end bottleneck by definition. [ILLUSTRATIVE][DERIVED]

Communication needs a separate ledger. Compressed checkpoint loading can reduce distribution bytes if compressed files are transferred. It does not automatically compress activation all-reduces, expert all-to-all traffic or optimizer communication. Fewer devices might become feasible after a memory reduction, but that is a new parallelism configuration with different compute, memory and interconnect limits. Communication savings cannot be credited before the transmitted tensor types, placement and collective schedule are known. [1P][DERIVED] (The distinction follows the weight-only scope of [GPTQ](https://arxiv.org/pdf/2210.17323v2).)

## 4. Measurement

Three measurable quantities anchor compute sizing:

1. **Per-token FLOP count.** Measure by flops profiling (e.g. NVIDIA Nsight Compute) on the target model and precision. The 2×N rule is a useful prior, but actual count varies by layer depth, activation choice (SiLU vs. ReLU), and whether kernel fusion combines matmuls.

2. **Sustained MFU.** Profile TFLOP/s achieved divided by peak TFLOP/s for the target hardware and precision. A well-tuned transformer on H100 FP16 typically lands in the 30–40% range; below 20% *kernel-measured* MFU suggests a memory or communication bottleneck that should be diagnosed before scaling. (The canonical 1.08 s-implied ~15% (§8.3) is a budget-implied figure, not a kernel measurement — it does not trip this rule.)

3. **Arithmetic intensity (FLOP/byte).** Compute as achieved FLOPs divided by bytes transferred (weights + activations + KV read/write). Compare to the hardware ridge point (H100 dense FP16: ~295 FLOP/byte; H200: ~989 TFLOPS ÷ 4.8 TB/s ≈ 206 FLOP/byte — H200 keeps H100's GH100 die and its dense FP16 peak, trading a bigger/faster HBM3e for bandwidth — more bandwidth at the same dense peak (FP16 and BF16 dense peaks are identical on GH100: 989 TFLOPS), so its ridge is *lower*; GB200 superchip (2 GPUs): higher on both terms (dense BF16 peak 4,500 TFLOPS = 2× B200's 2,250 per GPU, over 16 TB/s HBM3e = 2× 8 TB/s per GPU → 4,500 ÷ 16 ≈ 281 FLOP/byte, granularity-invariant, just below H100's ~295 — as superchip-vs-single-GPU its 4.8× bandwidth advantage slightly outpaces its 4.5× compute advantage; per GPU the factors are 2.28× compute and 2.39× bandwidth), while its NVFP4 ridge is far higher again). If intensity is below the ridge, the kernel is memory-bound; above, compute-bound.

A compute roofline does not include every exposed distributed stall. A communication kernel can consume SM and HBM resources while appearing to overlap a matrix multiplication. The joint trace must therefore distinguish model computation, collective work, exposed waiting and computation slowed by contention. Peak interconnect bandwidth cannot be added to peak compute to predict the combined schedule; Chapter 9 separates their mechanisms and measurement boundaries. [DERIVED]

## 5. Common Mistakes

- **Assuming 2×N FLOPs/token is exact.** It is a baseline derivation; actual per-token FLOPs vary with layer depth, activation fusion, and kernel fusion. Profile before quoting.

- **Treating prefill and decode as having the same FLOP/byte profile.** At the canonical operating point, prefill reads the full context once and is FLOP-bound (weight-only intensity ~9,200 FLOP/byte — an upper bound that omits the ~24 GB KV write; including it, ~7,850 FLOP/byte — both far above the ~295 ridge); low-batch decode re-reads weights per token and is memory-bound (~1 FLOP/byte) - both are operating-point properties: decode's intensity rises with batch, and prefill's falls as context shortens. The arithmetic-intensity roofline distinguishes them.

- **Using peak TFLOP/s as sustained throughput.** Peak includes sparsity or BF16/FP8 variants that may not be available in the chosen precision. Use the FP16 number without sparsity (≈989 TFLOPS on H100) as the baseline for dense compute sizing.

- **Ignoring the batch-size dependence of arithmetic intensity.** A single-token decode batch has very low intensity; batching raises it. Always state the batch assumption when reporting TFLOP/s or tokens/s.

- **Confusing H100 sparsity-inclusive peak (1,979 TFLOPS) with dense peak (989 TFLOPS).** The 2× sparsity figure appears in vendor data sheets but most transformer workloads do not activate sparsity. Quote the dense figure unless the kernel is specifically sparsity-enabled.

## 6. Architecture Consequence

The compute arithmetic and roofline have direct consequences for system design:

- **If prefill is FLOP-bound** (as it is at the canonical 9.2K operating point on this model geometry — an operating-point property, not a property of the model class; see §8.1), the primary optimization is batching — larger prefill batches do **not** remove the per-request attention work (each sequence still has its own attention computation); they *improve accelerator utilization* by forming larger matrix operations, amortizing weight and execution overhead across requests, and raising achieved FLOP/s. The relevant lever is the achieved efficiency (MFU) of the prefill kernel, not a change to the per-request FLOP count. System design should therefore provision for batchable prefill (continuous batching, Orca, vLLM continuous batching) as the first-order throughput lever.

- **If decode is memory-bound** (single-stream, low batch), the primary optimization is batching — decode arithmetic intensity ≈ batch size, so even modest batch sizes (8–16) raise it to ~8–16 FLOP/byte (batch 16 → ~16, still ~18× below the 295 ridge), improving TFLOP/s utilization without reaching compute-bound; compute-bound decode needs batch ≈ 295 at FP16 (weight-only first-order estimate) — FP8 weights halve the bytes but also double the peak, so the ridge doubles to ≈591 FLOP/byte and the required batch is unchanged, i.e. quantization raises achieved bandwidth utilization, it does not move the classification. KV cache quantization (FP8, int8) also reduces bytes per token, raising effective intensity. P/D disaggregation (prefill on GPUs, decode on a separate pool) can rebalance: prefill’s FLOP demand is served by compute-optimized GPUs, while decode’s bandwidth demand is served by wide-memory GPUs, or by CPU offload only for latency-tolerant, low-throughput paths.

- **If the workload's intensity crosses the hardware ridge** (e.g. a workload at ~250 FLOP/byte is memory-bound on H100's ~295 ridge but compute-bound on H200, whose FP16 ridge is ~206 FLOP/byte — 989 TFLOPS ÷ 4.8 TB/s — from its higher HBM3e bandwidth), the same workload may shift from memory-bound to compute-bound, changing the optimal hardware choice. The shift comes from the *lower* ridge, not from precision: a higher ridge moves the boundary right and makes compute-bound harder (H200's ~412 FLOP/byte ridge in *dense* FP8 — ~1.98 PFLOPS ÷ 4.8 TB/s, never the sparsity-inclusive ~4 PFLOPS (§8.5) — would do the opposite), and precision scaling moves intensity and ridge together (bytes halve → intensity doubles; peak doubles → ridge doubles), so FP8 alone does not change the classification. H200's lower ridge means workloads that are memory-bound on H100 can land on H200's compute plateau — the ridge is a hardware property, not a workload property [1P: NVIDIA H200 SXM datasheet].

In practice, the architect measures arithmetic intensity for the target workload and precision, locates the kernel on the roofline chart, and then selects hardware and batching strategy accordingly. The roofline is the diagnostic; the architecture decision follows.

### From video dimensions to repeated attention work

The same derive-then-decide move applies to a workload that evaluates all of its token positions together rather than one per step: the budget is derived from counted dimensions, not from a duration label, and it applies the §8.1 principle (fewer sequential evaluations ≠ less total work) to a whole-clip denoiser.

Take Wan2.2 TI2V-5B's text-to-video path — a dense transformer, hidden width 3,072, 30 layers, 24 attention heads. Its "720P" example yields a 31×44×80×48 latent tensor (121 frames at the stated strides), patchified into **27,280 video tokens** per evaluation (= 31 × 22 × 40, i.e. a 2×2 spatial patch over the 31×44×80 latent with the 48 input channels folded into the patch embedding); full noncausal attention (`causal=False`, no window) then costs about $4N^2d$ ≈ 9.145 TFLOP per layer, ≈ 274 TFLOP per branch evaluation, and ≈ 27.4 PFLOP over the inspected 50 scheduler steps × 2 CFG branches. [1P][DERIVED]

![Fig 8.3 — Wan2.2 TI2V-5B whole-clip denoising. The T2V worked example starts from a 31×44×80×48 latent tensor and patchifies it into 27,280 video tokens. The fetched implementation uses T_l=(F−1)//4+1, H_l=H//16 and W_l=W//16. For aligned F=4k+1, F=1+4(T_l−1): 31 latent time positions correspond to 121 frames. The optional I2V branch is separate from the T2V budget. The feedback loop is denoising/scheduler iteration, not architectural recurrence. Fifty upstream timesteps use two CFG branch evaluations each. The VAE decode is not autoregressive text decode. Token partitioning adds communication between devices. [1P][FACT] geometry and loop. The aligned inverse and token count are arithmetic derivations from that geometry. Schematic, not a latency or peak-memory measurement.](figures/fig-08-0803-video-latent-work.png)

The architectural consequence is the *scaling*, not the absolute figure: extend 121 to 241 frames and tokens rise ~1.97× while the dense pairwise term rises ~3.87×; double both spatial dimensions and tokens quadruple while the pairwise work rises sixteenfold. Count dimensions, derive FLOPs, observe the exponent, then decide. The full geometry, memory-boundary and timing-convention derivation, with its citations, is in Appendix A's video-attention note.

## 7. What We Still Don't Know

- **Arithmetic intensity of fused kernels.** Most roofline estimates treat attention or MLP as separate matmuls, but in practice frameworks fuse multiple operations into a single kernel. The effective FLOP/byte of a fused attention+MLP kernel is not well cataloged in primary sources and would require profiling on the target hardware to anchor.

- **MFU across precisions and sparsity.** The 30–40% H100 FP16 figure is a rule of thumb; actual utilization depends on architecture, kernel quality, and batch config. A systematic MFU atlas across H100/H200/GB200, FP16/BF16/FP8, dense/MOE would be a valuable reference.

- **Arithmetic intensity of emerging attention mechanisms.** Linear attention (DeltaNet), low-rank/compressed attention (MLA, CSA, HCA), and hybrid sparse patterns have different FLOP profiles and data movement. Their roofline position is not yet established in primary sources.

- **Frontier 2026 has begun to answer this.** DeepSeek-V4's hybrid CSA+HCA attention reports that, at 1M-token context, single-token inference drops to ~27% of the FLOPs (Pro) / ~10% (Flash) and KV cache to ~10% / ~7% of DeepSeek-V3.2 [1P: arXiv 2606.19348]. In its [2026-08-26 release article](https://z.ai/blog/glm-5.3-flash), Z.ai compares GLM-5.3-Flash with GLM-5.3: it reports 3× less attention compute **per head per layer** and a 4.4× smaller **average BF16 KV cache per layer**. These are normalized attention metrics, not whole-model FLOP or total-cache ratios. These are [1P] first-party vendor figures, not yet independently reprofiled on our own hardware — which is exactly the arithmetic-intensity measurement an architect should still do before trusting a vendor's roofline claim for their own workload.

- **How quantization shifts the ridge.** Moving from FP16 to FP8/int8 changes peak TFLOP/s and bytes-per-operand, shifting the ridge point. The net effect depends on the quantization scheme (element-wise vs. per-tensor, dynamic vs. static) and whether the kernel is re-tuned for the lower precision. At first order the two shifts cancel: FP8 halves bytes-per-operand (doubling intensity) and roughly doubles dense peak (doubling the ridge), so the classification does not move (§8.6, third bullet). What does move the effective ridge is a scheme whose metadata or kernel path changes the bytes actually moved per useful FLOP — e.g. block-scaled formats carrying per-block scales, or an untuned dequantize-then-GEMM path.

## 8. End-of-Chapter Mini-Case: Continuous Deployment Scenario

An architect is brought into an ongoing deployment of a 70B-class Q&A system on a fleet of 8×H100 GPU nodes (tensor-parallel 8 per node; at ~10 rps the prefill leg alone demands ~12.9 PFLOP/s under case (i) linear-only, so the fleet spans several nodes — §8.3.4's prefill screen: 1.63 nodes at 100% MFU, ~5 hosts at 35% MFU under case (i); case (ii) full-square attention gives ~6 hosts at the same 10 rps, per the case table, and Ch 24 §3.3 carries the 40 rps peak form of the same screen at 40% MFU). The system is serving ~10 requests/s average with ~9.2K input + 300 output tokens per request, and the TTFT budget is being missed: p95 TTFT is 2.8 s, exceeding the 2 s p95 TTFT SLO (the 1.2 s figure is the internal design budget). The TPOT of 28 ms/token is within the 35 ms p95 TPOT SLO (though above the 25 ms design budget), but the prefill delay is the bottleneck.

The temptation is to reach for a roofline and "prove" prefill is memory-bound. That reasoning is wrong here, and the error is worth naming: it is spread by treating prefill like token-by-token decode. In decode, each new token re-reads the weight matrix from HBM, so the arithmetic intensity is ~1 FLOP/byte — genuinely memory-bound. In prefill, the weight matrix is read *once* and reused across the whole sequence; the sequence dimension supplies the matrix-matrix reuse. Prefill's **weight-only** effective intensity is `(2 × N × L) / (N × 2 bytes/param)` = `L` = **9,200 FLOP/byte** at the canonical 9.2K context; including the ~24 GB KV write it is ~**7,850** FLOP/byte — both far above the ~295 FLOP/byte dense-FP16 ridge, ~1.5 orders of magnitude. At that operating point prefill is compute-bound, exactly as the rest of this chapter teaches.

So a high TTFT is *not* evidence of a bandwidth problem. The architect does the correct thing: profile the prefill kernel and determine which of several distinct causes is actually limiting it, rather than assuming memory. Mixed serving puts prefill and decode from different requests on the same devices (§8.1), so the per-kernel profile must first attribute FLOPs and bytes to the prefill requests before this four-candidate diagnosis applies. The profile separates four candidates:

- **Compute-bound** — the GEMMs are saturated at high MFU; more FLOPs/ops per token would not help, but better kernel efficiency (flash-attention, fused MLP) would.
- **Communication-bound** — tensor/pipeline parallelism crosses the NVLink/Host fabric; data movement, not math, is the ceiling. The fix is a different parallelization or a smaller cross-GPU footprint.
- **Launch / occupancy-limited** — the kernel is too small or the grid under-fills the SMs; increasing batch or improving occupancy raises utilization without adding hardware.
- **Attention-term (compute) constrained within prefill** — the quadratic attention term, not the linear weights, grows with context; at 128K+ contexts this FLOP term dominates prefill cost (at 32K it is already ~+60% — the 4·n_layers·L²·d term, Fig 22.1; case (ii) convention), so the fix is to reduce the attention FLOP term (sparse/linear attention) or, where the attention kernel is memory-bound, cut its HBM traffic (FlashAttention) — not to batch harder. A distinct sub-case exists where score-matrix and KV HBM traffic, rather than attention FLOPs, is the binding term; that one is a bandwidth constraint and should be diagnosed separately.

The architect measures MFU to choose among these, but MFU alone does not select the cause: 12% MFU is equally consistent with exposed communication, memory stalls, inefficient kernels, or launch/occupancy limits. Take the trace step first, then act — grow the batch or fuse kernels only when the trace shows occupancy/launch limits; when it shows exposed collective time or memory stalls, the lever is the parallelization or the traffic, not the batch. If MFU is already near ~40% and the kernel is compute-saturated, then prefill *is* compute-bound and more batch just queues more work without reducing per-request TTFT; the lever instead is kernel efficiency, attention-term control, or P/D disaggregation so prefill's FLOP profile is served by compute-optimized GPUs while decode's bandwidth profile runs on wide-memory GPUs.

The recommendation is therefore: profile first (MEASURE, do not assume), and only then pick the intervention. Batching helps when prefill is occupancy-limited; kernel fusion helps when GEMMs are under-saturated; attention-term control and disaggregation help when the bottleneck is the quadratic attention term or the compute/bandwidth mismatch between phases. The workload's true roofline position, not an assumed "memory-bound prefill," dictates the fix.

***

*Prefill PFLOP also grows with context: 2 ×70B × L tokens scales linearly — ~0.28 PFLOP at 2K → ~4.5 PFLOP at 32K (K = 1,000, the book's convention: 9.2K = 9,200) — so the longer the window, the larger the one-time compute cost of loading it. Sustained throughput (tokens/s) is what matters for continuous serving, and at the canonical 9.2K point the prefill is ~1.29 PFLOP (Table 8-1).*