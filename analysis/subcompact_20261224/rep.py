"""同じ種・同じ腕の繰り返し (jobs_e.json、札は off0〜off3・on0〜on3) の比べ: python3 rep.py res_e.jsonl
問題ごとに、腕ごとの秒と、対数 (秒+10) の「繰り返しの標準偏差」(同じ種・同じ腕の中)、入/切の比とその 95% 区間 (種ごとの差を平均、誤差は繰り返しから)、
種の中で札を入れ替える並べ替え検定の p (20000 回) を出す。"""
import json, math, random, sys
from collections import defaultdict
D = defaultdict(list)
for r in map(json.loads, open(sys.argv[1])): D[r["problem"], r["seed"], r["tag"].rstrip("0123456789")].append(r["result"])
f = lambda r: math.log(10 + (300 if r["status"] != "optimal" else r["time"])); mean = lambda v: sum(v) / len(v); random.seed(1)
print("| 問題 | 秒 切 (種 1 / 種 2) | 秒 入 (種 1 / 種 2) | 比 入/切 [95%] | 繰り返しの揺れ (1σ) | p |\n|---|---|---|---|---|---|")
for p in dict.fromkeys(k[0] for k in D):
    S = sorted({k[1] for k in D if k[0] == p and (p, k[1], "off") in D and (p, k[1], "on") in D})
    G = [([f(r) for r in D[p, s, "off"]], [f(r) for r in D[p, s, "on"]]) for s in S]
    ss = sum(sum((x - mean(g)) ** 2 for x in g) for a in G for g in a); df = sum(len(g) - 1 for a in G for g in a); sd = math.sqrt(ss / max(1, df))
    stat = lambda G: mean([mean(b) - mean(a) for a, b in G]); d = stat(G)
    se = math.sqrt(sum(sd * sd * (1 / len(a) + 1 / len(b)) for a, b in G)) / len(G); c = 0; N = 20000
    for _ in range(N):
        H = []
        for a, b in G:
            z = a + b; random.shuffle(z); H.append((z[:len(a)], z[len(a):]))
        c += abs(stat(H)) >= abs(d) - 1e-12
    show = lambda t: " / ".join("・".join(f"{r['time']:.1f}" + ("*" if r["status"] != "optimal" else "") for r in D[p, s, t]) for s in S)
    print(f"| {p} | {show('off')} | {show('on')} | {math.exp(d):.3f} [{math.exp(d - 2.1 * se):.3f}, {math.exp(d + 2.1 * se):.3f}] | {math.exp(sd) - 1:.0%} | {c / N:.3f} |")
