"""拾い出しの走 (p0def / p0nz / p0sf) で道筋が変わる問題。解けた走は節点数、時間切れを含む組は 300 秒の下界を並べる。python3 tab_pc.py res_pc_count.jsonl"""
import json, sys
R = {}
for l in open(sys.argv[1]):
    x = json.loads(l)
    if x["tag"].startswith("p0"): R[(x["problem"], x["seed"], x["tag"][2:5])] = x["result"]
K = sorted({k[:2] for k in R}); print("組", len(K), "欠け", [k for k in K if any((*k, a) not in R for a in ("def", "nz_", "sf_"))])
same = []; tl = []
for k in K:
    r = [R.get((*k, a)) for a in ("def", "nz_", "sf_")]
    if None in r: continue
    if all(x["status"] == "optimal" for x in r):
        if len({x["nodes"] for x in r}) == 1: same.append(k); continue
        print("変わる", *k, "節点", *[x["nodes"] for x in r], "秒(目安)", *[round(x["time"], 1) for x in r])
    else: tl.append((k, r))
print("同じ", len(same))
for k, r in tl: print("時間切れ", *k, [x["status"][:4] for x in r], "節点", [x["nodes"] for x in r], "下界", [f"{x['bound']:.8g}" if x["bound"] is not None else None for x in r])
