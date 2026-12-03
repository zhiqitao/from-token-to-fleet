#!/usr/bin/env python3
"""Retry R30's 2 failed seats (GLM reasoning-starved, Muse timed out)."""
import json, re, os, urllib.request, time, sys
sys.path.insert(0, "/home/ubuntu/hermes-work/from-token-to-fleet/review/reviewer_fleet_harness")
# reuse parse_findings + run_seat from fleet_send by importing? simpler: inline minimal versions
OUT30 = "/home/ubuntu/.hermes/profiles/muta/cache/scratch/reviewer_fleet_r30"
CHAT = "https://api-im.eglb.intel.com/v1/chat/completions"

def load_key():
    for line in open(os.path.expanduser("~/.hermes/im-eglb.env")):
        m = re.search(r'IM_API_KEY\s*=\s*"?([^"\n]+)"?', line)
        if m: return m.group(1).strip()
    raise SystemExit("no key")
KEY = load_key()
dataurl = open(os.path.join(OUT30, "dataurl.txt")).read()
prompts = json.load(open(os.path.join(OUT30, "prompts.json")))

def parse_findings(text):
    s = re.sub(r"^```(?:json)?\s*|\s*```$", "", text.strip()).strip()
    for cand in (s, "{"+s+"}"):
        try:
            r = json.loads(cand)
            return r if isinstance(r, list) else (r.get("findings") or [])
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
                        return r if isinstance(r, list) else (r.get("findings") or [])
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
                        return r if isinstance(r, list) else (r.get("findings") or [])
                    except: break
    return None

def run_seat(model, budget):
    s = {"GLM-5.3-Flash":{"t":1.0,"p":0.95},"Muse-Spark-Open":{"t":1.0,"p":1.0}}[model]
    body = {"model": model, "max_tokens": budget, "stream": True,
            "temperature": s["t"], "top_p": s["p"]}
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
        open(os.path.join(OUT30, model+"_raw.txt"), "w").write(c)
        rows = parse_findings(c) if c else None
        if rows is not None:
            json.dump(rows, open(os.path.join(OUT30, model+"_findings.json"), "w"),
                      ensure_ascii=False, indent=1)
            return model, True, "%.0fs" % elapsed, len(rows), len(c), len("".join(reasoning))
        if c and budget < 128000:
            return ("RETRY", model, budget)
        return model, False, "%.0fs" % elapsed, None, len(c), len("".join(reasoning))
    except Exception as e:
        return model, False, "%.0fs" % (time.time()-t), None, 0, 0

print("[r30-retry] 2 failed seats, budget=64000", flush=True)
for model in ["GLM-5.3-Flash","Muse-Spark-Open"]:
    r = run_seat(model, 64000)
    if isinstance(r, tuple) and r and r[0] == "RETRY":
        r = run_seat(model, 128000)
    if isinstance(r, tuple) and r and r[0] != "RETRY":
        model, ok, elapsed, n, clen, rlen = r
        print("[%s] ok=%s %s findings=%s content=%dB reasoning=%dB" %
              (model, ok, elapsed, n, clen, rlen), flush=True)
print("[r30-retry] done", flush=True)
