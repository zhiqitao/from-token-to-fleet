# R10 — Subject index: mechanism, pilot, and why no book index ships in this pass

Status: **mechanism verified, book-wide index NOT written** (see `review/fix_batches/r10_report.json`).

## 1. What the build supports today — nothing

The live book has **no index machinery at all**:

```
$ grep -rn "makeindex\|xindy\|imakeidx\|glossaries\|\\\\index{\|printindex" \
      render/latex/book.tex render/latex/book.sty render/build.sh render/latex/emit_book.py
(no matches)
```

The book's style file was adapted from `ref/latex-book/book.sty`, which *does* carry the
index block (lines 275–278: `\usepackage{imakeidx}` + `\makeindex[intoc]`) and whose
`ref/latex-book/README.md` says "run `makeindex` after the first pdfTeX run". The
adaptation **dropped those three lines** and `render/build.sh` never runs `makeindex`,
so even a hand-written `\index{}` would produce no index today.

The only two grep hits in the whole repo are reference-template and prose mentions, not
working code paths.

## 2. Mechanism — verified end to end, against the real class

Proof artefacts: `$TMPDIR/../scratch/r10probe/driver.{tex,ind,pdf}` (3 pages, real `book.sty`,
`\DocumentMetadata{testphase=latest}`, tagpdf active):

* `lualatex` → `makeindex` → `lualatex` ×2, all exit 0;
* `driver.ind` contains `\item token cost, 1`, `\item KV cache / \subitem memory footprint, 1, 2`,
  `\item retrieval-augmented generation (RAG), \see{RAG}{1}` — subentries and see-references work;
* the index prints under an **`Index`** heading on its own page;
* `\makeindex[intoc]` writes `\contentsline {chapter}{Index}{3}{section*.2}` — the TOC gains the entry
  automatically, which is exactly the gate the review checks.

So the three edits below are sufficient and safe with this preamble; no package conflict with
tagpdf, `titlesec`, `tocloft`, or `hyperref`.

## 3. Wiring (staged, not applied — apply only with the manuscript frozen)

1. `render/latex/book.sty` — insert **above** the `% ---- Hyperlinks` block (must precede `hyperref`):

```latex
% ---- Subject index (makeindex; folios are generated, never hand-written) ----
\usepackage{imakeidx}
\makeindex[intoc]
```

2. `render/latex/emit_book.py` — immediately before `lines.append(r"\end{document}")` (line 514):

```python
    lines.append(r"\printindex")
```

`book.tex` is generated, so this edit is the only durable way to place `\printindex`. Putting it
**after** the License chapter makes the index the last pages, so **no existing folio moves** —
TOC, List of Figures, cross-references and the 569-page body are untouched by the addition.

3. `render/build.sh` — split the pass loop (lines 65–70) and clean `book.ind`:

```bash
rm -f book.aux book.out book.toc book.lof book.log book.pdf book.bbl book.idx book.ind book.ilg
...
echo "== lualatex pass 1 (writes book.idx) =="
lualatex -interaction=nonstopmode -halt-on-error book.tex >/dev/null 2>&1 || { echo "pass 1 FAILED"; exit 1; }
echo "== makeindex =="
makeindex -q book.idx
echo "== lualatex passes 2-4 (index folios settle) =="
for i in 2 3 4; do
  lualatex -interaction=nonstopmode -halt-on-error book.tex >/dev/null 2>&1 || {
    echo "lualatex pass $i FAILED"; exit 1; }
done
```

Four passes rather than three: the index's own page count can change the tail pagination, and
`book.idx` is only stable once the index pagination stops moving.

Body text flows `design/manuscript/chNN.md` → `render/latex/_md/chNN.md` → pandoc → `chapters/chNN.tex`,
and the `.tex` files are regenerated every build ("do not edit by hand"). **Index tags therefore
belong in the Markdown**, where they survive regeneration. Pandoc 3.7.0.2 passes `\index{...}`
through verbatim as raw LaTeX (verified: `pandoc -f markdown -t latex` on a probe kept
`\index{KV cache!memory}` intact), and `md_to_latex.py`'s post-processing regexes leave it alone.

## 4. Tooling supplied

