"""問題ごとに、並び (×1・q1〜q8) ごとの FINALDROP 入 ÷ 切。python3 q9sum.py res.jsonl [切の札 入の札]
比は (秒+10) の幾何平均、区間は log 比の平均 ± t(0.975) × 標準誤差、向きは対の比べの勝ち負け。"""
import json, math, sys
a, b = (sys.argv[2], sys.argv[3]) if len(sys.argv) > 3 else ("fd0", "fd1")
R = {}
for r in map(json.loads, open(sys.argv[1])): R[r["problem"], r["tag"]] = r
ok = lambda r: r["result"].get("status") == "optimal"
sec = lambda r: r["result"]["time"] if ok(r) else r["tl"]
T = {8: 2.306, 7: 2.365, 5: 2.571, 2: 4.303}
for q in sorted({p.split("__")[0] for p, _ in R}):
    P = sorted(p for p, t in R if t == a and p.split("__")[0] == q and (p, b) in R)
    x = [math.log((sec(R[p, b]) + 10) / (sec(R[p, a]) + 10)) for p in P]; n = len(x); m = sum(x) / n
    se = math.sqrt(sum((v - m) ** 2 for v in x) / (n - 1) / n) if n > 1 else 0
    print(f"## {q} n={n} 比 {math.exp(m):.3f} [{math.exp(m - T.get(n-1, 2) * se):.3f}, {math.exp(m + T.get(n-1, 2) * se):.3f}] 入が遅い {sum(v > 0 for v in x)}/{n}")
    for p, v in zip(P, x): print(f"  {p:14s} {math.exp(v):.2f}  秒 {sec(R[p,a]):.1f}→{sec(R[p,b]):.1f}  ノード {R[p,a]['result'].get('nodes')}→{R[p,b]['result'].get('nodes')}  RSS {R[p,a]['rss_kb']//1024}→{R[p,b]['rss_kb']//1024}  {R[p,a]['result']['status'][:4]}→{R[p,b]['result']['status'][:4]}")
