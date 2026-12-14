#!/usr/bin/env python3
"""Build the three frozen workload files, deterministically.

These are INPUT fixtures, not results: synthetic enterprise-Q&A prompts with a
mechanically checkable rubric (see quality-rubric.md). The `rag-8k` context is
declared filler around a planted fact — it is padded to the target input length so
the prefill cost is realistic, and the filler is labelled as filler so nobody
mistakes it for a real document corpus.

Determinism: fixed seed, fixed template order, no timestamps in the output. Re-running
reproduces byte-identical files, which is what makes the recorded sha256 meaningful.

    python3 build_workloads.py --write-manifest
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import random

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
MANIFEST = os.path.join(ROOT, "manifest.json")

TOPICS = [
    ("escalation window", "four business hours"),
    ("retention period", "eighteen months"),
    ("rollback authority", "the on-call architect"),
    ("paging threshold", "p99 above 800 ms"),
    ("cache eviction policy", "least recently used with a sixty-minute floor"),
    ("incident severity ladder", "SEV1 through SEV4"),
    ("change freeze window", "the last three business days of each quarter"),
    ("capacity review cadence", "every second Tuesday"),
    ("key rotation interval", "ninety days"),
    ("data residency requirement", "the eu-central region only"),
    ("model promotion gate", "a shadow-traffic week at parity"),
    ("cost alert threshold", "eighty percent of the monthly envelope"),
    ("failover drill frequency", "once per quarter"),
    ("vendor exit clause", "one hundred and twenty days written notice"),
    ("audit log retention", "seven years"),
]

FILLER = ("The handbook section below is retained filler used only to reach the "
          "target input length; it carries no answer. ")


def fill_to(words: int, rng: random.Random) -> str:
    bank = ["service", "latency", "budget", "cluster", "queue", "policy", "review",
            "capacity", "region", "rollout", "practice", "owner", "threshold"]
    out = []
    while len(" ".join(out).split()) < words:
        out.append(rng.choice(bank))
    return FILLER * 3 + " ".join(out)


def rag_items(n: int, rng: random.Random) -> list[dict]:
    items = []
    for i in range(n):
        topic, answer = TOPICS[i % len(TOPICS)]
        context = fill_to(5600, rng)
        q = f"What is the {topic} stated in the policy?"
        items.append({
            "id": f"rag8k-{i + 1:02d}",
            "max_new_tokens": 300,
            "messages": [{"role": "user", "content":
                          f"Answer from the context only.\n\nCONTEXT:\n{context}\n\n"
                          f"POLICY: the {topic} is {answer}.\n\nQUESTION: {q}"}],
            "rubric": {"must_contain": [answer.split()[0]]},
            "note": "filler context is declared filler; the answer sentence is planted",
        })
    return items


def short_chat(n: int) -> list[dict]:
    items = []
    for i in range(n):
        topic, answer = TOPICS[i % len(TOPICS)]
        items.append({
            "id": f"chat-{i + 1:02d}",
            "max_new_tokens": 200,
            "messages": [
                {"role": "system", "content": "Answer in one sentence."},
                {"role": "user", "content": f"State the documented {topic} in the form '{answer}'."},
            ],
            "rubric": {"must_contain": [answer.split()[0]]},
        })
    return items


def long_decode(n: int) -> list[dict]:
    items = []
    for i in range(n):
        topic, answer = TOPICS[i % len(TOPICS)]
        items.append({
            "id": f"long-{i + 1:02d}",
            "max_new_tokens": 2000,
            "messages": [{"role": "user", "content":
                          f"Write a three-part operational note about the {topic}. "
                          f"End the note with the exact clause: '{answer}'."}],
            "rubric": {"must_contain": [answer.split()[0]]},
            "note": "tests instruction retention across a 2K output budget",
        })
    return items


def write(name: str, items: list[dict]) -> str:
    path = os.path.join(HERE, name)
    with open(path, "w", encoding="utf-8") as fh:
        for it in items:
            fh.write(json.dumps(it, sort_keys=True) + "\n")
    digest = hashlib.sha256(open(path, "rb").read()).hexdigest()
    print(f"{name}: {len(items)} items sha256={digest}")
    return digest


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--write-manifest", action="store_true",
                    help="record the hashes in manifest.json under workload_hashes")
    args = ap.parse_args()

    rng = random.Random(0)
    digests = {
        "benchmarks/model_currency/workloads/short-chat.jsonl": write("short-chat.jsonl", short_chat(30)),
        "benchmarks/model_currency/workloads/rag-8k.jsonl": write("rag-8k.jsonl", rag_items(15, rng)),
        "benchmarks/model_currency/workloads/long-decode.jsonl": write("long-decode.jsonl", long_decode(10)),
    }
    if args.write_manifest:
        with open(MANIFEST, encoding="utf-8") as fh:
            manifest = json.load(fh)
        manifest["workload_hashes"] = digests
        with open(MANIFEST, "w", encoding="utf-8") as fh:
            json.dump(manifest, fh, indent=2)
            fh.write("\n")
        print(f"recorded {len(digests)} hashes in manifest.json")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
