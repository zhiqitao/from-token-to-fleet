#!/usr/bin/env python3
"""Gate one reviewer-fleet round: tally fix reports and compute per-model precision.

Why this exists
---------------
Fix subagents echo the REVIEWER's own finding ids (``R34-01``, ``F-002``, ``F2``),
not the per-round ``_tid`` the parent assigned. Joining reports to findings by id
therefore silently fails and understates precision. The reliable join is positional
inside each batch: batch file i-th finding <-> report i-th row.

Usage
-----
    python3 review/reviewer_fleet_harness/gate_round.py 37
    python3 review/reviewer_fleet_harness/gate_round.py 37 --dir /path/to/reviewer_fleet_r37

Writes ``<round dir>/_precision.json`` and prints the tally.
Never invents a row: a batch whose report is missing is reported as MISSING.
"""
import argparse
import glob
import json
import os
import sys

FIXED_TOKENS = ("FIX", "APPL", "DONE", "PARTIAL")
SKIP_TOKENS = ("SKIP", "DISPROV", "VERIFIED", "NO_CHANGE", "MISFILED", "OUT_OF", "ALREADY")
DUP_TOKENS = ("DUP",)

# Keys in report dicts that are metadata, never a per-finding status.
NON_ROW_KEYS = {
    "counts", "total", "findings", "findings_total", "findings_in_batch", "findings_handled",
    "fixed", "skipped", "duplicate", "dup", "partial", "applied", "rejected", "escalated",
    "no_change_verified", "out_of_scope_file", "skipped_not_present", "unresolved",
    "files_edited", "files_modified", "files_touched", "files_changed", "file", "file_edited",
    "lines_changed", "net_lines", "net_word_change", "net_char_change", "words_before",
    "words_after", "chars_before", "chars_after", "edits", "recompute_checks", "verification",
    "git_diff_stat", "report_ls", "resolved_file", "resolved_files", "detail",
    "enumerated_count_source", "reports_written", "totals", "by_severity", "p2", "p3",
    "p2_total", "p3_total", "p2_fixed", "p3_fixed", "verified", "reviewed_files", "edited",
    "edited_files", "status", "quoted_sentence", "chapter_lines", "paragraphs_changed",
    "word_count", "depth_score", "recomputation", "verified_against", "p2_fixes",
}


def classify(status: str) -> str:
    s = str(status).upper().replace("-", "_").replace(" ", "_")
    if any(t in s for t in FIXED_TOKENS):
        return "FIXED"
    if any(t in s for t in DUP_TOKENS):
        return "DUPLICATE"
    if any(t in s for t in SKIP_TOKENS):
        return "SKIPPED"
    return "NEEDS_REVIEW"


def report_rows(path: str):
    """Return the per-finding rows of a report file, or None if unreadable."""
    if not os.path.exists(path):
        return None
    with open(path) as fh:
        rep = json.load(fh)
    if isinstance(rep, list):
        return rep
    if isinstance(rep, dict):
        # Style A: nested per-file dicts carrying counts, e.g. {"ch-01": {"FIXED": 1, ...}}
        expanded = []
        for value in rep.values():
            if isinstance(value, dict) and "findings" in value:
                for key in ("FIXED", "SKIPPED", "DUPLICATE"):
                    expanded.extend({"status": key} for _ in range(int(value.get(key, 0) or 0)))
        if expanded:
            return expanded
        # Style B: the report itself is a flat {id: status} map
        return [
            {"id": k, "status": v}
            for k, v in rep.items()
            if k not in NON_ROW_KEYS and isinstance(v, str)
        ]
    return None


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("round", type=int)
    ap.add_argument("--dir", help="round directory (default: scratch reviewer_fleet_r<N>)")
    args = ap.parse_args()

    rdir = args.dir or os.path.expanduser(
        f"~/.hermes/profiles/muta/cache/scratch/reviewer_fleet_r{args.round}"
    )
    fixdir = os.path.join(rdir, "fix_batches")
    if not os.path.isdir(fixdir):
        print(f"No fix_batches directory at {fixdir}", file=sys.stderr)
        return 2

    tally = {"FIXED": 0, "SKIPPED": 0, "DUPLICATE": 0, "NEEDS_REVIEW": 0}
    per_model = {}
    problems = []

    batch_files = sorted(glob.glob(os.path.join(fixdir, "fix_batch_[0-9][0-9].json")))
    for batch_path in batch_files:
        name = os.path.basename(batch_path)[:-5]
        with open(batch_path) as fh:
            batch = json.load(fh)
        findings = batch.get("findings", [])
        rows = report_rows(os.path.join(fixdir, name + "_report.json"))
        if rows is None:
            problems.append(f"{name}: report MISSING")
            continue
        if len(rows) != len(findings):
            problems.append(f"{name}: {len(findings)} findings vs {len(rows)} report rows")
        for idx, finding in enumerate(findings):
            model = finding.get("model", "?")
            bucket = per_model.setdefault(model, {"filed": 0, "fixed": 0, "skipped": 0, "dup": 0})
            bucket["filed"] += 1
            if idx >= len(rows):
                tally["NEEDS_REVIEW"] += 1
                continue
            outcome = classify(rows[idx].get("status", ""))
            tally[outcome] += 1
            if outcome == "FIXED":
                bucket["fixed"] += 1
            elif outcome == "SKIPPED":
                bucket["skipped"] += 1
            elif outcome == "DUPLICATE":
                bucket["dup"] += 1

    total = sum(tally.values())
    print(f"round {args.round}: {total} findings -> {tally}")
    print()
    print(f"{'model':<26}{'filed':>6}{'fixed':>7}{'skip':>6}{'dup':>5}{'prec':>7}")
    for model in sorted(per_model, key=lambda m: -per_model[m]["filed"]):
        b = per_model[model]
        prec = 100.0 * b["fixed"] / b["filed"] if b["filed"] else 0.0
        b["precision_pct"] = round(prec, 1)
        print(f"{model:<26}{b['filed']:>6}{b['fixed']:>7}{b['skipped']:>6}{b['dup']:>5}{prec:>6.0f}%")

    if problems:
        print("\nPROBLEMS (inspect before trusting the tally):")
        for p in problems:
            print("  -", p)

    # Orphan reports: a *_report.json with no matching batch .json. These are usually
    # findings the parent removed before dispatch (already fixed elsewhere, rendered-only,
    # or already disproved). They are deliberately excluded from the tally.
    batch_names = {os.path.basename(p)[:-5] for p in batch_files}
    orphans = [
        os.path.basename(p).replace("_report.json", "")
        for p in sorted(glob.glob(os.path.join(fixdir, "fix_batch_*_report.json")))
        if os.path.basename(p).replace("_report.json", "") not in batch_names
    ]
    if orphans:
        print("\nORPHAN REPORTS (deliberately excluded from the tally):")
        for name in orphans:
            print(f"  - {name}")

    out = os.path.join(rdir, "_precision.json")
    with open(out, "w") as fh:
        json.dump({m: {"model": m, **b} for m, b in per_model.items()}, fh, indent=1)
    print(f"\nwrote {out}")
    return 0 if not problems else 1


if __name__ == "__main__":
    sys.exit(main())
