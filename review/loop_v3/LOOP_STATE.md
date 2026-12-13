# loop_v3 — multi-round review loop state (main driver)

Directive (user, 2026-11-10): run the review loop for **10 more rounds or stop
earlier at convergence**. This file is the durable state; the main driver
updates it at every phase transition.

## Round ledger

| round | data | merge | discuss | disposition | fixes | rebuild | verdict |
|---|---|---|---|---|---|---|---|
| 1 | DONE | DONE | — | DONE (round_2 triage) | DONE | — | 184→111 fixes/73 rejects lineage |
| 2 | DONE | DONE | — | DONE | DONE | — | closed |
| 3 | DONE | DONE | — | DONE | DONE | DONE (462pp, 4 gates green) | close-out commits e186c904/51f818b8/05e48956 |
| 4 | DONE (653 findings: text 315 + vision 338) | DONE (common 8/unique 637) | DONE (compact register; 12 prompt edits saved) | DONE (286 CONFIRMED / 180 FP / 187 DEFENSIBLE; ledger disposition.md) | DONE (278 deduped → 245 applied / 17 skipped-premise / 17 duplicates; 77 chunks) | DONE (486pp, all gates green; commits fdc95be5 + 1f2a1473) | closed; round 5 data in flight |
| 5 | DONE (823 findings: text 450 + vision 373; 72/72 clean files via effort ladder + max_tokens=262144 for MiniMax 1M ctx) | DONE (common 21/unique 802) | DONE (compact register 102/40K; 4/4; prompt_edits_r5.json) | DONE (341 CONFIRMED / 242 FP / 239 DEFENSIBLE / 1 UNVERIFIABLE; 42/42 batches gate 0 problems; ledger disposition.md) | DONE (292 deduped → 189 applied / 58 skipped-premise / 45 duplicates / 0 needs-regen; 13 packs; commit 910aa565) | DONE (497pp tagged + plain green, all audits; 89 vision pages re-rendered; commits 910aa565 + d438ac05) | closed; NOT converged (292 CONFIRMED > 0) → round 6 required |
| 6 | DONE (76/72 files on 501pp: text 28/28 + vision 48/48; stubs purged x3 waves; MiniMax discuss 3x failed, dropped, 3/4 discuss) | DONE (common 33/unique 1091) | DONE (compact register; 3/4 models) | DONE (62 batches: 58 parallel + 4 this session after it stalled; 374 CONFIRMED / 305 DEFENSIBLE / 186 FP of 865 unique; ledger gap_ledger.json) | DONE (374 rows: 13 groups x 27 chapter batches, 371 DONE + 2 SKIP + 1 PARTIAL + 3 lead loose-ends; DS critical path; responses.md 865 rows) | DONE (514pp, all gates green, overlap 0; 93 vision pages re-rendered) | closed; NOT converged (374 CONFIRMED > 0) → round 7 required |
| 7 | DONE (76/76 on 514pp: 33 stubs purged, retry_split + sequential vision re-collect) | DONE (common 29/unique 864 -> 710 unique) | DONE (DS+Qwen real; MiMo/MiniMax discuss stubs, 2/4) | DONE (36 batches x 6 waves, DS critical path; 259 CONFIRMED / 283 DEFENSIBLE / 168 FP) | DONE (8 groups + 5 cross + 7 lead loose-ends incl. new fig_ch3_corruption.py generator; 3 build-level overlap fixes) | DONE (519pp, all gates green, overlap 0; 91 vision pages re-rendered) | closed; NOT converged (259 CONFIRMED > 0) → round 8 required |
| 8–14 | next: DATA on 519pp build (91-page manifest ready; panel 4 models; DS on critical path) | | | | | | |

Panel: MiMo-V2.6-Flash-RL, DeepSeek-V4.1-Flash, Qwen3.8-27B,
MiniMax-M3.1-Flash (new, joined r4). All im-eglb/qwen38, reasoning_effort=max.

## Per-round cycle (repeat R = 4, 5, ... 14)

**LOOP BUDGET (user directive 2026-11-22): run up to 50 review+rework iterations, stop earlier ONLY on genuine convergence (a round returning ZERO CONFIRMED defects after real fixes, standards unchanged). Do not lower standards to force convergence; do not stop while real P0/P1 remain.**