`render/index/insert_index_tags.py` + `render/index/index_terms.json` (52 terms, curated from the
book's own glossary — `backmatter/glossary.tex`, 59 bold headwords — plus chapter titles).

Policy: one locator per concept **per section**, inserted after the first whole-word occurrence,
skipping fenced code, inline code, table rows, figure alt-text and existing tags; idempotent.

```
$ python3 render/index/insert_index_tags.py --dry-run --stats
TOTAL new tags: 951 across 27 file(s); 46/52 catalogue terms matched at least once
   108 prefill      95 attention   67 TTFT   54 RPS   50 decode   45 SLO   43 KV cache
```

## 5. Why 951 tags is not an index — and why this pass stops here

* **Over-production.** Mechanical "first occurrence per section" gives `prefill, 1, 3, 5, 7, 9, …`
  with 108 locators — a concordance, not an index. A published index carries roughly 5–20 locators
  per headword, chosen for *where the reader should land*, which is an editorial decision per
  occurrence, not a regex.
* **Under-matching of compounds.** `chunked prefill`, `KV offloading`, `prompt caching`, `LRU`,
  `semantic cache`, `FAISS` never matched at all: the generic term fires first and consumes the
  section's single locator slot. Aggregate heads (`token`, 1,824 occurrences) are excluded for the
  same reason and need human subentry design (`token!cost`, `token!limit`).
* **False positives need review.** The pilot tagged `non-autoregressive` under
  `autoregressive decoding` — a negation the tagger cannot see. Each such class must be found by
  reading `.ind` against page text.
* **26 chapter files are under concurrent edit.** `design/manuscript/chapter-{12,17,25}/*.md` were
  modified within the six hours before this pass by other fix batches. Injecting ~1,000 tags into
  those same files as an uncoordinated side effect would break sibling patches that match on
  surrounding prose, and would reflow pages under them.

## 6. Pilot on a real chapter (the honest maximum for one pass)

Chapter 7, "Memory Is the First Constraint" — tagged, pandoc'd, the six `md_to_latex` structural
fixes applied (`fix_colspec`, `fix_wide_tables`, `fix_figure_width`, `fix_verbatim`,
`fix_minicase_toc`, `fix_needspace`), compiled with the real `book.sty`, `makeindex`, three passes. Artefacts:
`$TMPDIR/../scratch/pilot/` (`pilot.pdf`, `pilot.ind`, `ch07.md`, `ch07.tex`).

Result: 33 chapter pages → **17 entries, 33 locators, one printed index page (p. 36)**, TOC line
`Index . . . 36`.

Locator verification (each cited page re-opened by printed label and searched for the headword):

| entry | locators | verified |
|---|---|---|
| all-reduce, attention (6), concurrency (6), decode, fine-tuning (4), GQA (3), KV cache (5), KV quantization (3), MoE, prefill (3), quantization (2), RAG, RPS, SLO, TTFT | 31 | all: headword present on the cited page |
| autoregressive decoding | 4 | alias hit `non-autoregressive` → **false positive, must be excluded** |
| tensor parallelism | 29 | alias hit `TP=8` → correct |

31/33 locators verified verbatim; the one bad locator is the negation class above — the pilot's
whole point is that this class is only findable by reading the rendered index.

## 7. Plan for a trustworthy book index (needs a serialized multi-pass effort)

* **Phase 0 — freeze.** Run after the fix wave, on a frozen tree; one owner for `design/manuscript/**`.
  ~30 min.
* **Phase 1 — wiring.** Apply §3; build once with zero `\index{}` in the tree to confirm the book
  still compiles and pagination is unchanged (the index prints empty). ~1 build.
* **Phase 2 — vocabulary.** Extend `index_terms.json` from 52 to ~350 heads: 59 glossary headwords,
  the 27 chapter titles' key nouns, and the 12 named scenarios/tables that recur
  (e.g. `canonical enterprise-Q&A RAG scenario`, `Table 4-2`). Add `see`/`see also` and subentries
  (`KV cache!quantization`, `token!cost`). ~2 h editorial.
* **Phase 3 — tag by chapter, in reading order.** `insert_index_tags.py --chapters N` as a first
  draft, then hand-prune each chapter's `.ind` slice to 5–20 locators per head, deleting
  concordance-style runs and negations. Budget **~20–30 min per chapter × 27 = 9–13 h**; this is the
  irreducible cost and it is why a one-pass index cannot be trusted.
* **Phase 4 — verify.** `makeindex` → parse `book.ind`; for every `head, folios` re-open each cited
  page and assert the headword's presence (the check used in §6, scripted over 569 pages).
  Any entry with an unverified locator is a defect, not a cosmetic issue. ~1 h + 2 builds.
* **Phase 5 — apparatus.** Confirm the TOC line, the running head on index pages, and that page
  labels did not shift (rebuild `fix_pdf_meta` output and diff `get_page_labels()`).

Files touched by the full job: `render/latex/book.sty`, `render/latex/emit_book.py`,
`render/build.sh`, all 27 `design/manuscript/chapter-*/chapter-*.md`, plus `render/index/*`.
