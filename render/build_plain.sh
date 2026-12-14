#!/usr/bin/env bash
# Plain (non-tagged) book build.  Drops the PDF/UA structure tree so the
# output PDF is substantially smaller; NOT an accessibility build and NOT
# PDF/UA conformance evidence.  Keeps the same letter 8.5x11 book class,
# fonts and figures as build.sh, and opens on the premium-minimal cover.
#
# Usage:  bash render/build_plain.sh
# Output: render/build/from-token-to-fleet-v20260913-plain.pdf
set -euo pipefail
REPO="$(cd "$(dirname "$0")/.." && pwd)"
cd "$REPO"

# Ensure pymupdf (and other user-site packages) are importable no matter which
# python3 lands on PATH (base Hermes vs an activated venv with user-site
# disabled); without this the pymupdf probe below silently picks a stale
# hardcoded venv.  Idempotent, and mirrors render/build.sh.
_PYUSERSITE="${HOME}/.local/lib/python3.14/site-packages"
if [ -d "$_PYUSERSITE" ]; then
	case ":${PYTHONPATH:-}:" in
		*":$_PYUSERSITE:"*) ;;
		*) export PYTHONPATH="${PYTHONPATH:+$PYTHONPATH:}$_PYUSERSITE" ;;
	esac
fi

echo "== check_tables / check_md_leaks / check_regressions / check_stale_values (fail loud) =="
python3 render/check_tables.py
python3 render/check_md_leaks.py
python3 render/check_regressions.py
python3 render/check_stale_values.py

echo "== md_to_latex =="
python3 render/latex/md_to_latex.py

echo "== emit_book (PLAIN mode) =="
BOOK_BUILD_MODE=plain python3 render/latex/emit_book.py

cd render/latex
rm -f book.aux book.out book.toc book.lof book.log book.pdf book.bbl
# inject the source revision (git SHA) into backmatter/sources.tex and book.tex,
# restore both after (R07: one live value feeds the Edition-history row and the
# copyright / full-license pages, so they cannot name different commits)
GITSHA="$(git -C "$REPO" rev-parse HEAD)"
SOURCE_BACKUP="$(mktemp "${TMPDIR:?TMPDIR must point to scratch}/ftf-sources.XXXXXX.tex")"
BOOK_BACKUP="$(mktemp "${TMPDIR:?TMPDIR must point to scratch}/ftf-book.XXXXXX.tex")"
cp backmatter/sources.tex "$SOURCE_BACKUP"
cp book.tex "$BOOK_BACKUP"
restore() {
  cp "$SOURCE_BACKUP" backmatter/sources.tex; rm -f "$SOURCE_BACKUP"
  cp "$BOOK_BACKUP" book.tex; rm -f "$BOOK_BACKUP"
}
trap restore EXIT
python3 - "$GITSHA" <<'PY'
from pathlib import Path
import sys
full = sys.argv[1]
short = full[:7]
for name in ('backmatter/sources.tex', 'book.tex'):
    p = Path(name)
    p.write_text(p.read_text().replace('@GITSHA7@', short).replace('@GITSHA@', full))
PY
echo "== lualatex passes (plain, no tagging) =="
for i in 1 2 3; do
  lualatex -interaction=nonstopmode -halt-on-error book.tex >/dev/null 2>&1 || {
    echo "lualatex pass $i FAILED"; exit 1; }
done
restore
trap - EXIT

echo "== fix_pdf_meta (page labels + linearize) =="
cd "$REPO"
# pymupdf lives in the render venv, not the system python3
if python3 -c "import pymupdf" 2>/dev/null; then
  PYFITZ=python3
else
  PYFITZ="/home/ubuntu/.hermes/installs/5f0a1ff4045d044e/environments/02af1ccff96b479ca1900df1726f28a4/venv/bin/python3"
fi
"$PYFITZ" render/fix_pdf_meta.py render/latex/book.pdf \
        render/build/from-token-to-fleet-v20260913-plain.pdf

echo "== verify output =="
"$PYFITZ" - <<'PY'
import pymupdf
d = pymupdf.open("render/build/from-token-to-fleet-v20260913-plain.pdf")
cat = d.pdf_catalog()
print("pages:", len(d))
print("StructTreeRoot (expect None for plain):", d.xref_get_key(cat, "StructTreeRoot"))
print("MarkInfo (expect None for plain):", d.xref_get_key(cat, "MarkInfo"))
print("page labels:", d.get_page_labels())
PY
echo "PLAIN BUILD OK"