**Reviewer-fleet track (parallel to loop_v3 rounds): 7-model whole-PDF panel with per-model customized prompts. R1=69 findings/45 fixed, R2=91/71 fixed, R3=62 (3 P0 + 7 P1, triage in progress). Deliverable currently 5.43MB/527pp (sha e03d7277).**

1. **DATA** — `render/review_loop.py text R <model>` (6 chunks, whole manuscript
   md) + `vision R <model>` (11 batches, 87 figure pages at 150 dpi from the
   CURRENT built PDF). After any rebuild: re-render pages + manifest
   (`render/render_fig_pages.py`, `render/make_manifest.py`) BEFORE dispatching
   vision, or reviewers read stale pages.
2. **MERGE** — `review_loop.py merge R` → `round_R/merged.json` (common ≥2 models
   vs unique).
3. **DISCUSS** — `review_loop.py discuss R` → per-model false-positive /
   adjudication / prompt-edit JSON.
4. **DISPOSITION** — quote-presence triage (round-3 method: triage.json PRESENT/
   ABSENT; ABSENT quote = fabricated unless flexible search finds a paraphrase),
   then independent re-verification (source grep + arithmetic recompute) per item.
   Every finding → CONFIRMED / FALSE POSITIVE / DEFENSIBLE. Ledger:
   `round_R/disposition.md`. Vision findings are LEADS ONLY (MiniMax r4
   calibration: 4/4 P0 + 2/2 sampled P1 vision findings were glyph misreads) —
   each must be re-checked on the rendered page before any fix.
5. **FIX** — subagent fan-out, ≤7 items per fixer, disjoint chapter files;
   fixer writes edits + `round_R/responses.md` (Severity | Location | Problem |
   Why | Change | Status | Response). Check `git status` before re-dispatch
   (a dead batch may have landed partial edits).
