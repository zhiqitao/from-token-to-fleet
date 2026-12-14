"""M10 read-only audit: per-PDF text size + clipping scan (PyMuPDF)."""
import sys, json, glob, os
import fitz

paths = sorted(glob.glob('render/latex/figures/*.pdf'))
out = []
for p in paths:
    doc = fitz.open(p)
    page = doc[0]
    pr = page.rect  # cropbox (visible)
    small, clipped, edge = [], [], []
    sizes = {}
    for b in page.get_text('dict')['blocks']:
        for l in b.get('lines', []):
            for s in l['spans']:
                t = s['text'].strip()
                if not t:
                    continue
                sz = round(s['size'], 2)
                sizes[sz] = sizes.get(sz, 0) + len(t)
                x0, y0, x1, y1 = s['bbox']
                if sz < 7.0:
                    small.append((sz, t[:40]))
                # clipped: glyph box materially outside the visible page area
                if x0 < pr.x0 - 0.5 or y0 < pr.y0 - 0.5 or x1 > pr.x1 + 0.5 or y1 > pr.y1 + 0.5:
                    clipped.append((sz, round(x0, 1), round(y0, 1), round(x1, 1), round(y1, 1), t[:40]))
                # near-edge (within 1.5 pt) — risk of tight crop
                elif x0 < pr.x0 + 1.5 or y0 < pr.y0 + 1.5 or x1 > pr.x1 - 1.5 or y1 > pr.y1 - 1.5:
                    edge.append((sz, t[:30]))
    out.append({
        'file': os.path.basename(p),
        'page_pt': [round(pr.width, 1), round(pr.height, 1)],
        'min_size': min(sizes) if sizes else None,
        'n_chars_below_7pt': sum(len(t) for sz, t in small),
        'small_samples': small[:6],
        'clipped': clipped[:8],
        'near_edge': edge[:6],
    })
    doc.close()

json.dump(out, open('fix_batches/m10_pdf_scan.json', 'w'), indent=1)
print('scanned', len(out))
for r in out:
    flag = []
    if r['clipped']: flag.append('CLIP')
    if r['n_chars_below_7pt']: flag.append('SMALL')
    if r['near_edge']: flag.append('EDGE')
    if flag:
        print(r['file'], r['page_pt'], 'min=%.2f' % r['min_size'], ','.join(flag),
              'small=%d' % r['n_chars_below_7pt'], 'clip=%d' % len(r['clipped']))
