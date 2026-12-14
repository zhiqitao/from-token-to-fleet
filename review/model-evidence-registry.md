# Model / evidence registry (M09)

Companion to `review/publication_v2_20261028/audit/source-verification.md`. That ledger answers *"is this URL the same bytes we cited?"*. This registry answers *"which checkpoint, at which revision, with which geometry, is this number about — and is it measured, derived, or merely assumed?"*

A row exists for every example whose arithmetic is load-bearing somewhere in the manuscript. **A number may not enter prose unless its model has a row here.**

Registry version: 2026-12-13 · rows: 5 · measured rows: 0 · derived rows: 5

## 1. Schema (20 fields)

| # | Field | Type | Allowed values / rule |
|---|---|---|---|
| 1 | `example_id` | string | `EX-<SLUG>`; stable across editions, never reused |
| 2 | `manuscript_locations` | list | `chapter-NN/chapter-NN.md:Lx–Ly` with the claim named in parentheses; list every site, not just the first |
| 3 | `model_family` | string | lineage + size class (`Llama-3 dense 70B`), plus `(constructed)` when not a released checkpoint |
| 4 | `checkpoint_id` | string \| null | exact HF/GitHub id (`org/name`); `null` for constructed geometry — never approximate |
| 5 | `checkpoint_revision` | string \| null | full 40-char commit SHA; branch names and `main` are invalid entries |
| 6 | `release_date` | ISO date \| null | public announcement date; if it differs from HF `createdAt`, say so in `unresolved_questions` |
| 7 | `source_url` | URL \| null | the page actually read (model card / config / announcement) |
| 8 | `source_access_date` | ISO date \| null | date the source was fetched, not the date this file was edited |
| 9 | `provenance_axis` | enum list | `[1P]` first-party · `[2°]` secondary · `[3P]` third-party · `[LAB]` author measurement · `[canonical scenario]` constructed |
| 10 | `epistemic_status` | enum | `FACT` · `DERIVED` · `ASSUMPTION` · `HYPOTHESIS` · `ILLUSTRATIVE` (may combine, e.g. `FACT + DERIVED`) |
| 11 | `measurement_status` | enum | `measured` · `derived-not-measured` · `vendor-reported` · `unmeasured` |
| 12 | `attention_geometry` | string | layers · query heads · KV heads · head_dim · hidden · mechanism (MHA/GQA/MLA/hybrid); state KV bytes/token at FP16 if the book prints it |
| 13 | `context_contract` | string | max context asserted by the source, or `none asserted`; the book's own working context is a separate figure |
| 14 | `precision` | string | checkpoint storage dtype and the dtype the arithmetic assumes |
| 15 | `license_url` | URL \| null | licence page or model card carrying the licence tag |
| 16 | `runtime_commit` | string \| null | serving-stack commit/image digest, when a lab run exists; `null` for derived-only rows |
| 17 | `evidence_artifact` | string | path + section of the arithmetic or data this row backs |
| 18 | `derivation_id` | string | `DER-<SLUG>-<QUANTITY>`; must match the ID printed in the chapter's derivation note |
| 19 | `reviewer` | string | who last re-verified, with date; `UNREVIEWED` if never |
| 20 | `unresolved_questions` | list | open doubts, drift warnings, unverified sub-claims; `none` is allowed only after a check, never by default |

## 2. Rows

| # | example_id | checkpoint | measurement_status | primary locations |
|---|---|---|---|---|
| E-01 | `EX-CANON-70B` | constructed teaching geometry (no checkpoint) | derived-not-measured | ch04 L75–L104, L135–L160 · ch05 L82, L101–L103 · ch07 L39, L220 · ch08 L115 |
| E-02 | `EX-LLAMA3-70B` | `meta-llama/Meta-Llama-3-70B` @ `c824948…` | vendor-reported + derived | ch05 L83, L103 · ch07 L80, L92–L103 |
| E-03 | `EX-LLAMA2-70B` | `meta-llama/Llama-2-70b-hf` @ `3aba440…` | vendor-reported + derived | ch05 L103 (parenthetical only) · not cited in ch07 |
| E-04 | `EX-MIXTRAL-8X7B` | `mistralai/Mixtral-8x7B-v0.1` @ `fc7ac94…` | vendor-reported + derived | ch03 L63–97 |
| E-05 | `EX-QWEN3.8-27B` | `Qwen/Qwen3.8-27B` @ `1d4bf0f…` (pinned) | vendor-reported (benchmarks), unmeasured | ch03 L145, L152 · ch07 L121 · ch27 L254, L368 |

