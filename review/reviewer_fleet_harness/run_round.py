#!/usr/bin/env python3
"""Health-probe then run the reviewer fleet for a round (single entrypoint).
Usage: run_round.py <round>
Writes <round>/live_models.txt, then invokes the same seat logic inline.
"""
import json, re, os, sys, urllib.request, time, concurrent.futures

SCRATCH = os.path.expanduser("~/.hermes/profiles/muta/cache/scratch")
ROUND = int(sys.argv[1])
OUT = os.path.join(SCRATCH, "reviewer_fleet_r%d" % ROUND)
CHAT = "https://api-im.eglb.intel.com/v1/chat/completions"
ALL = ["DeepSeek-V4.1-Flash","MiMo-V2.6-Flash-RL","MiniMax-M3.1-Flash",
       "GLM-5.3-Flash","Qwen3.8-Flash-Next","HY4-Flash","Muse-Spark-Open"]
CARD = {"DeepSeek-V4.1-Flash":{"t":1.0,"p":0.95},"MiMo-V2.6-Flash-RL":{"t":1.0,"p":0.95},
        "MiniMax-M3.1-Flash":{"t":1.0,"p":0.95},"GLM-5.3-Flash":{"t":1.0,"p":0.95},
        "Qwen3.8-Flash-Next":{"t":1.0,"p":0.95,"k":20},"HY4-Flash":{"t":0.9,"p":1.0},
        "Muse-Spark-Open":{"t":1.0,"p":1.0}}
BUDGET = {"MiMo-V2.6-Flash-RL":96000,"Qwen3.8-Flash-Next":64000,
          "DeepSeek-V4.1-Flash":48000,"GLM-5.3-Flash":48000,
          "MiniMax-M3.1-Flash":48000,"HY4-Flash":32000,"Muse-Spark-Open":32000}

def load_key():
    for line in open(os.path.expanduser("~/.hermes/im-eglb.env")):
        m = re.search(r'IM_API_KEY\s*=\s*"?([^"\n]+)"?', line)
        if m: return m.group(1).strip()
    raise SystemExit("no key")

KEY = load_key()
dataurl = open(os.path.join(OUT, "dataurl.txt")).read()
prompts = json.load(open(os.path.join(OUT, "prompts.json")))

FINDING_KEYS = {"issue", "description", "problem", "finding", "defect", "claim"}
TOOLCALL_KEYS = {"tool_use", "tool_call", "parameters", "function_call"}


def _is_finding(d):
    """True only for rows that describe a defect in words.

    Guards against degenerate seat output: some models hallucinate an agentic
    environment and emit a tool-call object ({"tool_use": "Bash", ...}) instead of
    a review. Such a row must never be counted as a finding.
    """
    if not isinstance(d, dict):
        return False
    keys = {str(k).lower() for k in d}
    if keys & TOOLCALL_KEYS and not (keys & FINDING_KEYS):
        return False
    return bool(keys & FINDING_KEYS)


def _filter_findings(rows):
    return [r for r in rows if _is_finding(r)] if isinstance(rows, list) else []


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
        objs=[]; k=s.find("{")
        while k>=0:
            d=0; ins=False; es=False; end=None
            for j in range(k,len(s)):
                ch=s[j]
                if ins:
                    if es: es=False
                    elif ch=="\\": es=True
                    elif ch=='"': ins=False
                    continue
                if ch=='"': ins=True
                elif ch=="{": d+=1
                elif ch=="}":
                    d-=1
                    if d==0: end=j; break
            if end is None:
                frag=s[k:].rstrip()
                if frag.endswith('"') or frag.endswith(","): frag=frag.rstrip(",")+"}"
                elif not frag.endswith("}"): frag=frag+"}"
                try: objs.append(json.loads(frag))
                except: pass
                break
            try: objs.append(json.loads(s[k:end+1]))
            except: pass
            k=s.find("{", end+1)
        if objs: return objs
    return None

