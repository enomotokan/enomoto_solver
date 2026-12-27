"""試作 m の得失を、試しの手間と当たりで分ける。python3 why_k.py res_k.jsonl k_def k_m"""
import gzip, json, math, re, sys
from collections import defaultdict
R = {(r["problem"], r["tag"]): r for r in map(json.loads, open(sys.argv[1]))}; a, b = sys.argv[2:4]
def t(r): return min(r["result"].get("time") or r["tl"], r["tl"]) if r["result"]["status"] in ("optimal", "infeasible") else r["tl"]
G = defaultdict(list); big = []
for (p, g), x in sorted(R.items()):
    if g != a or (p, b) not in R or p.split("__")[-1] in ("q3", "q4", "q5", "q6", "q7", "q8"): continue
    y = R[p, b]; L = [l for l in gzip.open(f"logs/{b}_{p}_s1.log.gz", "rt") if "RRPERM:" in l]
    tr = hit = 0; s = 0.0; fx = 0
    for l in L:
        for n, h in re.findall(r"\(\w+, (\d+), (\d+)\)", l): tr += int(n); hit += int(h)
        s += float(re.search(r"\(([\d.]+)s of", l)[1]); f = re.search(r"fixable (\d+) -> (\d+)", l); fx += float(f[2]) > float(f[1])
    l = math.log((t(y) + 10) / (t(x) + 10)); same = x["result"].get("nodes") == y["result"].get("nodes")
    G["1 当たりあり・固定も増えた" if fx else "2 当たりあり・固定は増えず" if hit else "3 試したが当たりなし" if tr else "4 試さず"].append((l, s, same, tr))
    big.append((s / max(t(y), .1), p, s, t(x), t(y), tr, hit))
for k, v in sorted(G.items()): print(f"{k}: 組 {len(v)} 比 {math.exp(sum(e[0] for e in v)/len(v)):.4f} 対数の和 {sum(e[0] for e in v):+.2f} 試しの秒の計 {sum(e[1] for e in v):.1f} 試しの数 {sum(e[3] for e in v)} ノード同じ {sum(e[2] for e in v)}")
print("試しの手間が大きい組"); 
for e in sorted(big, reverse=True)[:8]: print(f"  {e[1]} 試し {e[2]:.2f} 秒 ({e[5]} 回, 当たり {e[6]}) 全体 {e[3]:.1f} -> {e[4]:.1f}")