### E-01 — canonical 70B teaching geometry

```yaml
example_id: EX-CANON-70B
manuscript_locations:
  - "design/manuscript/chapter-04/chapter-04.md:L75-L104 (Canonical Workload box; teaching-geometry warning at L104, 'TEACHING GEOMETRY — RE-DERIVE FOR REAL MODEL')"
  - "design/manuscript/chapter-04/chapter-04.md:L135-L160 (Table 4-2 provenance rows; KV per token row at L150, FP8 row at L151)"
  - "design/manuscript/chapter-05/chapter-05.md:L82 (per-request KV row: ~24.1 GB canonical bound, 'not a named vendor model')"
  - "design/manuscript/chapter-05/chapter-05.md:L101-L103 (§5.3 derived arithmetic, 2.62 MB/token)"
  - "design/manuscript/chapter-07/chapter-07.md:L39 (chapter anchor restating the 80-layer full-MHA canonical)"
  - "design/manuscript/chapter-07/chapter-07.md:L220 (KV formula worked example)"
  - "design/manuscript/chapter-08/chapter-08.md:L115 (Table 8-1 FLOP/roofline)"
  - "design/manuscript/chapter-10/chapter-10.md:L50 (DP fit note: 140 GB > 80 GB)"
  - "design/manuscript/chapter-21/chapter-21.md:L31 (canonical 70B RAG economics)"
model_family: "canonical dense 70B (constructed teaching geometry, not a released checkpoint)"
checkpoint_id: null
checkpoint_revision: null
release_date: null
source_url: null
source_access_date: null
provenance_axis: ["[canonical scenario]"]
epistemic_status: "ASSUMPTION (geometry) + DERIVED (per-token KV, parameter bytes)"
measurement_status: "derived-not-measured"
attention_geometry: "80 layers, hidden 8192, full MHA (total KV width = hidden per K and V, no GQA) -> 2,621,440 B/token FP16 (~2.62 MB ~ 2.5 MiB)"
context_contract: "9,200-token canonical input (Ch 4 Table 4-2); no max context asserted for the construct"
precision: "FP16 baseline (2 B/param -> ~140 GB); FP8 variant halves KV to ~1.31 MB/token"
license_url: null
runtime_commit: null
evidence_artifact: "design/manuscript/chapter-05/chapter-05.md §5.3; chapter-07 L220 formula"
derivation_id: "DER-CANON-70B-KV-2621440"
reviewer: "M09 pass, 2026-12-13"
unresolved_questions:
  - "Head count is deliberately unasserted: the formula fixes total KV width, not n_heads. Do not add a head count without a source."
  - "Ch05 L103, ch07 L220 and ch27 L102 all state the 2.62 MB/token figure is NOT any named checkpoint — verify on every edit that this qualifier survives (regression check 4)."
```

### E-02 — Llama-3 70B (the real GQA-8 contrast)

```yaml
example_id: EX-LLAMA3-70B
manuscript_locations:
  - "design/manuscript/chapter-05/chapter-05.md:L83 (per-request KV row: named 70B checkpoint with GQA-8 'e.g. Llama-3 70B', ~3.0 GB at 9.2K input)"
  - "design/manuscript/chapter-05/chapter-05.md:L103 (a real Llama-3 70B checkpoint is not the canonical geometry: GQA-8, 0.33 MB/token, ~8x less KV)"
  - "design/manuscript/chapter-07/chapter-07.md:L80 (LLaMA-3 70B has 64 query heads but 8 KV heads of head_dim 128; num_key_value_heads = 8)"
  - "design/manuscript/chapter-07/chapter-07.md:L92-L103 (GQA-8 sensitivity panel, Ref B substitution)"
model_family: "Llama-3 dense 70B"
checkpoint_id: "meta-llama/Meta-Llama-3-70B"
checkpoint_revision: "c82494877ce7f6d7d317c56ec081328e382c72fe"
release_date: "2024-04-18"
source_url: "https://huggingface.co/meta-llama/Meta-Llama-3-70B"
source_access_date: "2026-12-13"
provenance_axis: ["[1P] (card/config geometry)", "[canonical scenario] (2 B/param arithmetic)"]
epistemic_status: "FACT (GQA-8 config) + DERIVED (0.33 MB/token)"
measurement_status: "vendor-reported + derived-not-measured"
attention_geometry: "80 layers, 8192 hidden, 64 query heads, 8 KV heads, head_dim 128 -> 80x2x1024x2 B = 327,680 B/token FP16 (~0.33 MB). NOT RE-FETCHED: the repo is gated (manual) and config.json returned 401 on 2026-12-13, so this geometry is carried from the manuscript's [1P][FACT] citation, not re-read in this pass"
context_contract: "8192 tokens (published Llama-3 architecture); config.json not re-read in this pass (gated 401), so this is a carried claim, not a fresh read. The manuscript asserts no context ceiling, only the 0.33 MB/token geometry"
precision: "checkpoint stored BF16; arithmetic uses 2 B/param (BF16/FP16 identical footprint)"
license_url: "https://huggingface.co/meta-llama/Meta-Llama-3-70B (licence tag: llama3, Llama 3 Community Licence)"
runtime_commit: null
evidence_artifact: "design/manuscript/chapter-05/chapter-05.md §5.3 parenthetical; chapter-07 L220"
derivation_id: "DER-LLAMA3-70B-KV-327680"
reviewer: "M09 pass, 2026-12-13 (HF API metadata + config geometry)"
unresolved_questions:
  - "No revision is pinned inside the manuscript; this row supplies the SHA. Pin chapter 5/7 if either ever cites a card URL directly."
  - "Row covers the base checkpoint. Do not let a later edit attach Instruct-specific numbers to it without a new row."
```

