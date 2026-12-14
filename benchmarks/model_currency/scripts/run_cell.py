#!/usr/bin/env python3
"""Execute ONE matrix cell of the DGX Spark model-currency study.

Emits exactly the raw record defined in ../protocol.md §3:
    results/raw/<run_id>.jsonl      one JSON object per request
    results/raw/<run_id>.meta.json  runtime build / driver / power mode / ambient temp

Design rules (deliberate, do not "simplify"):
  * Nothing is estimated. Timestamps come from time.monotonic() around the live
    stream; token counts come from the tokenizer and from counted deltas.
  * Non-`ok` outcomes are DATA, not exceptions. OOM, timeout and transport
    errors are written as rows with status `oom` / `timeout` / `error`.
  * `peak_allocated_bytes` is only written when a real allocator counter was
    read. If no counter source is configured the field is null and a companion
    `peak_source: "unavailable"` is written, so reduce.py can exclude the row
    from any memory claim. It is never guessed from model size.
  * `--dry-run` resolves and prints the cell, then exits without writing.

Usage (on the lab machine, against an OpenAI-compatible server):
    python3 run_cell.py --base-url http://spark-a:8000 --model Qwen/Qwen3.8-27B \
        --revision 1d4bf0f2ff6012fd82039f2fa52739d0dd7c60c0 \
        --stage 2 --precision bf16 --context 8192 --concurrency 4 --repeat 1 \
        --workload workloads/rag-8k.jsonl \
        --peak-cmd 'nvidia-smi --query-gpu=memory.used --format=csv,noheader,nounits'
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import time
import urllib.error
import urllib.request

VALID_STATUS = ("ok", "oom", "timeout", "error")


def now() -> float:
    """Monotonic seconds — comparable only within one process, which is the point."""
    return time.monotonic()


def slug(model: str) -> str:
    return re.sub(r"[^A-Za-z0-9.]+", "-", model.split("/")[-1]).strip("-").lower()


def make_run_id(args, rep: int) -> str:
    stamp = time.strftime("%Y%m%d-%H%M")
    return (f"{stamp}-s{args.stage}-{slug(args.model)}-{args.precision}"
            f"-c{args.context}-n{args.concurrency}-r{rep}")


def read_peak_bytes(cmd: str | None) -> tuple[int | None, str]:
    """Read a real allocator/VRAM counter. Never derive it from parameter count."""
    if not cmd:
        return None, "unavailable"
    try:
        out = subprocess.run(cmd, shell=True, capture_output=True, text=True,
                             timeout=10, check=False).stdout
    except Exception as exc:                              # noqa: BLE001
        return None, f"unavailable:{type(exc).__name__}"
    m = re.search(r"\d+", out)
    if not m:
        return None, "unavailable:no-number"
    value = int(m.group(0))
    # nvidia-smi reports MiB; a byte-scale allocator reports bytes. Disambiguate
    # on magnitude only when the command says so, never silently.
    if "nvidia-smi" in cmd or "MiB" in out or "mib" in out.lower():
        return value * 1024 * 1024, "nvidia-smi:used_mib*1048576"
    return value, "cmd:raw"


def load_workload(path: str) -> list[dict]:
    items = []
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if line:
                items.append(json.loads(line))
    if not items:
        sys.exit(f"workload {path} has zero items — refusing to emit an empty run")
    return items


def count_tokens(tokenizer, text: str) -> int | None:
    if tokenizer is None:
        return None
    return len(tokenizer(text, add_special_tokens=False)["input_ids"])


def stream_request(base_url: str, model: str, messages: list[dict],
                   max_new_tokens: int, timeout_s: float) -> dict:
    """One streaming chat completion. Returns timings + counted output tokens."""
    payload = json.dumps({
        "model": model,
        "messages": messages,
        "max_tokens": max_new_tokens,
        "temperature": 0,
        "seed": 0,
        "stream": True,
    }).encode()
    req = urllib.request.Request(
        base_url.rstrip("/") + "/v1/chat/completions",
        data=payload,
        headers={"Content-Type": "application/json"},
    )
    t0 = now()
    first = last = None
    deltas = 0
    text_parts: list[str] = []
    try:
        with urllib.request.urlopen(req, timeout=timeout_s) as resp:
            for raw in resp:
                line = raw.decode("utf-8", "replace").strip()
                if not line.startswith("data:"):
                    continue
                body = line[5:].strip()
                if body == "[DONE]":
                    break
                try:
                    chunk = json.loads(body)
                except json.JSONDecodeError:
                    continue
                choices = chunk.get("choices") or []
                if not choices:
                    continue
                piece = (choices[0].get("delta") or {}).get("content")
                if piece:
                    if first is None:
                        first = now()
                    last = now()
                    deltas += 1
                    text_parts.append(piece)
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", "replace")[:400]
        status = "oom" if ("out of memory" in detail.lower()
                           or "cuda oom" in detail.lower()) else "error"
        return {"status": status, "error": f"HTTP {exc.code}: {detail}",
                "request_ts": t0, "first_token_ts": None, "last_token_ts": None,
                "output_tokens": 0, "text": ""}
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        status = "timeout" if "timed out" in str(exc).lower() else "error"
        return {"status": status, "error": f"{type(exc).__name__}: {exc}",
                "request_ts": t0, "first_token_ts": None, "last_token_ts": None,
                "output_tokens": 0, "text": ""}

    if first is None:
        return {"status": "error", "error": "stream produced no content tokens",
                "request_ts": t0, "first_token_ts": None, "last_token_ts": None,
                "output_tokens": 0, "text": ""}
    return {"status": "ok", "error": None, "request_ts": t0,
            "first_token_ts": first, "last_token_ts": last,
            "output_tokens": deltas, "text": "".join(text_parts)}


def grade(item: dict, text: str) -> bool | None:
    """Per-item pass/fail from the item's own rubric. No rubric -> None, not True."""
    rubric = item.get("rubric")
    if rubric is None:
        return None
    if "must_contain" in rubric:
        return all(s.lower() in text.lower() for s in rubric["must_contain"])
    if "regex" in rubric:
        return re.search(rubric["regex"], text) is not None
    return None


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base-url", default="http://127.0.0.1:8000")
    ap.add_argument("--model", required=True)
    ap.add_argument("--revision", required=True,
                    help="HF commit SHA — a branch name is rejected")
    ap.add_argument("--stage", type=int, required=True, choices=[1, 2, 3])
    ap.add_argument("--precision", required=True, choices=["bf16", "fp8"])
    ap.add_argument("--context", type=int, required=True)
    ap.add_argument("--concurrency", type=int, required=True)
    ap.add_argument("--repeat", type=int, default=1)
    ap.add_argument("--workload", required=True)
    ap.add_argument("--out-dir", default="benchmarks/model_currency/results/raw")
    ap.add_argument("--peak-cmd", default=None)
    ap.add_argument("--timeout", type=float, default=300.0)
    ap.add_argument("--tokenizer", default=None,
                    help="HF tokenizer id; defaults to --model")
    ap.add_argument("--system", default="1x_spark", choices=["1x_spark", "2x_spark"])
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    if not re.fullmatch(r"[0-9a-f]{7,40}", args.revision):
        sys.exit(f"--revision '{args.revision}' is not a commit SHA; pin the checkpoint")

    items = load_workload(args.workload)
    run_id = make_run_id(args, args.repeat)
    if args.dry_run:
        print(json.dumps({
            "run_id": run_id, "system": args.system, "model": args.model,
            "revision": args.revision, "stage": args.stage,
            "precision": args.precision, "context": args.context,
            "concurrency": args.concurrency, "repeat": args.repeat,
            "workload": args.workload, "items": len(items),
            "would_write": [f"{run_id}.jsonl", f"{run_id}.meta.json"],
            "note": "dry run — nothing executed, nothing written",
        }, indent=2))
        return 0

    try:
        from transformers import AutoTokenizer  # noqa: PLC0415
        tok = AutoTokenizer.from_pretrained(args.tokenizer or args.model)
    except Exception as exc:                              # noqa: BLE001
        print(f"WARNING: tokenizer unavailable ({exc}); input_tokens will be null "
              f"and those rows are excluded from prefill-rate claims", file=sys.stderr)
        tok = None

    os.makedirs(args.out_dir, exist_ok=True)
    raw_path = os.path.join(args.out_dir, f"{run_id}.jsonl")
    meta_path = os.path.join(args.out_dir, f"{run_id}.meta.json")

    peak_bytes, peak_source = read_peak_bytes(args.peak_cmd)
    meta = {
        "run_id": run_id, "stage": args.stage, "system": args.system,
        "model": args.model, "model_revision": args.revision,
        "precision": args.precision, "context": args.context,
        "concurrency": args.concurrency, "repeat": args.repeat,
        "workload": args.workload, "workload_items": len(items),
        "base_url": args.base_url, "started_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "serving_stack": os.environ.get("SERVING_STACK", "unrecorded"),
        "driver": os.environ.get("DRIVER_VERSION", "unrecorded"),
        "power_mode": os.environ.get("POWER_MODE", "unrecorded"),
        "ambient_c": os.environ.get("AMBIENT_C", "unrecorded"),
        "peak_source": peak_source,
        "warmup_requests": 2,
    }
    with open(meta_path, "w", encoding="utf-8") as fh:
        json.dump(meta, fh, indent=2)
        fh.write("\n")

    rows, warm = [], 2
    for idx, item in enumerate(items):
        messages = item.get("messages") or [{"role": "user", "content": item["prompt"]}]
        res = stream_request(args.base_url, args.model, messages,
                             int(item.get("max_new_tokens", 300)), args.timeout)
        if idx < warm:            # discarded warm-up, per protocol §4
            continue
        rows.append({
            "run_id": run_id,
            "stage": args.stage,
            "system": args.system,
            "item_id": item.get("id"),
            "model_revision": args.revision,
            "precision": args.precision,
            "context_tokens": args.context,
            "concurrency": args.concurrency,
            "input_tokens": count_tokens(tok, messages[-1]["content"]),
            "output_tokens": res["output_tokens"],
            "request_ts": round(res["request_ts"], 6),
            "first_token_ts": round(res["first_token_ts"], 6) if res["first_token_ts"] else None,
            "last_token_ts": round(res["last_token_ts"], 6) if res["last_token_ts"] else None,
            "status": res["status"],
            "error": res["error"],
            "quality_pass": grade(item, res["text"]) if res["status"] == "ok" else None,
            "peak_allocated_bytes": peak_bytes,
            "peak_source": peak_source,
        })

    with open(raw_path, "w", encoding="utf-8") as fh:
        for row in rows:
            fh.write(json.dumps(row, sort_keys=True) + "\n")

    ok = sum(1 for r in rows if r["status"] == "ok")
    print(f"{run_id}: wrote {len(rows)} rows ({ok} ok) -> {raw_path}")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