6. **REBUILD** — `render/build.sh` → new PDF; verify page count, gates,
   programmatic audits (stranding detector, NUL/tofu, raw-^{, font floor,
   cross-ref integrity) on the CURRENT build.
7. **RE-RENDER** pages/manifest for the next round's vision stage.
8. **CONVERGENCE CHECK** — if disposition found **0 CONFIRMED actionable
   fixes** in the round → STOP (converged). Else R+1, hard cap R=14.

## Speed rules (user-approved 2026-11-16, after "why so slow")

1. ONE disposition track only — this session owns R6+ disposition and fix;
   do not re-verify the same findings in a second parallel track (R5 waste:
   847 + 823 double verification).
2. Verification/fix subagents: bigger batches (up to 40 items), evidence
   <=150 chars for P3 rows (P0-P2 keep the full evidence iron rule);
   collection effort stays max (user directive 2026-11-14) — the downshift
   applies to verification depth, not to panel collection.
3. Delegate backends: DeepSeek-V4.1-Flash on the critical path;
   MiniMax-M3.1-Flash only as review-panel model / non-critical delegates
   (its 2026-11-15 outage cost 6 subagents x hours).
4. Probe before dispatch; purge [[ERR/NO-CONTENT]] stubs before any idempotent
   re-run (stubs are silently skipped otherwise).

## Anti-patterns (from skill)

- Never trust a reviewer verdict: text-layer check disproves vision claims;
  raster check disproves text-layer claims about figures.
- Error files (`[[ERR ...]]`, 44 bytes) block re-runs — delete before re-dispatch.
- im-eglb model list and health are volatile — probe before each data dispatch.
- A finding not reproducible in the CURRENT build is closed, not a to-do.
- Re-verify prior-pass fixes each round (a rebuild can re-introduce them).

## Log

- 2026-11-10: directive received. Round 4 data collection in flight (driven by a
  parallel process; this driver does NOT duplicate data dispatches — it
  reconciles and takes over from merge onward). MiniMax r4 pass complete and
  committed f0f19dad (375 findings; 4/4 P0 disproved).
- 2026-11-13: ROUND 4 CLOSED. Disposition 653 → 286 CONFIRMED (dedup 278) →
  fix fan-out 245 applied / 17 skipped-premise / 17 duplicates (77 chunks,
  13 packs, responses in disposition/fix/*_responses.md). Rebuild hit a tagpdf
  para-hook failure root-caused by bisect to ch25: the ADR-template heading
  merged onto one long line triggered fancyvrb breaklines inside Verbatim,
  which desyncs tagpdf hooks — fix = split at the semicolon (wording kept).
  486pp tagged + plain builds green (tables/leaks/regressions/stale-values/
  3× lualatex/fig-struct/pdf-meta). PITFALL: system python3 has no pymupdf;
  build meta steps (fix_fig_struct/fix_pdf_meta/render_fig_pages) need
  /home/ubuntu/.hermes/hermes-agent/venv/bin/python3 (pyshim on PATH works).
  COORDINATION: parallel process owns DATA (relaunched vision 5 after a
  stale-pages kill); this driver re-rendered pages/manifest post-rebuild and
  owns merge onward. text c0 was an ERR stub during the md-race — verify/fill
  before merge.
- 2026-11-15: ROUND 5 CLOSED (second, independent disposition — this session's
  847-unique verification track): 849 collected -> 847 unique -> 847 verified
  by 5 read-only waves (528 ACCEPT / 155 ACCEPT-PARTIAL / 164 REJECT; both P0
  REJECT) -> 683 fixable -> 27 per-chapter batches + 1 cross-chapter batch ->
  494 FIXED / 189 ALREADY-FIXED (parallel's 189-fix pass) / 0 BLOCKED;
  responses.md 847 rows; gap_ledger.json fix_status written. Rebuild 501pp
  (497->501 from post-d438ac05 fixes) all gates green, SAME-LINE overlap 0
  (fixed Table 15-1 col-6 header overflow: soft hyphen in "parameter-matmul",
  introduced by 910aa565 header rename). Commit de040ac2 pushed. FIX BACKENDS:
  user directive 2026-11-14 — delegate subagents alternate DeepSeek-V4.1-Flash
  and MiniMax-M3.1-Flash (im-eglb); MiniMax delegate backend DOWN 2026-11-15
  ~00:00-07:30 (6 casualties: ch18/21/22/23/25/26 all re-dispatched on DS,
  zero-loss or partial-resume). R6 data (parallel-driven) in flight.
- 2026-11-16: ROUND 6 CLOSED (this session drove data completion + took over
  disposition at 58/62 when the parallel pipeline stalled, then fix): 865
  unique findings -> 374 CONFIRMED all fixed (13 groups, DS backend, ~50 min
  per group wave) + 305 DEFENDED + 186 REJECTED; responses.md 865 rows;
  gap_ledger.json written. Rebuild 514pp (501->514) all gates green,
  SAME-LINE overlap 0; 93 vision pages + manifest re-rendered for R7.
  Speed rules applied end-to-end (single track, bigger batches, DS critical
  path, stub purge before re-run). MiniMax delegate casualties this round:
  batch_10 verifier stalled -> stopped and re-dispatched on DS (5 min).
  NOT converged (374 > 0) -> round 7.
- 2026-11-18: ROUND 7 CLOSED (this session, single track per speed rules):
  710 unique findings -> 259 CONFIRMED all fixed (8 groups + cross + lead
  loose-ends) + 283 DEFENDED + 168 REJECTED; responses.md 710 rows;
  gap_ledger.json written. Rebuild 519pp (514->519) all gates green,
  SAME-LINE overlap 0 (fixed: Fig 16.1 legend/annotation collision, Table 13-1
  column widths, Table 15-1 'Compute' cell). New figure generator
  render/fig_ch3_corruption.py (Fig 3.1 had no in-repo source; lane A
  noise-prior near-uniform fix, vision-verified). NOT converged (259 > 0)
  -> round 8.

## Fleet review loop (7-model panel) — CLOSED at round 39; re-run R40 also CONVERGED

**Verdict: CONVERGED.** Round 39 returned 0 fixable findings with all six live seats
having genuinely reviewed the whole book. Criterion: a round in which no finding is
fixable. (MiMo was HTTP 503 for the entire final stretch and could not review.)

**R40 (user-directed confirmation run, 2026-12-12): 0 findings, 6/6 live seats genuinely
reviewed** — MiMo now live (recovered from 0B content via retry_seat.py, genuine [] after
367s), MiniMax repeated its R39 degeneration one round later as reasoning-starvation (0B
content / 0B reasoning, retried → genuine [] after 108KB reasoning / 1529s), HY4 met the
>=3-empty RIGOR NOTE by listing inspected pages 109/126/161 before []. Muse excluded
(hard transport failure: HTTP 200, stream never closes). No fix wave, no rebuild; canonical
PDF unchanged (e8f167f8…, 569 pp, 5.75 MB). Word delta 0; cumulative fixes ~774.
Archive: `review/reviewer_fleet_r40/` (CONVERGENCE.json, briefs.json, miss_matrix.json,
ROUND40.md, per-seat raw/findings, _merged_all_findings.json, _seat_report.json).

### Findings per round (fleet track)
23, 13, 26, 37, 24, 19, 18, 22, 22, 26, 23, 66, 15, 210, 18, 139, 74, 62, 93, 85,
57, 4, 10, 9, 2, 66, 15, ..., 20, 17, 18, 14, **4 (R38), 0 (R39)**

### Last six rounds (the convergence tail)
| round | findings | fixed | skipped | precision | pages | size |
|---|---|---|---|---|---|---|
| 34 | 12 | 8 | 1 | 67% | 569 | 5.75 MB |
| 35 | 17 | 12 | 4 | 71% | 569 | 5.75 MB |
| 36 | 18 | 12 | 6 | 67% | 569 | 5.76 MB |
| 37 | 14 | 8 | 6 | 57% | 569 | 5.76 MB |
| 38 | 4 | 4 | 0 | 100% | 569 | 5.75 MB |
| **39** | **0** | **0** | **0** | **—** | **569** | **5.75 MB** |

### What the late rounds mostly caught
Not prose or style, but **the book contradicting its own stated rules**:
- Preface claimed sources were "accessed as of the build date"; the body recorded
  access dates weeks later (violating the Preface's own edition rule).
- A non-canonical 7B geometry carried `[canonical scenario]` (violating the Axis-1 tag set).
- A quantity-free method paragraph carried `[DERIVED]` (no arithmetic to derive).
- `0.989 PFLOPS` was `[1P][FACT]` in three places though it is 1,979 ÷ 2 arithmetic.
- One table used two different 730-hour terminologies in adjacent rows.

### Prose-growth control
Fix authors initially padded. Measured net word change per round:
R34 +200, R35 +442, R36 −11, R37 −15, R38 +1.
An explicit per-file word budget in the fix prompts (same length or shorter unless
adding a new number/label; never restate an existing caveat) reversed the trend.

### Harness defects found and fixed during the loop
- `fleet_send.py` / `run_round.py` `parse_findings()` accepted ANY JSON array, so a
  seat that hallucinated a tool call (`{"tool_use": "Bash", ...}`) was counted as filing
  a finding. Added `_is_finding()`: rows must carry `issue`/`description`/... and must
  not be tool-call objects.
- Health probe attached the 7.5 MB PDF with `max_tokens=1500`; reasoning models burned
  the budget and returned empty content, falsely marking six seats EMPTY. Probe is now
  text-only (`"Reply with exactly: PONG"`, 4000 tokens).
- Per-model precision was repeatedly miscalculated because fixers echo the reviewer's
  own ids (`R34-01`, `F-002`) rather than the round-local `_tid`. Now joined positionally
  inside each batch by `gate_round.py`.
- `retry_seat.py` exists so a degenerate seat can be re-asked without rerunning the round.

### Size
9.88 MB (R24) → 6.69 MB (R26, after fixing the `if "$VENV_PY"` typo that had silently
skipped `pack_objstm`) → 5.75 MB (R39). Fonts are only 0.44 MB; the remaining bulk is
3.87 MB of page content streams (69%). `mutool clean -z` makes it *larger* (9.94 MB)
because it unpacks object streams. 5.75 MB is close to the floor for 569 tagged pages.