def call(model, budget, timeout=1500):
    s=CARD[model]
    body={"model":model,"max_tokens":budget,"stream":True,"temperature":s["t"],"top_p":s["p"]}
    if "k" in s: body["top_k"]=s["k"]
    if model=="Qwen3.8-Flash-Next": body["chat_template_kwargs"]={"enable_thinking":False}
    body["messages"]=[{"role":"user","content":[
        {"type":"file","file":{"filename":"book.pdf","file_data":dataurl}},
        {"type":"text","text":prompts[model]}]}]
    rq=urllib.request.Request(CHAT,data=json.dumps(body).encode(),
        headers={"Authorization":"Bearer "+KEY,"Content-Type":"application/json"})
    t=time.time(); content=[]; reasoning=[]
    try:
        with urllib.request.urlopen(rq,timeout=timeout) as resp:
            buf=b""
            for chunk in iter(lambda: resp.read(65536), b""):
                buf+=chunk
                while b"\n" in buf:
                    line,buf=buf.split(b"\n",1); line=line.strip()
                    if not line.startswith(b"data:"): continue
                    d=line[5:].strip()
                    if d==b"[DONE]": continue
                    try: o=json.loads(d)
                    except: continue
                    ch=(o.get("choices") or [{}])[0]; dl=ch.get("delta") or {}
                    if dl.get("content"): content.append(dl["content"])
                    if dl.get("reasoning_content"): reasoning.append(dl["reasoning_content"])
        return "".join(content).strip(), "".join(reasoning), time.time()-t, None
    except Exception as e:
        return None, "", time.time()-t, repr(e)[:60]

def probe(model):
    # Text-only liveness probe. Do NOT attach the PDF: with enable_thinking models
    # the file + small max_tokens makes reasoning consume the whole budget and
    # content comes back empty, which would falsely mark the seat as EMPTY.
    s=CARD[model]
    body={"model":model,"max_tokens":4000,"stream":True,"temperature":s["t"],"top_p":s["p"]}
    if "k" in s: body["top_k"]=s["k"]
    if model=="Qwen3.8-Flash-Next": body["chat_template_kwargs"]={"enable_thinking":False}
    body["messages"]=[{"role":"user","content":"Reply with exactly: PONG"}]
    rq=urllib.request.Request(CHAT,data=json.dumps(body).encode(),
        headers={"Authorization":"Bearer "+KEY,"Content-Type":"application/json"})
    t=time.time(); content=[]
    try:
        with urllib.request.urlopen(rq,timeout=180) as resp:
            buf=b""
            for chunk in iter(lambda: resp.read(65536), b""):
                buf+=chunk
                while b"\n" in buf:
                    line,buf=buf.split(b"\n",1); line=line.strip()
                    if not line.startswith(b"data:"): continue
                    d=line[5:].strip()
                    if d==b"[DONE]": continue
                    try: o=json.loads(d)
                    except: continue
                    dl=(o.get("choices") or [{}])[0].get("delta") or {}
                    if dl.get("content"): content.append(dl["content"])
        c="".join(content).strip()
        return model, ("LIVE" if c else "EMPTY"), "%.0fs"%(time.time()-t)
    except Exception as e:
        return model, "DOWN:"+repr(e)[:40], "%.0fs"%(time.time()-t)

print("[r%d] health probe" % ROUND, flush=True)
with concurrent.futures.ThreadPoolExecutor(7) as ex:
    res = list(ex.map(probe, ALL))
live = [m for m,st,_ in res if not st.startswith("DOWN")]
for m,st,dd in res: print("  %-24s %-5s %s"%(m,st,dd), flush=True)
open(os.path.join(OUT,"live_models.txt"),"w").write("\n".join(live))
print("[r%d] live=%d -> starting review" % (ROUND, len(live)), flush=True)

def run_seat(model):
    for attempt, budget in enumerate([BUDGET.get(model,32000), 128000]):
        c,r,el,err = call(model, budget)
        if err:
            print("[%s] try%d ERR %s" % (model, attempt+1, err), flush=True); continue
        open(os.path.join(OUT, model+"_raw.txt"),"w").write(c or "")
        rows = parse_findings(c) if c else None
        if rows is not None:
            json.dump(rows, open(os.path.join(OUT, model+"_findings.json"),"w"), ensure_ascii=False, indent=1)
            print("[%s] ok try%d %.0fs findings=%d content=%dB reasoning=%dB" %
                  (model, attempt+1, el, len(rows), len(c), len(r)), flush=True)
            return
        print("[%s] try%d %.0fs unparsed content=%dB reasoning=%dB" %
              (model, attempt+1, el, len(c or ""), len(r)), flush=True)
    print("[%s] FAILED after retries" % model, flush=True)

with concurrent.futures.ThreadPoolExecutor(3) as ex:
    list(ex.map(run_seat, live))
done=[m for m in ALL if os.path.exists(os.path.join(OUT, m+"_findings.json"))]
print("[r%d] DONE findings=%d/7 -> %s" % (ROUND, len(done), done), flush=True)