### E-03 — Llama-2 70B (the corrected row)

```yaml
example_id: EX-LLAMA2-70B
manuscript_locations:
  - "design/manuscript/chapter-05/chapter-05.md:L103 (parenthetical: '(Llama-2 70B, like Llama-3 70B, *is* a GQA-8 checkpoint: the released config lists 8 KV heads)', 0.33 MB/token)"
  - "design/manuscript/chapter-07/chapter-07.md:L220 (M01-corrected sentence, verified 2026-12-13): 'LLaMA-2 70B is also a GQA-8 checkpoint (8 KV heads, 64 query heads), so ~0.33 MB/token there too, not 2.62 (Ch 5 §5.3)' — this IS a second site, in the KV-formula worked example"
  - "no third site: a 2026-12-13 sweep of design/manuscript (straight and U+2011 hyphens) finds Llama-2 70B in exactly two places — ch05 L103 and ch07 L220. Both state GQA-8 / ~0.33 MB/token; neither pairs it with the 2.62 MB/token full-MHA constant"
model_family: "Llama-2 dense 70B"
checkpoint_id: "meta-llama/Llama-2-70b-hf"
checkpoint_revision: "3aba440b59558f995867ba6e1f58f21d0336b5bb"
release_date: "2023-07-18"
source_url: "https://huggingface.co/meta-llama/Llama-2-70b-hf"
source_access_date: "2026-12-13"
provenance_axis: ["[1P] (card/config geometry)", "[canonical scenario] (2 B/param arithmetic)"]
epistemic_status: "FACT (GQA-8 config, 64 query / 8 KV heads) + DERIVED (0.33 MB/token)"
measurement_status: "vendor-reported + derived-not-measured"
attention_geometry: "80 layers, 8192 hidden, 64 query heads, 8 KV heads, head_dim 128 -> 327,680 B/token FP16 (~0.33 MB; ~3.0 GB at 9.2K input). NOT RE-FETCHED: gated repo, config.json 401 on 2026-12-13; carried from the manuscript's [1P][FACT] citation"
context_contract: "4096 tokens (published Llama-2 architecture); config.json not re-read in this pass (gated 401). No ceiling asserted in the manuscript"
precision: "checkpoint stored FP16; arithmetic 2 B/param"
license_url: "https://huggingface.co/meta-llama/Llama-2-70b-hf (licence tag: llama2, Llama 2 Community Licence)"
runtime_commit: null
evidence_artifact: "design/manuscript/chapter-05/chapter-05.md §5.3; chapter-07 L220"
derivation_id: "DER-LLAMA2-70B-KV-327680"
reviewer: "M09 pass, 2026-12-13"
unresolved_questions:
  - "This row exists because an earlier draft described Llama-2 70B as full-MHA at 2.62 MB/token (fixed in M01). Any reappearance of that pairing is a regression — see checklist check 4."
  - "`-hf` variant chosen as the canonical id; the gated `meta-llama/Llama-2-70b-chat-hf` has different weights — do not mix rows."
```

### E-04 — Mixtral 8×7B (MoE representative)

