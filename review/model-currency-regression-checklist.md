# Model-currency regression checklist (M09)

Six checks to run before any publication build that touches a model example. Each is a gate: a failure blocks the build, a pass is recorded in the consolidated report (§7). Companion: `review/model-evidence-registry.md`.

Run from the repo root. Nothing here needs the network except check 2.

---

## Check 1 — Inventory every model reference

```bash
grep -rnoE '(meta-llama|mistralai|Qwen|deepseek-ai|zai-org|google|ornith-ai|tomg-group-umd|ByteDance|inclusionAI|XiaomiMiMo)/[A-Za-z0-9._-]+' \
  design/manuscript --include=*.md | sort -u > /tmp/model_ids.txt
grep -rcE 'Llama|Mixtral|Qwen|DeepSeek|GLM|Ornith|MiMo|Gemm[a]' design/manuscript --include=*.md
```

- **Pass:** every id that backs a *number* (KV constant, parameter count, context length, quality claim) maps to an `EX-*` row; ids cited only as background examples are inventoried in the same run and listed in the report's `unresolved` field as unregistered-but-not-load-bearing.
- **Fail action:** add the missing row (or delete the claim). A model whose figure enters prose without a registry row is an unregistered evidence dependency.
- **Baseline 2026-12-13:** the command's first pipeline returns **38 `file:line:id` occurrences covering 19 unique `org/name` ids** across `design/manuscript` (`grep -rhoE … | sort -u | wc -l` → 19); 5 registered rows (`EX-CANON-70B`, `EX-LLAMA3-70B`, `EX-LLAMA2-70B`, `EX-MIXTRAL-8X7B`, `EX-QWEN3.8-27B`). The unregistered ids are background/illustrative mentions, not sources of printed arithmetic; check 1 fails only if an edit promotes one of them into an arithmetic role.
- **Watch:** the canonical 70B has no `org/name` id by design — it is matched by the string `canonical 70B` and must resolve to `EX-CANON-70B`.

## Check 2 — Verify the exact id, release date and revision

```bash
for m in meta-llama/Meta-Llama-3-70B meta-llama/Llama-2-70b-hf \
         mistralai/Mixtral-8x7B-v0.1 Qwen/Qwen3.8-27B; do
  printf '%s ' "$m"
  curl -s --max-time 15 "https://huggingface.co/api/models/$m" \
    | python3 -c "import sys,json;d=json.load(sys.stdin);print(d.get('sha'),d.get('createdAt'),d.get('lastModified'))"
done
```

- **Pass:** each returned `sha` equals the registry `checkpoint_revision`, or the difference is documented as a drift note in `unresolved_questions` with the observation date.
- **Fail action:** record the drift, keep the manuscript on its pin, and open a re-pin task. **Never** silently overwrite a revision that the printed arithmetic was computed against.
- **Known state at 2026-12-13:** Qwen3.8-27B has drifted — registry pin `1d4bf0f2…`, tip `37561816…` (lastModified 2026-11-07). Recorded, not fixed.
- **Also check:** `release_date` must be an announcement date, not HF `createdAt`; where they differ (Llama-3: 2024-04-17 vs 2024-04-18; Mixtral: 2023-12-01 vs 2023-12-11; Llama-2: 2023-07-11 vs 2023-07-18) the row states which one it carries.

## Check 3 — Recompute every derived quantity

```bash
python3 - <<'PY'
# (label, elements/token, bytes staged) — elements = 2 (K+V) x layers x kv_heads x head_dim
G = {
 "canon 80L/8192 full-MHA": (2*80*8192,     "FP16=2B"),
 "llama3-70b 80L/8kv/128":  (2*80*8*128,    "FP16=2B"),
 "llama2-70b 80L/8kv/128":  (2*80*8*128,    "FP16=2B"),
 "mixtral 32L/8kv/128":     (2*32*8*128,    "printed at 8-bit=1B; FP16=2B"),
 "qwen3.8-27b 16attn/4kv/256": (2*16*4*256, "BF16=2B"),
}
for k,(n,note) in G.items():
    print(f"{k:28s} elements={n:>9d}  @1B={n:>9d} B  @2B={2*n:>9d} B  ({note})")
PY
```

Expected (this is the arithmetic the chapters print):

| Model | elements/token | printed figure | check |
|---|---|---|---|
| canonical 70B (80L × 8192, full MHA) | 1,310,720 | 2,621,440 B FP16 ≈ 2.62 MB (2.5 MiB) | matches ch04/ch05/ch07 |
| Llama-3 70B | 163,840 | 327,680 B FP16 ≈ 0.33 MB | matches ch05 L103, ch07 L220 |
| Llama-2 70B | 163,840 | 327,680 B FP16 ≈ 0.33 MB | matches ch05 L103, ch07 L220 |
| Mixtral 8×7B | 65,536 | 65,536 B at 8-bit (0.0655 MB) · 131,072 B at FP16 (0.131 MB) | matches ch03 L99/L206 |
| Qwen3.8-27B (full-attention component only) | 32,768 | 65,536 B BF16 → 16 GiB at 262,144 tokens | matches ch07 L121–L125 |

