#!/usr/bin/env python3
"""Validate review/model-evidence-registry.json against the M09 contract.

Checks (each printed PASS/FAIL, exit 1 if any fails):
  1. schema    — 20 fields per row, enums valid, no empty required cells
  2. revisions — checkpoint_revision is a 40-char lowercase SHA (or null when constructed)
  3. locations — every manuscript_locations path exists and the cited line range is inside the file
  4. crosswalk — every example_id / derivation_id / revision in the JSON also appears in the .md
  5. honesty   — measurement_status == "measured" only with an evidence artifact on disk
  6. checklist — the 6-check regression checklist exists and names six checks

Style: stdlib only, no network. Run from the repo root:
    python3 review/check_model_registry.py
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
REG = ROOT / "review" / "model-evidence-registry.json"
MD = ROOT / "review" / "model-evidence-registry.md"
CHECKLIST = ROOT / "review" / "model-currency-regression-checklist.md"

FIELDS = [
    "example_id", "manuscript_locations", "model_family", "checkpoint_id",
    "checkpoint_revision", "release_date", "source_url", "source_access_date",
    "provenance_axis", "epistemic_status", "measurement_status",
    "attention_geometry", "context_contract", "precision", "license_url",
    "runtime_commit", "evidence_artifact", "derivation_id", "reviewer",
    "unresolved_questions",
]
SHA = re.compile(r"^[0-9a-f]{40}$")
LOC = re.compile(r"^(?P<path>[^:]+?):L(?P<a>\d+)(?:-L(?P<b>\d+))?")

failures: list[str] = []


def fail(check: str, msg: str) -> None:
    failures.append(f"[{check}] {msg}")


def check_schema(rows, enums):
    for r in rows:
        rid = r.get("example_id", "<no id>")
        for f in FIELDS:
            if f not in r:
                fail("schema", f"{rid}: missing field {f}")
        extra = set(r) - set(FIELDS)
        if extra:
            fail("schema", f"{rid}: unexpected fields {sorted(extra)}")
        for f in ("example_id", "model_family", "attention_geometry",
                  "context_contract", "precision", "evidence_artifact",
                  "derivation_id", "reviewer"):
            if not str(r.get(f, "")).strip():
                fail("schema", f"{rid}: empty {f}")
        axis = r.get("provenance_axis") or []
        if not axials_ok(axis, enums["provenance_axis"]):
            fail("schema", f"{rid}: provenance_axis {axis} outside enum")
        ms = r.get("measurement_status", "")
        if ms not in enums["measurement_status"]:
            fail("schema", f"{rid}: measurement_status '{ms}' outside enum")
    print(f"1. schema    — {len(rows)} rows x {len(FIELDS)} fields")


def axials_ok(values, allowed):
    """Axis cells may combine labels ('[1P]', '[canonical scenario]')."""
    return all(any(a in v for a in allowed) for v in values) if values else False


def check_revisions(rows):
    for r in rows:
        rid, rev, cid = r["example_id"], r.get("checkpoint_revision"), r.get("checkpoint_id")
        if cid is None:
            if rev is not None:
                fail("revisions", f"{rid}: revision set without a checkpoint_id")
            continue
        if rev is None:
            fail("revisions", f"{rid}: checkpoint {cid} has no pinned revision")
        elif not SHA.match(rev):
            fail("revisions", f"{rid}: revision '{rev}' is not a 40-char lowercase SHA")
    print("2. revisions — every checkpoint pinned to a 40-char SHA")


def check_locations(rows):
    n = 0
    for r in rows:
        for loc in r.get("manuscript_locations") or []:
            m = LOC.match(loc)
            if not m:
                fail("locations", f"{r['example_id']}: unparsable locator {loc!r}")
                continue
            p = ROOT / m.group("path")
            if not p.exists():
                fail("locations", f"{r['example_id']}: missing file {m.group('path')}")
                continue
            total = len(p.read_text(encoding="utf-8").splitlines())
            a = int(m.group("a"))
            b = int(m.group("b") or a)
            if not (1 <= a <= b <= total):
                fail("locations", f"{r['example_id']}: {m.group('path')} L{a}-L{b} outside 1..{total}")
            n += 1
    print(f"3. locations — {n} locators resolve to real file:line ranges")


def check_crosswalk(rows):
    md = MD.read_text(encoding="utf-8")
    for r in rows:
        for key in ("example_id", "derivation_id"):
            if r[key] not in md:
                fail("crosswalk", f"{r['example_id']}: {key} '{r[key]}' absent from the .md")
        rev = r.get("checkpoint_revision")
        if rev and rev not in md:
            fail("crosswalk", f"{r['example_id']}: revision {rev[:8]}… absent from the .md")
        cid = r.get("checkpoint_id")
        if cid and cid not in md:
            fail("crosswalk", f"{r['example_id']}: checkpoint {cid} absent from the .md")
    print(f"4. crosswalk — {len(rows)} rows agree with model-evidence-registry.md")


def check_honesty(rows):
    measured = 0
    for r in rows:
        if r["measurement_status"] != "measured":
            continue
        measured += 1
        art = r.get("evidence_artifact") or ""
        candidate = next((ROOT / p for p in art.split(";") if p.strip() and (ROOT / p.strip()).exists()), None)
        if candidate is None:
            fail("honesty", f"{r['example_id']}: 'measured' with no artifact on disk ({art!r})")
    if measured == 0:
        print("5. honesty   — 0 MEASURED rows: no [LAB] claim is licensed by this registry")
    else:
        print(f"5. honesty   — {measured} MEASURED row(s), each backed by an artifact")


def check_checklist():
    if not CHECKLIST.exists():
        fail("checklist", f"missing {CHECKLIST.relative_to(ROOT)}")
        return
    text = CHECKLIST.read_text(encoding="utf-8")
    found = sorted({int(m) for m in re.findall(r"^##\s+Check\s+(\d+)", text, re.M)})
    if found != [1, 2, 3, 4, 5, 6]:
        fail("checklist", f"expected checks 1-6, found {found}")
    print(f"6. checklist — checks found: {found}")


def main() -> int:
    data = json.loads(REG.read_text(encoding="utf-8"))
    rows = data["rows"]
    if data.get("fields") != FIELDS:
        fail("schema", "top-level 'fields' does not match the 20-field contract")
    check_schema(rows, data["enums"])
    check_revisions(rows)
    check_locations(rows)
    check_crosswalk(rows)
    check_honesty(rows)
    check_checklist()

    if failures:
        print(f"\nFAIL — {len(failures)} problem(s):")
        for f in failures:
            print("  " + f)
        return 1
    print("\nPASS — registry is internally consistent and its locators resolve.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