```yaml
example_id: EX-MIXTRAL-8X7B
manuscript_locations:
  - "design/manuscript/chapter-03/chapter-03.md:L63 (heading: published totals [1P][FACT], component arithmetic [ILLUSTRATIVE][DERIVED])"
  - "design/manuscript/chapter-03/chapter-03.md:L64-L66 (46.7B total / 12.9B active, announcement cited to mistral.ai, retrieved 2026-11-23)"
  - "design/manuscript/chapter-03/chapter-03.md:L97 (KV 0.0655 MB/token at FP16)"
  - "design/manuscript/chapter-03/chapter-03.md:L80 (compute ratio row: ~0.183x of dense 70B = 25.6 / 140 GFLOP)"
  - "design/manuscript/chapter-03/chapter-03.md:L208 (compute-ratio table row, ~0.183x, same derivation)"
model_family: "Mixtral sparse MoE, 8 experts top-2, ~47B total class"
checkpoint_id: "mistralai/Mixtral-8x7B-v0.1"
checkpoint_revision: "fc7ac94680e38d7348cfa806e51218e6273104b0"
release_date: "2023-12-11"
source_url: "https://huggingface.co/mistralai/Mixtral-8x7B-v0.1"
source_access_date: "2026-12-13"
provenance_axis: ["[1P] (announcement totals, config)", "[ILLUSTRATIVE] (per-expert decomposition)"]
epistemic_status: "FACT (46.7B total / 12.9B active published; 32 layers, 8 KV heads) + ILLUSTRATIVE (5.7B per expert) + DERIVED (KV, compute ratio)"
measurement_status: "vendor-reported + derived-not-measured"
attention_geometry: "32 layers, 4096 hidden, 32 query heads, 8 KV heads, head_dim 128 -> 2x32x8x128 = 65,536 elements/token: 65,536 B at 8-bit (the figure the chapter prints, 0.0655 MB) and 131,072 B at FP16 (1.21 GB at 9.2K)"
context_contract: "32,768 tokens (public config); the manuscript uses 8K working context"
precision: "checkpoint stored BF16; chapter prints the 8-bit (raw byte-halving) figure and the FP16 counterpart"
license_url: "https://huggingface.co/mistralai/Mixtral-8x7B-v0.1 (licence tag: apache-2.0)"
runtime_commit: null
evidence_artifact: "design/manuscript/chapter-03/chapter-03.md §3 MoE representative (L99, L206) + Table 3-2/3-3"
derivation_id: "DER-MIXTRAL-8X7B-KV-65536-INT8"
reviewer: "M09 pass, 2026-12-13"
unresolved_questions:
  - "The printed 0.0655 MB/token is an 8-BIT figure; at FP16 it is 0.131 MB/token. Do not quote 0.0655 against an FP16 baseline (regression check 3)."
  - "The '8x7B' class label is not a per-expert parameter count; the ~47B total is a rounded derivation from the published 46.7B. Both qualifiers must survive edits."
  - "The announcement is cited with retrieval date 2026-11-23 (later than the 2026-10-28 snapshot envelope) — reconcile when the October addendum is frozen."
```

### E-05 — Qwen3.8-27B (hybrid attention, benchmark-only)