- **Pass:** printed values equal these at the printed precision; decimal MB and MiB are not mixed; each figure names its precision (the Mixtral row is the trap — 0.0655 MB is 8-bit, 0.131 MB is FP16).
- **Fail action:** fix the chapter, not the arithmetic. Any change also updates the registry `derivation_id` note.
- **Head dims are not uniform:** Qwen3.8-27B uses head_dim 256 (not 128) with 4 KV heads over 16 full-attention layers; Mixtral uses head_dim 128 with 8 KV heads over 32 layers. Recompute from the config, never by analogy to the previous row.
- **Do not** recompute a value for a model whose geometry is not in the registry — that is how the Llama-2 full-MHA error (M01) happened.

## Check 4 — No relabeling historical → current

```bash
# (a) a constructed constant must never be printed on the same line as a named checkpoint
grep -rnE "2\.62" design/manuscript --include=*.md \
  | grep -E "Llama|Mixtral|Qwen|DeepSeek|GLM" \
  | grep -viE "canonical|teaching|construct|not a named|upper.bound" ; echo "a_hits=$?"
# (b) the M01 defect: Llama-2 70B described as full-MHA
grep -rnE "Llama-?2.{0,80}(2\.62|full.MHA)|(2\.62|full.MHA).{0,80}Llama-?2" design/manuscript --include=*.md ; echo "b_hits=$?"
# (c) the canonical qualifier must survive on all three load-bearing sites
sed -n '103p' design/manuscript/chapter-05/chapter-05.md | grep -cE "canonical|teaching|not a named"
sed -n '220p' design/manuscript/chapter-07/chapter-07.md | grep -cE "canonical|teaching|not a named"
sed -n '102p' design/manuscript/chapter-27/chapter-27.md | grep -cE "canonical|teaching|full-MHA"
# (d) unit honesty: the Mixtral 0.0655 MB figure must sit beside "8-bit"
grep -n "0.0655" design/manuscript/chapter-03/chapter-03.md | grep -c "8-bit"
```

- **Pass:** (a) returns no rows; (b) returns no rows; (c) each line returns 1; (d) returns ≥ 1 per printed occurrence.
- **Fail action:** revert the relabel. Moving a derived constant onto a named checkpoint — or upgrading a vendor number to `[LAB]` — is a fabricated provenance claim even when the digits are unchanged.
- **Baseline observed 2026-12-13:** a = 0 rows; b = 0 rows; c = 1/1/1; d = 3 occurrences, all carrying "8-bit".
- **Line numbers move.** If a `sed -n` site no longer contains `2.62`, re-locate it (`grep -n "2\.62" <file>`) before declaring a pass — a shifted line is not a failed check, a missing qualifier is.

## Check 5 — Re-render and audit the difference

```bash
bash render/build.sh            # full book build
git diff --stat -- design/manuscript render/latex/_md
grep -c "A-S[0-9]" render/latex/_md/ch27.md
```

- **Pass:** the build completes; the chapter diff contains only the intended model edits; footnote ref/def counts are unchanged; the page/`[LAB]`/`[A-S]` marker counts match the pre-edit baseline captured at the start of the pass.
- **Fail action:** bisect the diff. A silent render-side change (dropped footnote, renumbered ref) is a defect even when the source looks right.
- **Note:** `render/` is generated; never hand-edit it to make a check pass.

## Check 6 — Consolidated verification report

Write one report per pass, at `review/fix_batches/<batch>_report.json`, with these fields:

| Field | Content |
|---|---|
| `batch_id` | pass identifier (`m07`, `m09`, …) |
| `date` | UTC date of the run |
| `checks` | one entry per check above: `pass` / `fail` / `not_run` + one-line evidence (command, count, diffstat) |
| `models_touched` | `EX-*` ids whose numbers or prose changed |
| `registry_rows_changed` | ids + old→new `checkpoint_revision` where a re-pin occurred |
| `measurement_status_changes` | e.g. `derived-not-measured → measured` with `run_id` |
| `unresolved` | drift, unreviewed rows, deferred work |
| `verdict` | `GREEN` only when checks 1–5 pass and no row is `UNREVIEWED` |

- **Pass:** every field populated with evidence, not adjectives; `GREEN` requires all five executable checks.
- **Fail action:** a report that says "verified" without a command or count is not a verification record — redo the check or mark `not_run`.

---

## Standing hazards this checklist exists to catch

| Hazard | Example in this repo | Check |
|---|---|---|
| Constructed constant attributed to a real checkpoint | 2.62 MB/token presented as Llama-2 70B geometry (fixed in M01) | 4 |
| Stale revision cited as current | Qwen3.8-27B pin vs 2026-11-07 tip | 2 |
| Rounded derivation presented as a measurement | Mixtral ~47B vs published 46.7B | 3 |
| Vendor number upgraded to `[LAB]` by an edit | throughput claims on DGX Spark with no run | 4 + M07 protocol |
| Model named in prose with no registry row | any new `org/model` string | 1 |
