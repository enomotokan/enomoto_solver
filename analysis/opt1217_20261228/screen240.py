"""240 問の元の MPS をふるう: 目的に「幅が 1 を超える整数列」か「連続列」がある問題だけが札 1 の当てはまる候補。screen240.jsonl へ。続きから回る"""
import json, os, sys
from pathlib import Path
W = Path("/home/user/enomoto_solver"); sys.path.insert(0, str(W / "scripts"))
import run_miplib_benchmark as rb
P = sorted(l.split("/")[-1].replace(".mps", "").replace(".gz", "").strip() for l in open(W / "analysis/instsets_20261203/raw/benchmark-v2.test") if l.strip())
O = W / "analysis/opt1217_20261228/screen240.jsonl"; done = {json.loads(l)["p"] for l in open(O)} if O.exists() else set(); print(len(P), "問")
def scan(f):
    sec = ""; obj = None; isint = False; c = {}; I = set(); lo = {}; up = {}
    for l in open(f):
        if l[0] in "*\n": continue
        if l[0] not in " \t": sec = l.split()[0].upper(); continue
        t = l.split()
        if sec == "ROWS":
            if t[0].upper() == "N" and obj is None: obj = t[1]
        elif sec == "COLUMNS":
            if "'MARKER'" in l: isint = "INTORG" in l; continue
            if isint: I.add(t[0])
            for a, b in zip(t[1::2], t[2::2]):
                if a == obj and float(b) != 0: c[t[0]] = float(b)
        elif sec == "BOUNDS":
            k = t[0].upper(); j = t[2] if len(t) > 2 and (len(t) > 3 or k in ("FR", "BV", "MI", "PL")) else t[1]
            if j not in c: continue
            if k == "BV": I.add(j); lo[j], up[j] = 0, 1
            elif k in ("UP", "UI"): up[j] = float(t[-1])
            elif k in ("LO", "LI"): lo[j] = float(t[-1])
            elif k == "FX": lo[j] = up[j] = float(t[-1])
            elif k == "FR": lo[j], up[j] = -1e30, 1e30
            elif k == "MI": lo[j] = -1e30
            elif k == "PL": up[j] = 1e30
            if k in ("LI", "UI"): I.add(j)
    gi = [j for j in c if j in I and up.get(j, 1 if j not in lo else 1e30) - lo.get(j, 0) > 1.5]; co = [j for j in c if j not in I and up.get(j, 1e30) > lo.get(j, 0)]
    return dict(nobj=len(c), genint=len(gi), cont=len(co))
for p in P:
    if p in done: continue
    old = set(os.listdir(W / ".miplib_cache"))
    try: f = rb.fetch(p, W / ".miplib_cache"); r = dict(p=p, mb=round(os.path.getsize(f) / 1e6, 1), **scan(f))
    except Exception as e: r = dict(p=p, err=repr(e)[:150])
    open(O, "a").write(json.dumps(r) + "\n")
    # 候補でないものは、今取り寄せた分だけ消す (置き場を空ける)
    if not r.get("genint") and not r.get("cont"):
        for x in set(os.listdir(W / ".miplib_cache")) - old:
            if x.startswith(p + "."): os.remove(W / ".miplib_cache" / x)
