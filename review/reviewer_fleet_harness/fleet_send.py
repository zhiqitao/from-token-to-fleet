#!/usr/bin/env python3
"""Reviewer-fleet whole-PDF review runner.
Usage: fleet_send.py <round>   (reads scratch/reviewer_fleet_r<round>/)
Kept in the repo (review/reviewer_fleet_harness/) so it survives scratch prunes.
"""
import json, re, base64, urllib.request, time, os, sys, concurrent.futures

SCRATCH = os.path.expanduser("~/.hermes/profiles/muta/cache/scratch")
ROUND = int(sys.argv[1]) if len(sys.argv) > 1 else 30
OUTDIR = os.path.join(SCRATCH, "reviewer_fleet_r%d" % ROUND)
ALL = ["DeepSeek-V4.1-Flash","MiMo-V2.6-Flash-RL","MiniMax-M3.1-Flash",
       "GLM-5.3-Flash","Qwen3.8-Flash-Next","HY4-Flash","Muse-Spark-Open"]
CHAT = "https://api-im.eglb.intel.com/v1/chat/completions"

CARD = {"DeepSeek-V4.1-Flash":{"t":1.0,"p":0.95},
        "MiMo-V2.6-Flash-RL":{"t":1.0,"p":0.95},
        "MiniMax-M3.1-Flash":{"t":1.0,"p":0.95},
        "GLM-5.3-Flash":{"t":1.0,"p":0.95},
        "Qwen3.8-Flash-Next":{"t":1.0,"p":0.95,"k":20},
        "HY4-Flash":{"t":0.9,"p":1.0},
        "Muse-Spark-Open":{"t":1.0,"p":1.0}}
BUDGET = {"MiMo-V2.6-Flash":64000,"Qwen3.8-Flash-Next":64000,
          "DeepSeek-V4.1-Flash":32000,"GLM-5.3-Flash":32000,
          "MiniMax-M3.1-Flash":24000,"HY4-Flash":24000,"Muse-Spark-Open":24000}

def load_key():
    for line in open(os.path.expanduser("~/.hermes/im-eglb.env")):
        m = re.search(r'IM_API_KEY\s*=\s*"?([^"\n]+)"?', line)
        if m: return m.group(1).strip()
    raise SystemExit("no IM_API_KEY")

KEY = load_key()
dataurl = open(os.path.join(OUTDIR, "dataurl.txt")).read()
prompts = json.load(open(os.path.join(OUTDIR, "prompts.json")))
live = [l.strip() for l in open(os.path.join(OUTDIR, "live_models.txt")) if l.strip()]
print("[r%d] whole-PDF review, %d live models, concurrency=3" % (ROUND, len(live)), flush=True)

FINDING_KEYS = {"issue", "description", "problem", "finding", "defect", "claim"}
TOOLCALL_KEYS = {"tool_use", "tool_call", "parameters", "function_call", "name"}


def _is_finding(d):
    """A row counts as a finding only if it describes a defect in words.

    Guards against degenerate model output: some seats hallucinate an agentic
    environment and emit a tool-call object ({"tool_use": "Bash", "parameters": ...})
    instead of a review. Such a row is NOT a finding and must not enter the tally.
    """
    if not isinstance(d, dict):
        return False
    keys = {str(k).lower() for k in d}
    if keys & TOOLCALL_KEYS and not (keys & FINDING_KEYS):
        return False
    return bool(keys & FINDING_KEYS)


def _filter_findings(rows):
    if not isinstance(rows, list):
        return []
    return [r for r in rows if _is_finding(r)]


def parse_findings(text):
    s = re.sub(r"^```(?:json)?\s*|\s*```$", "", text.strip()).strip()
    for cand in (s, "{"+s+"}"):
        try:
            r = json.loads(cand)
            return _filter_findings(r if isinstance(r, list) else (r.get("findings") or []))
        except: pass
    for oc, cc in [("[", "]"), ("{", "}")]:
        i = s.find(oc)
        if i < 0: continue
        depth=0; instr=False; esc=False
        for j in range(i, len(s)):
            ch = s[j]
            if instr:
                if esc: esc=False
                elif ch=="\\": esc=True
                elif ch=='"': instr=False
                continue
            if ch=='"': instr=True
            elif ch==oc: depth+=1
            elif ch==cc:
                depth-=1
                if depth==0:
                    try:
                        r = json.loads(s[i:j+1])
                        return _filter_findings(r if isinstance(r, list) else (r.get("findings") or []))
                    except: break
    s2 = re.sub(r'\\(.)', lambda m: m.group(0) if m.group(1) in '"\\/bfnrtu' else m.group(1), s)
    for oc, cc in [("[", "]"), ("{", "}")]:
        i = s2.find(oc)
        if i < 0: continue
        depth=0; instr=False; esc=False
        for j in range(i, len(s2)):
            ch = s2[j]
            if instr:
                if esc: esc=False
                elif ch=="\\": esc=True
                elif ch=='"': instr=False
                continue
            if ch=='"': instr=True
            elif ch==oc: depth+=1
            elif ch==cc:
                depth-=1
                if depth==0:
                    try:
                        r = json.loads(s2[i:j+1])
                        return _filter_findings(r if isinstance(r, list) else (r.get("findings") or []))
                    except: break
    return None

