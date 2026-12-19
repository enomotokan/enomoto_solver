"""作りの差 (def = pip install -e の作り、dist = 配る作り) の比べ: python build_cmp.py → 標準出力 (build_cmp.txt)。
比は dist / def のずらし幾何平均 (10 秒ずらし、解けない回は上限の秒)。95% 区間は問題ごとの対数の比 (種で平均) の t 区間。
集合は P 20 問 (上限 120 秒) と、comp07-2idx・CMS750_4 (600 秒) を別に出す。"""
import json, math, statistics as st
from collections import defaultdict
R = defaultdict(dict)
for l in open("res_build.jsonl"):
    r = json.loads(l); res = r["result"]
    t = res.get("time") if res.get("status") == "optimal" else r["tl"]
    R[(r["problem"], r["seed"], r["tl"])][r["cfg"].split("_")[0]] = (min(t, r["tl"]), res.get("status"), res.get("nodes"))
T = {1.96: None}
TQ = {1: 12.71, 2: 4.30, 3: 3.18, 4: 2.78, 5: 2.57, 6: 2.45, 7: 2.36, 8: 2.31, 9: 2.26, 10: 2.23, 15: 2.13, 19: 2.09, 20: 2.09, 30: 2.04}
def tq(n): return TQ.get(n) or TQ[max(k for k in TQ if k <= n)]
def report(name, keys):
    per = defaultdict(list); solved = {"def": 0, "dist": 0}
    for k in keys:
        a = R[k]
        if "def" not in a or "dist" not in a: continue
        per[k[0]].append(math.log((a["dist"][0] + 10) / (a["def"][0] + 10)))
        for c in ("def", "dist"): solved[c] += a[c][1] == "optimal"
    x = [st.mean(v) for v in per.values()]
    m = st.mean(x); h = tq(len(x) - 1) * st.stdev(x) / math.sqrt(len(x)) if len(x) > 1 else float("nan")
    print(f"{name}: 問題 {len(x)}、回 {sum(len(v) for v in per.values())}、dist/def {math.exp(m):.3f} [{math.exp(m-h):.3f}, {math.exp(m+h):.3f}]、解けた回 def {solved['def']} / dist {solved['dist']}")
    for p, v in sorted(per.items(), key=lambda z: st.mean(z[1])):
        rows = [R[k] for k in keys if k[0] == p]
        print(f"   {p}: 比 {math.exp(st.mean(v)):.3f}  def {[round(r['def'][0],1) for r in rows]}  dist {[round(r['dist'][0],1) for r in rows]}")
P = [k for k in R if k[2] == 120]; L = [k for k in R if k[2] == 600]
report("P 20 問 (4T、120 秒、種 1〜3)", sorted(P)); print(); report("comp07-2idx・CMS750_4 (4T、600 秒、種 1〜3)", sorted(L))
