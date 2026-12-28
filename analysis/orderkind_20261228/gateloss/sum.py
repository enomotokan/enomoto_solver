"""元の並びで門が開く問題の損の集計。値は 既定 (門 h) ÷ =0。python3 gateloss/sum.py > gateloss/sum.txt"""
import json, math, random, re, sys
sys.path.insert(0, "gateloss")
R = {(r["tag"][4:], r["problem"], r["seed"]): r for r in map(json.loads, open("gateloss/res_t1.jsonl"))}
dn = lambda r: r["result"]["status"].lower() in ("optimal", "infeasible"); sec = lambda r: math.log((r["result"]["time"] if dn(r) else r["tl"]) + 10); m = lambda v: sum(v) / len(v)
def ci(v):
    n = len(v); rnd = random.Random(1); b = sorted(sum(v[rnd.randrange(n)] for _ in v) / n for _ in range(10000)); return f"{math.exp(sum(v)/n):.3f} [{math.exp(b[249]):.3f}, {math.exp(b[9749]):.3f}] ({n} 問)"
P = sorted({k[1] for k in R}); d = {(p, s): sec(R["h", p, s]) - sec(R["0", p, s]) for p in P for s in range(1, 6)}
V = lambda ss, Q=P: {p: m([d[p, s] for s in ss]) for p in Q}
print("本数", len(R), "落ち", [(k, r["result"]["status"]) for k, r in R.items() if r["result"]["status"] not in ("optimal", "infeasible", "time_limit")], "目的の不一致", [(p, s) for p, s in d if dn(R["h", p, s]) and dn(R["0", p, s]) and (R["h", p, s]["result"]["status"] != R["0", p, s]["result"]["status"] or R["h", p, s]["result"]["status"] == "optimal" and abs(R["h", p, s]["result"]["objective"] - R["0", p, s]["result"]["objective"]) > 1e-6 * max(1, abs(R["0", p, s]["result"]["objective"])))])
print("解けた =0 → h", sum(dn(r) for k, r in R.items() if k[0] == "0"), sum(dn(r) for k, r in R.items() if k[0] == "h"))
M = V((2, 3, 4, 5)); old = {l.split()[0] for l in open("sum_x1.txt") if "比" in l and "→" in l and l.split()[0] in P}; P58 = {j[0] for j in json.load(open("clqcap/jobs_p58.json"))}
print("主 種 2〜5", ci(list(M.values())), "| 開いた 52 問に薄めた", ci(list(M.values()) + [0.0] * 24)); print("種 1", ci(list(V((1,)).values())), "| 種 1〜3", ci(list(V((1, 2, 3)).values())), "| 種 1〜5", ci(list(V(range(1, 6)).values())))
print("P58 だけ (種 2〜5)", ci([v for p, v in M.items() if p in P58]), "| P58 58 問に薄めた", ci([M.get(p, 0.0) for p in sorted(P58)])); print("前の計測に無い", ci([v for p, v in M.items() if p not in old]), "| 前の計測にある", ci([v for p, v in M.items() if p in old]))
PAT = re.compile(r"original (\S+) arranged (\S+) shuffled ([\d.]+)"); B = {}
for r in map(json.loads, open("defh/nodes.jsonl")):
    if r["v"] == "def" and r["p"] in P: B[r["p"]] = tuple(map(float, PAT.search(" ".join(r["ro"])).groups()))
CL = {"A": {p for p, (a, b, r) in B.items() if not b < r}, "C": {p for p, (a, b, r) in B.items() if not 2 * abs(r - a) <= a - b}}
for k, c in CL.items():
    X2 = {"comp07-2idx", "nh97_tension"}; print(f"案 {k}: 閉じる {len(c)} 問 | 案 ÷ =0", ci([0.0 if p in c else v for p, v in M.items()]), "| 閉じる問題の今の比", ci([M[p] for p in sorted(c)]), "| うち comp07・nh97 以外", ci([M[p] for p in sorted(c - X2)]) if c - X2 else "", "| 残る問題", ci([v for p, v in M.items() if p not in c]))
f = lambda r: f"{r['result']['time']:.1f}" if dn(r) else "TL"
for p in sorted(P, key=lambda p: -M[p]): print(f"{p:22s} 比(2〜5) {math.exp(M[p]):.3f} 種1 {math.exp(d[p,1]):.3f} C{'閉' if p in CL['C'] else '開'} 秒", " ".join(f"{f(R['0',p,s])}→{f(R['h',p,s])}" for s in range(1, 6)), "節点", " ".join(f"{R['0',p,s]['result'].get('nodes')}→{R['h',p,s]['result'].get('nodes')}" for s in range(1, 6)))
print("1 問ずつ抜いた主の値の下の端:", " ".join(f"{p}:{ci([v for q, v in M.items() if q != p]).split('[')[1].split(',')[0]}" for p in sorted(P, key=lambda p: -abs(M[p]))[:4]))
for k, c in CL.items(): print(f"案 {k} ÷ 今 (種 2〜5)", ci([-v if p in c else 0.0 for p, v in M.items()]))