def run_seat(model, budget=None):
    s = CARD[model]
    if budget is None: budget = BUDGET.get(model, 24000)
    body = {"model": model, "max_tokens": budget, "stream": True,
            "temperature": s["t"], "top_p": s["p"]}
    if "k" in s: body["top_k"] = s["k"]
    if model == "Qwen3.8-Flash-Next":
        body["chat_template_kwargs"] = {"enable_thinking": False}
    body["messages"] = [{"role":"user","content":[
        {"type":"file","file":{"filename":"book.pdf","file_data":dataurl}},
        {"type":"text","text":prompts[model]}]}]
    data = json.dumps(body).encode()
    rq = urllib.request.Request(CHAT, data=data,
        headers={"Authorization":"Bearer "+KEY,"Content-Type":"application/json"})
    t = time.time(); content=[]; reasoning=[]
    try:
        with urllib.request.urlopen(rq, timeout=900) as resp:
            buf = b""
            for chunk in iter(lambda: resp.read(65536), b""):
                buf += chunk
                while b"\n" in buf:
                    line, buf = buf.split(b"\n", 1); line = line.strip()
                    if not line.startswith(b"data:"): continue
                    d = line[5:].strip()
                    if d == b"[DONE]": continue
                    try: o = json.loads(d)
                    except: continue
                    ch = (o.get("choices") or [{}])[0]; dl = ch.get("delta") or {}
                    if dl.get("content"): content.append(dl["content"])
                    if dl.get("reasoning_content"): reasoning.append(dl["reasoning_content"])
        c = "".join(content).strip()
        elapsed = time.time() - t
        open(os.path.join(OUTDIR, model+"_raw.txt"), "w").write(c)
        rows = parse_findings(c) if c else None
        if rows is not None:
            json.dump(rows, open(os.path.join(OUTDIR, model+"_findings.json"), "w"),
                      ensure_ascii=False, indent=1)
            return model, True, "%.0fs" % elapsed, len(rows), len(c), len("".join(reasoning))
        if c and budget < 128000:
            return ("RETRY", model, budget)
        return model, False, "%.0fs" % elapsed, None, len(c), len("".join(reasoning))
    except Exception as e:
        return model, False, "%.0fs" % (time.time()-t), None, 0, 0

results = {}; retries = []
with concurrent.futures.ThreadPoolExecutor(3) as ex:
    futs = {ex.submit(run_seat, m): m for m in live}
    for f in concurrent.futures.as_completed(futs):
        r = f.result()
        if isinstance(r, tuple) and r and r[0] == "RETRY":
            retries.append((r[1], 128000))
        else:
            model, ok, elapsed, n, clen, rlen = r
            results[model] = (ok, n, clen, rlen)
            print("[%s] ok=%s %s findings=%s content=%dB reasoning=%dB" %
                  (model, ok, elapsed, n, clen, rlen), flush=True)

for model, budget in retries:
    print("[%s] retry @%d" % (model, budget), flush=True)
    r = run_seat(model, budget)
    if isinstance(r, tuple) and r and r[0] == "RETRY":
        r = run_seat(model, 128000)
    if isinstance(r, tuple) and r and r[0] != "RETRY":
        model, ok, elapsed, n, clen, rlen = r
        results[model] = (ok, n, clen, rlen)
        print("[%s] retry ok=%s %s findings=%s content=%dB reasoning=%dB" %
              (model, ok, elapsed, n, clen, rlen), flush=True)

done = [m for m in ALL if os.path.exists(os.path.join(OUTDIR, m+"_findings.json"))]
print("[r%d] DONE | findings: %d/7 -> %s" % (ROUND, len(done), done), flush=True)
