"""python3 nhm_ana.py res_n1t_s1.jsonl res_n1t_s2.jsonl res_nhm_t1.jsonl → 問題ごとの 既定 / 15 値 の比 (秒+10 の相乗平均、種で引き直す bootstrap 10000 回の 95% 区間)。"""
import json, math, random, sys
R = {}; TL = {}
for f in sys.argv[1:]:
    try:
        for l in open(f):
            r = json.loads(l); R[(r["problem"], r["seed"], r["tag"][4:])] = r["result"]; TL[r["problem"]] = r["tl"]
    except FileNotFoundError: pass
OK = ("optimal", "infeasible")
sec = lambda r: min(r["time"], TLP) if r["status"] in OK else TLP
for p in sorted({k[0] for k in R}):
    TLP = TL[p]
    v = []; sv = []
    for s in sorted({k[1] for k in R if k[0] == p}):
        if (p, s, "def") in R and (p, s, "all") in R:
            d, a = R[(p, s, "def")], R[(p, s, "all")]
            v.append(math.log((sec(a) + 10) / (sec(d) + 10)))
            sv.append(f"s{s} {sec(d):.0f}{'' if d['status'] in OK else 'T'}→{sec(a):.0f}{'' if a['status'] in OK else 'T'}")
    g = random.Random(1); b = sorted(sum(g.choices(v, k=len(v))) / len(v) for _ in range(10000))
    nd = sum(R[(p, s, 'def')]['status'] in OK for s in {k[1] for k in R if k[0] == p} if (p, s, 'def') in R)
    na = sum(R[(p, s, 'all')]['status'] in OK for s in {k[1] for k in R if k[0] == p} if (p, s, 'all') in R)
    print(f"{p}: {len(v)} 種 比 {math.exp(sum(v)/len(v)):.3f} [{math.exp(b[250]):.3f}, {math.exp(b[9749]):.3f}] 解けた {nd}→{na}\n   " + ", ".join(sv))
