"""DET1T の k と既定の比べの集計: python analysis/det1t_20261208/summ.py res_s0.jsonl ... → 標準出力
- スレッド数・種ごとと、種をまとめたもの: 解けた数、(秒 + 1) の幾何平均の比 k / def と 95% 区間 (問題ごとの比の対数の t 区間)。
  未解決は上限 (60 秒) として入れる。両腕のそろった (問題, 種) だけ。
- 1.25 倍を越えて遅い・速い回、誤答 (optimal どうしの目的値の食い違い)。"""
import json, math, statistics, sys
from collections import defaultdict
R = {}
for f in sys.argv[1:]:
    for l in open(f):
        if l.strip():
            r = json.loads(l); a, th = r["cfg"].split("_"); R[(r["problem"], th, a, r["seed"])] = r
DONE = ("optimal", "infeasible")
T975 = {n: v for n, v in zip(range(1, 31), [12.706, 4.303, 3.182, 2.776, 2.571, 2.447, 2.365, 2.306, 2.262, 2.228] + [2.2] * 10 + [2.09] * 10)}
def tm(r):
    x = r["result"]; return (x["time"] if x["status"] in DONE else r["tl"]) + 1.0
def ci(v):
    n = len(v); m = sum(v) / n
    h = (T975.get(n - 1, 1.98) if n > 1 else float("nan")) * (statistics.stdev(v) if n > 1 else 0) / math.sqrt(n)
    return math.exp(m), math.exp(m - h), math.exp(m + h)
for th in ("t1", "t4"):
    for seeds in ([1], [2], [1, 2]):
        v = []; sol = {"def": 0, "k": 0}; far = []
        for (p, t, a, s), r in R.items():
            if t != th or a != "def" or s not in seeds or (p, t, "k", s) not in R:
                continue
            rk = R[(p, t, "k", s)]
            v.append(math.log(tm(rk) / tm(r)))
            sol["def"] += r["result"]["status"] in DONE; sol["k"] += rk["result"]["status"] in DONE
            q = tm(rk) / tm(r)
            if q > 1.25 or q < 0.8:
                far.append(f"{p}/s{s} {r['result']['status'][:4]} {tm(r)-1:.1f} → {rk['result']['status'][:4]} {tm(rk)-1:.1f}")
        if not v:
            continue
        g, lo, hi = ci(v)
        print(f"{th} 種 {seeds}: 組 {len(v)}、解けた def {sol['def']} k {sol['k']}、(秒+1) の比 k/def {g:.3f} [{lo:.3f}, {hi:.3f}]")
        for x in sorted(far):
            print("   ", x)
bad = []
for (p, t, a, s), r in R.items():
    for (p2, t2, a2, s2), r2 in R.items():
        if p2 == p and r["result"]["status"] == r2["result"]["status"] == "optimal" and abs(r["result"]["objective"] - r2["result"]["objective"]) > 1e-6 * max(1, abs(r["result"]["objective"])):
            bad.append((p, t, a, s, t2, a2, s2))
print("誤答 (組):", len(bad), bad[:5])
