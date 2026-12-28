"""P58 の直しの前 (old) と後 (fix) の比べ: python3 cmp.py <結果.jsonl> [秒の足し]"""
import json, math, sys
R = {}; pad = float(sys.argv[2]) if len(sys.argv) > 2 else 1.0
for l in open(sys.argv[1]):
    r = json.loads(l); R.setdefault((r["problem"], r["seed"]), {})[r["tag"]] = r
lg = []; same = 0; diff = []
for (p, s), d in sorted(R.items()):
    if len(d) < 2: continue
    a, b = d["old"]["result"], d["fix"]["result"]; k = lambda r: (r.get("status"), r.get("objective"), r.get("nodes"))
    ta, tb = (min(x.get("time") or x.get("seconds") or 60, 60) for x in (a, b)); lg.append(math.log((tb + pad) / (ta + pad)))
    if k(a) == k(b): same += 1
    else: diff.append((lg[-1], p, s, k(a), k(b), round(ta, 1), round(tb, 1)))
n = len(lg); m = sum(lg) / n; sd = (sum((x - m) ** 2 for x in lg) / max(n - 1, 1)) ** .5
print(f"組 {n} 同じ道筋 {same}; 秒の比 fix/old {math.exp(m):.3f} [{math.exp(m-1.96*sd/n**.5):.3f}, {math.exp(m+1.96*sd/n**.5):.3f}] (+{pad})")
for x in sorted(diff): print(f"{math.exp(x[0]):.2f}", *x[1:])
