#!/usr/bin/env python3
"""Gate: fail if the study's identity pins are broken.

Checks (each maps to a protocol rule, all fail-closed):
  1. every manifest model has a 7-40 hex `checkpoint_revision` (branch names invalid)
  2. no raw row carries a revision absent from the manifest, or a branch name
  3. every raw `run_id` referenced by summary.csv exists as a file in results/raw/
  4. every failed row has a matching entry in results/failures.md
  5. workload files hash to the sha256 recorded in manifest.json (when recorded)
  6. `measurements` in the manifest is consistent with the files on disk

Exit 0 = consistent, 1 = at least one violation. On today's tree (no raw rows,
no summary rows, no recorded hashes) the only possible violations are (1)/(5),
so a clean pass here means "the scaffold is self-consistent", NOT "measured".
"""
from __future__ import annotations

import csv
import glob
import hashlib
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MANIFEST = os.path.join(ROOT, "manifest.json")
RAW = os.path.join(ROOT, "results", "raw")
SUMMARY = os.path.join(ROOT, "results", "summary.csv")
FAILURES = os.path.join(ROOT, "results", "failures.md")

SHA = re.compile(r"^[0-9a-f]{7,40}$")


def main() -> int:
    problems: list[str] = []
    try:
        with open(MANIFEST, encoding="utf-8") as fh:
            manifest = json.load(fh)
    except Exception as exc:                              # noqa: BLE001
        print(f"FAIL cannot read manifest: {exc}")
        return 1

    # 1 — checkpoint pins. A model with no checkpoint_id yet is a PENDING pin
    # (allowed only while nothing has been run against it); a named model with a
    # branch name or a missing SHA is a violation.
    pending = []
    for model in manifest.get("matrix", {}).get("models", []):
        rev = model.get("checkpoint_revision")
        if not model.get("checkpoint_id"):
            pending.append(model.get("family"))
            continue
        if not rev or not SHA.match(str(rev)):
            problems.append(f"model {model.get('checkpoint_id')}: "
                            f"checkpoint_revision {rev!r} is not a commit SHA")

    # 2 — raw rows vs manifest revisions
    known = {str(m.get("checkpoint_revision")) for m in
             manifest.get("matrix", {}).get("models", []) if m.get("checkpoint_revision")}
    raw_rows, raw_ids = 0, set()
    for path in sorted(glob.glob(os.path.join(RAW, "*.jsonl"))):
        with open(path, encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if not line:
                    continue
                raw_rows += 1
                row = json.loads(line)
                raw_ids.add(row.get("run_id"))
                rev = str(row.get("model_revision"))
                if not SHA.match(rev):
                    problems.append(f"{os.path.basename(path)}: model_revision {rev!r} is not a SHA")
                elif rev not in known:
                    problems.append(f"{os.path.basename(path)}: revision {rev[:12]} not in manifest")
                if row.get("status") not in ("ok", "oom", "timeout", "error"):
                    problems.append(f"{os.path.basename(path)}: bad status {row.get('status')!r}")
                if row.get("status") == "ok" and row.get("first_token_ts") is None:
                    problems.append(f"{os.path.basename(path)}: ok row without first_token_ts")

    # 3 — summary refers only to existing raw runs
    if os.path.exists(SUMMARY):
        with open(SUMMARY, newline="", encoding="utf-8") as fh:
            for row in csv.DictReader(fh):
                for rid in (row.get("run_id") or "").split(","):
                    rid = rid.strip()
                    if rid and not os.path.exists(os.path.join(RAW, f"{rid}.jsonl")):
                        problems.append(f"summary.csv cites missing raw run {rid}")

    # 4 — failures logged
    if raw_rows:
        failed_ids = set()
        for path in sorted(glob.glob(os.path.join(RAW, "*.jsonl"))):
            with open(path, encoding="utf-8") as fh:
                for line in fh:
                    if line.strip():
                        row = json.loads(line)
                        if row.get("status") != "ok":
                            failed_ids.add(row.get("run_id"))
        if failed_ids:
            body = open(FAILURES, encoding="utf-8").read() if os.path.exists(FAILURES) else ""
            for rid in sorted(failed_ids):
                if rid not in body:
                    problems.append(f"failed run {rid} absent from results/failures.md")

    # 5 — workload hashes
    for path, expected in (manifest.get("workload_hashes") or {}).items():
        full = os.path.join(ROOT, path)
        if not os.path.exists(full):
            # manifest may record repo-root-relative paths; accept either base
            alt = os.path.join(os.path.dirname(os.path.dirname(ROOT)), path)
            full = alt if os.path.exists(alt) else full
        if not os.path.exists(full):
            problems.append(f"workload {path} recorded in manifest but missing on disk")
            continue
        digest = hashlib.sha256(open(full, "rb").read()).hexdigest()
        if digest != expected:
            problems.append(f"workload {path} hash drifted: {digest[:12]} != {expected[:12]}")

    # 6 — measurement bookkeeping
    declared = manifest.get("measurement_count")
    if declared is not None and declared != raw_rows:
        problems.append(f"manifest measurement_count={declared} but {raw_rows} raw rows on disk")

    if problems:
        print(f"FAIL {len(problems)} problem(s):")
        for p in problems:
            print("  -", p)
        return 1
    print(f"PASS scaffold consistent (raw_rows={raw_rows}, "
          f"manifest status={manifest.get('status')!r}) — this is not a measurement result")
    if pending:
        print(f"NOTE pending checkpoint pins (must be resolved before Stage 2): {pending}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
