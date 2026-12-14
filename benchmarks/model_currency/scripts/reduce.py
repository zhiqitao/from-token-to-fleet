#!/usr/bin/env python3
"""Reduce results/raw/*.jsonl into results/summary.csv. Deterministic.

Reads ONLY raw JSONL rows plus their `.meta.json` companions. Recomputed on any
machine, the same inputs must produce byte-identical output (sort order, rounding
and timestamp selection are all fixed below).

Derived columns follow protocol §3:
    ttft_s          = first_token_ts - request_ts
    decode_tok_s    = (output_tokens - 1) / (last_token_ts - first_token_ts)
    prefill_tok_s   = input_tokens / ttft_s

Cells are grouped across repetitions (`-r1`, `-r2`, ...) so the spread statistics
are computed over rows, and `reps` counts the distinct run_ids that fed the cell.
Rows with status != `ok` are counted in their status column and excluded from the
latency columns — a timeout is not a slow request, it is a missing one.

An empty results/raw/ yields a header-only summary.csv. That is the correct
output for this repository today: the study is unexecuted.
"""
from __future__ import annotations

import argparse
import csv
import glob
import json
import os
import statistics
import sys

COLUMNS = [
    "run_id", "stage", "system", "model_family", "model_revision", "precision",
    "context_tokens", "concurrency", "workload", "reps", "n_requests",
    "status_ok", "status_oom", "status_timeout", "status_error",
    "ttft_p50_s", "ttft_min_s", "ttft_max_s",
    "decode_tok_s_p50", "decode_tok_s_min", "decode_tok_s_max",
    "peak_allocated_bytes_max", "quality_pass_rate", "cv_decode", "measured_at",
]


def fnum(x, nd=6):
    return "" if x is None else f"{round(x, nd):.{nd}f}".rstrip("0").rstrip(".")


def load(workdir: str):
    rows, metas = [], {}
    for path in sorted(glob.glob(os.path.join(workdir, "*.meta.json"))):
        with open(path, encoding="utf-8") as fh:
            meta = json.load(fh)
        metas[meta.get("run_id")] = meta
    for path in sorted(glob.glob(os.path.join(workdir, "*.jsonl"))):
        with open(path, encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if line:
                    rows.append(json.loads(line))
    return rows, metas


def cell_key(r: dict):
    return (
        r.get("stage"), r.get("system"), r.get("model_revision"),
        r.get("precision"), r.get("context_tokens"), r.get("concurrency"),
    )


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--raw-dir", default="benchmarks/model_currency/results/raw")
    ap.add_argument("--out", default="benchmarks/model_currency/results/summary.csv")
    ap.add_argument("--workload-default", default="unrecorded")
    args = ap.parse_args()

    rows, metas = load(args.raw_dir)
    cells: dict[tuple, dict] = {}

    for r in rows:
        key = cell_key(r)
        cell = cells.setdefault(key, {
            "rows": [], "reps": set(), "workload": None, "run_ids": set(),
        })
        cell["rows"].append(r)
        cell["reps"].add(r.get("run_id"))
        cell["run_ids"].add(r.get("run_id"))
        meta = metas.get(r.get("run_id")) or {}
        if meta.get("workload"):
            cell["workload"] = os.path.basename(meta["workload"]).rsplit(".", 1)[0]

    out_rows = []
    for key in sorted(cells, key=lambda k: tuple("" if p is None else str(p) for p in k)):
        stage, system, rev, prec, ctx, conc = key
        cell = cells[key]
        rs = cell["rows"]
        stats = {s: sum(1 for r in rs if r.get("status") == s)
                 for s in ("ok", "oom", "timeout", "error")}
        ok = [r for r in rs if r.get("status") == "ok"]

        ttfts, decodes = [], []
        for r in ok:
            q, f, l = r.get("request_ts"), r.get("first_token_ts"), r.get("last_token_ts")
            if q is not None and f is not None:
                ttfts.append(f - q)
            if f is not None and l is not None and l > f and (r.get("output_tokens") or 0) > 1:
                decodes.append((r["output_tokens"] - 1) / (l - f))

        peaks = [r["peak_allocated_bytes"] for r in ok
                 if isinstance(r.get("peak_allocated_bytes"), int)]
        graded = [r["quality_pass"] for r in ok if r.get("quality_pass") is not None]
        cv = None
        if len(decodes) > 1 and statistics.mean(decodes) > 0:
            cv = statistics.stdev(decodes) / statistics.mean(decodes)

        measured_at = ""
        for rid in sorted(cell["run_ids"]):
            stamp = (metas.get(rid) or {}).get("started_utc")
            if stamp and stamp > measured_at:
                measured_at = stamp

        out_rows.append({
            "run_id": ",".join(sorted(x for x in cell["run_ids"] if x)),
            "stage": stage, "system": system,
            "model_family": (metas.get(sorted(cell["run_ids"])[0]) or {}).get("model_family", ""),
            "model_revision": rev, "precision": prec, "context_tokens": ctx,
            "concurrency": conc,
            "workload": cell["workload"] or args.workload_default,
            "reps": len(cell["reps"]), "n_requests": len(rs),
            "status_ok": stats["ok"], "status_oom": stats["oom"],
            "status_timeout": stats["timeout"], "status_error": stats["error"],
            "ttft_p50_s": fnum(statistics.median(ttfts) if ttfts else None),
            "ttft_min_s": fnum(min(ttfts) if ttfts else None),
            "ttft_max_s": fnum(max(ttfts) if ttfts else None),
            "decode_tok_s_p50": fnum(statistics.median(decodes) if decodes else None),
            "decode_tok_s_min": fnum(min(decodes) if decodes else None),
            "decode_tok_s_max": fnum(max(decodes) if decodes else None),
            "peak_allocated_bytes_max": max(peaks) if peaks else "",
            "quality_pass_rate": fnum(sum(graded) / len(graded), 4) if graded else "",
            "cv_decode": fnum(cv, 4),
            "measured_at": measured_at,
        })

    os.makedirs(os.path.dirname(args.out) or ".", exist_ok=True)
    with open(args.out, "w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=COLUMNS, lineterminator="\n")
        writer.writeheader()
        for row in out_rows:
            writer.writerow(row)

    failed = [r for r in rows if r.get("status") != "ok"]
    print(f"raw_rows={len(rows)} cells={len(out_rows)} failed_rows={len(failed)} -> {args.out}")
    if failed:
        print("non-ok rows (append to results/failures.md with their raw log path):")
        for r in failed[:50]:
            print(f"  {r.get('run_id')} item={r.get('item_id')} "
                  f"status={r.get('status')} err={str(r.get('error'))[:120]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
