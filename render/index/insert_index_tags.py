#!/usr/bin/env python3
"""insert_index_tags.py -- stage \\index{} tags into the manuscript sources.

The book is generated: design/manuscript/chNN.md -> (pandoc) -> render/latex/
chapters/chNN.tex -> book.tex -> lualatex.  book.tex and chapters/*.tex are
rewritten on every build ("do not edit by hand"), so index tags must be planted
in the Markdown source, not the .tex.

Policy implemented here (one locator per concept per section):
  * split each chapter at ATX headings (## / ###);
  * for every catalogue term, insert exactly one \\index{key} after the first
    whole-word occurrence inside each section, skipping fenced code, inline
    code, table rows and existing \\index{...};
  * idempotent: a section that already carries \\index{key} is left alone.

makeindex then derives the folios from the *final* pagination, so no folio is
ever hand-written and none can go stale across rebuilds.

Usage:
  python3 render/index/insert_index_tags.py --dry-run --stats
  python3 render/index/insert_index_tags.py --chapters 7
  python3 render/index/insert_index_tags.py            # all chapters
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
MD_DIR = REPO / "render" / "latex" / "_md"
TERMS = Path(__file__).with_name("index_terms.json")

HEADING = re.compile(r"^(#{2,3})\s+")
FENCE = re.compile(r"^\s*(```|~~~)")
WORDCHAR = r"A-Za-z0-9_"


def load_terms():
    data = json.loads(TERMS.read_text())
    out = []
    for e in data["entries"]:
        pats = [e["key"]] + e.get("aliases", [])
        out.append((e["key"], pats, e.get("see") or None))
    return out


def strip_protected(line: str) -> str:
    """Blank out inline code spans so we never tag inside `code`."""
    return re.sub(r"`[^`]*`", lambda m: " " * len(m.group(0)), line)


def find_section_spans(lines):
    """Yield (start, end) line spans, one per section body (heading excluded)."""
    heads = [i for i, ln in enumerate(lines) if HEADING.match(ln)]
    spans = []
    for n, h in enumerate(heads):
        end = heads[n + 1] if n + 1 < len(heads) else len(lines)
        spans.append((h + 1, end))
    if not heads:
        spans.append((0, len(lines)))
    return spans


def section_has(lines, start, end, key):
    needle = "\\index{" + key
    return any(needle in lines[i] for i in range(start, end))


def tag_section(lines, start, end, key, pats):
    """Insert \\index{key} after the first match in a section. Returns line idx or None."""
    in_fence = False
    for i in range(start, end):
        raw = lines[i]
        if FENCE.match(raw):
            in_fence = not in_fence
            continue
        if in_fence:
            continue
        if raw.lstrip().startswith("|"):        # table row: leave column count alone
            continue
        if raw.lstrip().startswith("!["):       # figure: alt text is the PDF alt-text string
            continue
        if "\\index{" in raw:
            continue
        line = strip_protected(raw)
        best = None
        for p in pats:
            for m in re.finditer(rf"(?<![{WORDCHAR}]){re.escape(p)}(?![{WORDCHAR}])",
                                 line, re.IGNORECASE):
                if best is None or m.start() < best[0]:
                    best = (m.start(), m.end())
                break
        if best is None:
            continue
        s, e = best
        lines[i] = raw[:e] + "\\index{" + key + "}" + raw[e:]
        return i
    return None


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--chapters", nargs="*", default=None,
                    help="chapter numbers, e.g. 7 8 (default: all)")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--stats", action="store_true")
    ap.add_argument("--out-dir", default=None,
                    help="write tagged copies here instead of editing in place")
    args = ap.parse_args()

    terms = load_terms()
    mds = sorted(MD_DIR.glob("ch*.md"))
    if args.chapters:
        want = {f"{int(c):02d}" for c in args.chapters}
        mds = [p for p in mds if p.stem[2:] in want]

    total_tags, per_term, files_touched = 0, {}, 0
    for md in mds:
        lines = md.read_text().splitlines(keepends=True)
        before = total_tags
        for start, end in find_section_spans(lines):
            for key, pats, _see in terms:
                if section_has(lines, start, end, key):
                    continue
                if tag_section(lines, start, end, key, pats) is not None:
                    total_tags += 1
                    per_term[key] = per_term.get(key, 0) + 1
        added = total_tags - before
        if added:
            files_touched += 1
            print(f"{md.name}: +{added} tags")
            if not args.dry_run:
                target = (Path(args.out_dir) / md.name) if args.out_dir else md
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text("".join(lines))
                if args.out_dir:
                    continue
        elif not args.stats:
            print(f"{md.name}: +0")

    print(f"\nTOTAL new tags: {total_tags} across {files_touched} file(s); "
          f"{len(per_term)}/{len(terms)} catalogue terms matched at least once")
    if args.stats:
        for key, n in sorted(per_term.items(), key=lambda kv: -kv[1])[:15]:
            print(f"  {n:4d}  {key}")
        print("  terms never matched:", ", ".join(
            k for k, _p, _s in terms if k not in per_term) or "(none)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
