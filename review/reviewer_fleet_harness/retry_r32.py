#!/usr/bin/env python3
"""Retry R32's failed seats: MiMo (503 at probe), MiniMax/GLM/Muse (0B content)."""
import json, re, os, urllib.request, time, sys
OUT = "/home/ubuntu/.hermes/profiles/muta/cache/scratch/reviewer_fleet_r32"
CHAT = "https://api-im.eglb.intel.com/v1/chat/completions"
MODELS = ["MiMo-V2.6-Flash-RL", "MiniMax-M3.1-Flash", "GLM-5.3-Flash", "Muse-Spark-Open"]

def load_key():
    for line in open(os.path.expanduser("~/.hermes/im-eglb.env")):
        m = re.search(r'IM_API_KEY\s*=\s*"?([^"\n]+)"?', line)
        if m: return m.group(1).strip()
    raise SystemExit("no key")

KEY = load_key()
dataurl = open(os.path.join(OUT, "dataurl.txt")).read()
prompts = json.load(open(os.path.join(OUT, "prompts.json")))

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
        # object-wise recovery for truncated arrays
        objs = []
        k = s.find("{")
        while k >= 0:
            d=0; ins=False; es=False; end=None
            for j in range(k, len(s)):
                ch = s[j]
                if ins:
                    if es: es=False
                    elif ch=="\\": es=True
                    elif ch=='"': ins=False
                    continue
                if ch=='"': ins=True
                elif ch=="{": d+=1
                elif ch=="}":
                    d-=1
                    if d==0:
                        end=j; break
            if end is None:
                frag=s[k:].rstrip()
                if frag.endswith('"') or frag.endswith(","):
                    frag=frag.rstrip(",")+"}"
                elif not frag.endswith("}"):
                    frag=frag+"}"
                try: objs.append(json.loads(frag))
                except: pass
                break
            try: objs.append(json.loads(s[k:end+1]))
            except: pass
            k = s.find("{", end+1)
        if objs: return objs
    return None

CARD = {"MiMo-V2.6-Flash-RL":{"t":1.0,"p":0.95},
        "MiniMax-M3.1-Flash":{"t":1.0,"p":0.95},
        "GLM-5.3-Flash":{"t":1.0,"p":0.95},
        "Muse-Spark-Open":{"t":1.0,"p":1.0}}

def run_seat(model, budget):
    s = CARD[model]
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
        with urllib.request.urlopen(rq, timeout=1200) as resp:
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
        open(os.path.join(OUT, model+"_raw.txt"), "w").write(c)
        rows = parse_findings(c) if c else None
        if rows is not None:
            json.dump(rows, open(os.path.join(OUT, model+"_findings.json"), "w"),
                      ensure_ascii=False, indent=1)
            return model, True, "%.0fs" % elapsed, len(rows), len(c), len("".join(reasoning))
        return model, False, "%.0fs" % elapsed, None, len(c), len("".join(reasoning))
    except Exception as e:
        return model, False, "%.0fs" % (time.time()-t), None, 0, "ERR:%s" % repr(e)[:40]

print("[r32-retry] %d seats, budget=128000" % len(MODELS), flush=True)
for model in MODELS:
    r = run_seat(model, 128000)
    if isinstance(r, tuple) and r[0] != "RETRY":
        model, ok, elapsed, n, clen, rlen = r
        print("[%s] ok=%s %s findings=%s content=%dB reasoning=%s" %
              (model, ok, elapsed, n, clen, rlen), flush=True)
print("[r32-retry] done", flush=True)
