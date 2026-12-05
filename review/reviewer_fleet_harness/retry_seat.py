#!/usr/bin/env python3
"""Retry ONE seat on an already-prepared fleet round.

Usage:
    python3 review/reviewer_fleet_harness/retry_seat.py <round> <model> [max_tokens]

Why: a seat can return degenerate output (e.g. MiniMax emitted a hallucinated
{"tool_use": "Bash"} object instead of a review). That is a seat failure, not a
clean result, so the round cannot be called converged until the seat has actually
reviewed the book. This script re-asks that single seat.

Self-contained on purpose: run_round.py has module-level side effects and cannot
be imported safely.
"""
import json
import os
import re
import sys
import time
import urllib.request

CHAT = "https://api-im.eglb.intel.com/v1/chat/completions"
CARD = {
    "DeepSeek-V4.1-Flash": {"t": 1.0, "p": 0.95},
    "MiMo-V2.6-Flash-RL": {"t": 1.0, "p": 0.95},
    "MiniMax-M3.1-Flash": {"t": 1.0, "p": 0.95},
    "GLM-5.3-Flash": {"t": 1.0, "p": 0.95},
    "Qwen3.8-Flash-Next": {"t": 1.0, "p": 0.95},
    "HY4-Flash": {"t": 0.9, "p": 1.0},
    "Muse-Spark-Open": {"t": 1.0, "p": 1.0},
}
FINDING_KEYS = {"issue", "description", "problem", "finding", "defect", "claim"}
TOOLCALL_KEYS = {"tool_use", "tool_call", "parameters", "function_call"}


def load_key():
    env_path = os.path.expanduser("~/.hermes/im-eglb.env")
    with open(env_path) as fh:
        for line in fh:
            if line.strip().startswith("IM_API_KEY"):
                return line.split("=", 1)[1].strip().strip('"').strip("'")
    raise SystemExit("IM_API_KEY not found in ~/.hermes/im-eglb.env")


def is_finding(d):
    if not isinstance(d, dict):
        return False
    keys = {str(k).lower() for k in d}
    if keys & TOOLCALL_KEYS and not (keys & FINDING_KEYS):
        return False
    return bool(keys & FINDING_KEYS)


def parse_findings(text):
    s = re.sub(r"^```(?:json)?\s*|\s*```$", "", text.strip()).strip()
    try:
        r = json.loads(s)
        rows = r if isinstance(r, list) else (r.get("findings") or [])
        return [x for x in rows if is_finding(x)]
    except Exception:
        pass
    for oc, cc in (("[", "]"), ("{", "}")):
        i = s.find(oc)
        if i < 0:
            continue
        depth, instr, esc = 0, False, False
        for j in range(i, len(s)):
            ch = s[j]
            if instr:
                if esc:
                    esc = False
                elif ch == "\\":
                    esc = True
                elif ch == '"':
                    instr = False
                continue
            if ch == '"':
                instr = True
            elif ch == oc:
                depth += 1
            elif ch == cc:
                depth -= 1
                if depth == 0:
                    try:
                        r = json.loads(s[i:j + 1])
                        rows = r if isinstance(r, list) else (r.get("findings") or [])
                        return [x for x in rows if is_finding(x)]
                    except Exception:
                        break
    return []


def main():
    if len(sys.argv) < 3:
        raise SystemExit(__doc__)
    rd, model = int(sys.argv[1]), sys.argv[2]
    budget = int(sys.argv[3]) if len(sys.argv) > 3 else 128000
    outdir = os.path.expanduser(f"~/.hermes/profiles/muta/cache/scratch/reviewer_fleet_r{rd}")
    prompts = json.load(open(os.path.join(outdir, "prompts.json")))
    dataurl = open(os.path.join(outdir, "dataurl.txt")).read()
    card = CARD.get(model, {"t": 1.0, "p": 0.95})

    body = {
        "model": model,
        "messages": [{
            "role": "user",
            "content": [
                {"type": "text", "text": prompts[model]},
                {"type": "file", "file": {"filename": "from-token-to-fleet.pdf", "file_data": dataurl}},
            ],
        }],
        "max_tokens": budget,
        "temperature": card["t"],
        "top_p": card["p"],
        "stream": True,
    }
    if model == "Qwen3.8-Flash-Next":
        body["enable_thinking"] = False

    req = urllib.request.Request(
        CHAT, data=json.dumps(body).encode(),
        headers={"Authorization": f"Bearer {load_key()}", "Content-Type": "application/json"},
    )
    t0 = time.time()
    parts, reasoning = [], 0
    try:
        with urllib.request.urlopen(req, timeout=3600) as resp:
            for raw in resp:
                line = raw.decode("utf-8", "ignore").strip()
                if not line.startswith("data:"):
                    continue
                payload = line[5:].strip()
                if payload in ("", "[DONE]"):
                    continue
                try:
                    delta = json.loads(payload)["choices"][0].get("delta", {})
                except Exception:
                    continue
                if delta.get("content"):
                    parts.append(delta["content"])
                if delta.get("reasoning_content"):
                    reasoning += len(delta["reasoning_content"])
    except Exception as exc:  # noqa: BLE001
        print(f"[{model}] stream error: {type(exc).__name__}: {exc}")

    content = "".join(parts)
    findings = parse_findings(content)
    print(f"[{model}] {time.time()-t0:.0f}s content={len(content)}B "
          f"reasoning={reasoning}B findings={len(findings)}")
    open(os.path.join(outdir, f"{model}_retry_raw.txt"), "w").write(content)
    json.dump(findings, open(os.path.join(outdir, f"{model}_retry_findings.json"), "w"), indent=1)
    for f in findings:
        print("  -", json.dumps(f, ensure_ascii=False)[:500])


if __name__ == "__main__":
    main()