```yaml
example_id: EX-QWEN3.8-27B
manuscript_locations:
  - "design/manuscript/chapter-03/chapter-03.md:L145 (trend signal: hybrid attention)"
  - "design/manuscript/chapter-03/chapter-03.md:L152 (KV-cache caveat: canonical formula is the full-MHA bound)"
  - "design/manuscript/chapter-07/chapter-07.md:L121 (Fig 7.2 discussion: full-attention component of Qwen3.8-27B)"
  - "design/manuscript/chapter-27/chapter-27.md:L254 (48 Gated DeltaNet + 16 full-attention layers; dense FFN does not imply full-MHA cache)"
  - "design/manuscript/chapter-27/chapter-27.md:L368 (footnote [oct-mt-q27], model card A-S13/A-S14)"
model_family: "Qwen dense 27B, hybrid DeltaNet + full attention"
checkpoint_id: "Qwen/Qwen3.8-27B"
checkpoint_revision: "1d4bf0f2ff6012fd82039f2fa52739d0dd7c60c0"
release_date: "2026-08-05 (HF repo createdAt; announcement date not separately verified)"
source_url: "https://huggingface.co/Qwen/Qwen3.8-27B"
source_access_date: "2026-10-28 (pin, ledger A-S13/A-S14); revision drift re-checked 2026-12-13"
provenance_axis: ["[1P] (card, config, benchmarks)", "[2°] (nothing: benchmarks are vendor-run, not independently measured)"]
epistemic_status: "FACT (64 layers, hidden 5120, 24 query / 4 KV heads, 262144 max positions, 48 DeltaNet + 16 full-attention layer entries) + VENDOR-REPORTED (benchmarks, quality)"
measurement_status: "unmeasured (vendor benchmarks only; no [LAB] run)"
attention_geometry: "64 layers, hidden 5120, 24 query heads, 4 KV heads, head_dim 256, full_attention_interval 4 -> 16 full-attention + 48 Gated DeltaNet layers; full-attention KV = 2x16x4x256x2 = 65,536 B/token at BF16, excluding recurrent/conv states"
context_contract: "262,144 max_position_embeddings (config); 65,536 B/token x 262,144 tokens = 17.18 GB (16 GiB) for the attention component alone"
precision: "BF16 card weights and BF16 KV arithmetic; no quantized variant asserted in the manuscript"
license_url: "https://huggingface.co/Qwen/Qwen3.8-27B (licence tag: apache-2.0)"
runtime_commit: null
evidence_artifact: "research/model-trends-20261028/sources/qwen-config.txt (SHA256 191e0af2…, fetched 2026-10-28); chapter-07 L121-L125; chapter-27 L254"
derivation_id: "DER-QWEN3.8-27B-KV-ATTN-65536"
reviewer: "M09 pass, 2026-12-13"
unresolved_questions:
  - "DRIFT: pinned revision 1d4bf0f2… (2026-10-28) is no longer the tip; HF API returned 37561816e66b5b9153b1b64c10968c18c1e6f4a0 with lastModified 2026-11-07 on 2026-12-13. Prose stays on the pin; new claims must re-pin."
  - "The 48/16 layer split is read from the config's layer_types list; the card's prose must agree before any figure prints a layer count."
  - "ch07 L119 and ch27 L254 cite `/raw/main/config.json` style URLs — moving refs still outstanding (ledger §10)."
  - "No KV constant for the DeltaNet state is derived anywhere; do not print a total cache figure for this model until one is."
```

## 3. Maintenance

Re-verify a row when: the checkpoint moves, the chapter's number changes, a new `[LAB]` run lands, or the render differs from the audited text. Procedure: `review/model-currency-regression-checklist.md`. Rows are append-only in history; editing a value requires updating `reviewer`, `source_access_date` and (if a SHA changed) adding a drift note to `unresolved_questions`.

## 4. Verification pass — 2026-12-13 (locations re-checked line by line)

The 20 fields and all five SHAs were re-checked against the Hugging Face API
(`meta-llama/Meta-Llama-3-70B` → `c824948…`, `meta-llama/Llama-2-70b-hf` →
`3aba440…`, `mistralai/Mixtral-8x7B-v0.1` → `fc7ac94…`, `Qwen/Qwen3.8-27B` pin
`1d4bf0f…`, tip `37561816…`); all four agree with `model-evidence-registry.verification.md`.
What this pass changed, and why:

| Change | Was | Is | Reason |
|---|---|---|---|
| E-01 locations | ch04 `L89–L104`, `L127` | ch04 `L75–L104`, `L135–L160`; +ch05 `L82`, ch07 `L39` | `L89` is mid-box, `L103` is blank and the teaching-geometry warning is `L104`; `L127` is blank and Table 4-2's provenance rows start at `L135` (KV row `L150`) |
| E-02/E-03 chapter-07 site | `L220` for both | ch07 `L80`, `L92–L103` (Llama-3); ch07 `L220` kept for Llama-2 | `L220` *is* the canonical FP16 formula and it carries the M01-corrected Llama-2 sentence ("LLaMA-2 70B is also a GQA-8 checkpoint … ~0.33 MB/token there too, not 2.62"); a repo-wide sweep finds Llama-2 70B at exactly two sites, ch05 `L103` and ch07 `L220` |
| E-02/E-03 geometry cells | stated as config facts | marked `NOT RE-FETCHED … 401` | both repos are `gated: manual`; the config was never readable in this pass, so the cell must not read as a fresh read |
| E-04 compute-ratio site | ch03 `L206` | ch03 `L80`, `L208` | `0.183×` appears at `L80` (prose row) and `L208` (table row); `L206` is a KV-capacity row |

Unchanged and confirmed: the canonical 2.62 MB / 0.33 MB / 0.0655 MB trio, the
Mixtral 8-bit-vs-FP16 trap, and the Qwen 16-full-attention-of-64 geometry. The
Qwen drift note stands — the pin is `1d4bf0f…`, the 2026-12-13 tip is `37561816…`.
